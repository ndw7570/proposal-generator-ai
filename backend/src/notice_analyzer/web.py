"""로컬 웹: 기업마당 공고 목록 → 가져오기(자동 저장) → 채점표 분석. 직접 업로드 분석도 유지.

실행: python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
"""

import json
import mimetypes
import tempfile
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from .bizinfo import BizinfoClient, BizinfoError, Notice, filter_notices
from .config import Settings
from .criteria.repo import CriteriaRepo
from .criteria.routes import make_criteria_router
from .evidence.repo import EvidenceRepo
from .evidence.routes import make_evidence_router
from .writing.local_model import LocalModel
from .writing.repo import WritingRepo
from .writing.routes import make_writing_router
from .llm import LLMClient, OpenAICompatClient
from .pipeline import analyze_files
from .kanana import KananaClient, check_rubric
from .review import reasoning_for, review_rubric, source_text
from .rubric import Rubric
from .unpack import unpack_uploads
from .store import NoticeStore, StoreBusy, valid_id

MAX_BYTES = 50 * 1024 * 1024
LIST_TTL_SECONDS = 600
_CHUNK = 1024 * 1024
_INDEX = Path(__file__).with_name("static") / "index.html"


def _copy_limited(src, dst: Path, limit: int, chunk: int = _CHUNK) -> int:
    """src 를 dst 로 복사하되 limit 를 넘는 순간 멈춘다(전체를 메모리에 올린 뒤 검사하지 않게)."""
    written = 0
    with dst.open("wb") as out:
        while data := src.read(chunk):
            written += len(data)
            if written > limit:
                raise OverflowError
            out.write(data)
    return written


class _MissingKey:
    def fetch_all(self):
        raise BizinfoError(".env 에 BIZINFO_API_KEY 가 없습니다")


def create_app(client: LLMClient | None = None, tmp_root: Path | None = None,
               max_bytes: int = MAX_BYTES, bizinfo=None, store: NoticeStore | None = None,
               review_client=None, review_models: list[str] | None = None, kanana_client=...,
               criteria_repo: CriteriaRepo | None = None, criteria_client: LLMClient | None = None,
               criteria_writes_layers: bool | None = None, evidence_repo: EvidenceRepo | None = None,
               writing_repo: WritingRepo | None = None, writing_model=None,
               writing_start=None) -> FastAPI:
    settings = Settings.load()
    if kanana_client is ...:  # None 은 "점검 끔"으로 쓰므로 기본값은 따로 둔다
        kanana_client = KananaClient(settings.kanana_base_url) if settings.kanana_base_url else None
    if review_models is None:
        review_models = settings.llm_review_models
    if review_client is None:
        def review_client(model: str) -> LLMClient:
            return OpenAICompatClient(settings.llm_base_url, model, settings.llm_api_key, settings.llm_timeout,
                                      reasoning_effort=reasoning_for(model, settings.llm_reasoning_effort))
    if client is None:
        client = OpenAICompatClient(settings.llm_base_url, settings.llm_model,
                                    settings.llm_api_key, settings.llm_timeout,
                                    reasoning_effort=settings.llm_reasoning_effort)
    if bizinfo is None:
        bizinfo = BizinfoClient(settings.bizinfo_api_key) if settings.bizinfo_api_key else _MissingKey()
    if store is None:
        store = NoticeStore(settings.data_dir)
    if criteria_repo is None:
        criteria_repo = CriteriaRepo(settings.data_dir / "criteria.sqlite3")
    if evidence_repo is None:
        evidence_repo = EvidenceRepo(settings.data_dir / "evidence.sqlite3")
    if writing_repo is None:
        writing_repo = WritingRepo(settings.data_dir / "writing.sqlite3")
    if writing_model is None:
        def writing_model() -> LocalModel:
            return LocalModel(settings.llm_base_url, settings.llm_model)
    if criteria_client is None:
        if settings.criteria_llm_model:
            criteria_client = OpenAICompatClient(settings.criteria_llm_base_url or settings.llm_base_url,
                                                 settings.criteria_llm_model, settings.criteria_llm_api_key,
                                                 settings.llm_timeout)
            if criteria_writes_layers is None:
                criteria_writes_layers = True
        else:
            criteria_client = client
    if criteria_writes_layers is None:
        criteria_writes_layers = False
    app = FastAPI(title="공고 분석")
    cache: dict = {"at": 0.0, "items": []}

    def load_notices(refresh: bool = False) -> list[Notice]:
        if refresh or not cache["items"] or time.time() - cache["at"] > LIST_TTL_SECONDS:
            try:
                cache["items"] = bizinfo.fetch_all()
            except BizinfoError as e:
                raise HTTPException(502, str(e))
            cache["at"] = time.time()
        return cache["items"]

    def check_id(notice_id: str) -> None:
        if not valid_id(notice_id):
            raise HTTPException(400, "잘못된 공고ID")

    app.include_router(make_criteria_router(criteria_repo, store, criteria_client, criteria_writes_layers,
                                            tmp_root, check_id))
    app.include_router(make_evidence_router(evidence_repo, criteria_repo))
    app.include_router(make_writing_router(writing_repo, criteria_repo, evidence_repo, writing_model, tmp_root,
                                           start=writing_start))

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return _INDEX.read_text(encoding="utf-8")

    @app.get("/api/health")
    def health() -> dict:
        return {"llm": settings.llm_base_url, "model": settings.llm_model}

    @app.get("/api/notices")
    def notices(q: str = "", field: str = "", exclude_finance: bool = True, refresh: bool = False) -> dict:
        items = load_notices(refresh)
        saved = store.saved_ids()
        shown = filter_notices(items, q=q, field=field, exclude_finance=exclude_finance)
        return {"전체": len(items), "공고": [n.model_dump() | {"저장됨": n.공고ID in saved} for n in shown]}

    @app.get("/api/notices/{notice_id}")
    def notice_detail(notice_id: str) -> dict:
        check_id(notice_id)
        found = next((n.model_dump() for n in cache["items"] if n.공고ID == notice_id), None)
        return {
            "공고": found or store.meta(notice_id),
            "저장파일": [p.name for p in store.files(notice_id)],
            "결과": store.load_result(notice_id),
        }

    @app.get("/api/notices/{notice_id}/files/{name}")
    def saved_file(notice_id: str, name: str, download: bool = False) -> FileResponse:
        check_id(notice_id)
        # 이름을 경로로 쓰지 않고 저장된 파일 목록에서 정확히 같은 이름만 찾는다(경로 조작 방지).
        path = next((p for p in store.files(notice_id) if p.name == name), None)
        if path is None:
            raise HTTPException(404, "저장된 파일이 아닙니다")
        media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        # pdf 는 브라우저에서 바로 보이고, hwp·hwpx 는 내려받아 한글로 연다.
        return FileResponse(path, media_type=media, filename=path.name,
                            content_disposition_type="attachment" if download else "inline")

    @app.post("/api/notices/{notice_id}/fetch")
    def fetch(notice_id: str) -> dict:
        check_id(notice_id)
        # 내려받기 주소에 발급 시각이 든 토큰이 있어 오래된 목록의 주소는 막힐 수 있다. 늘 새로 불러온다.
        target = next((n for n in load_notices(refresh=True) if n.공고ID == notice_id), None)
        if target is None:
            raise HTTPException(404, "목록에 없는 공고입니다(마감·삭제되었을 수 있음)")
        try:
            with store.lock(notice_id):
                res = store.save(target)
        except StoreBusy as e:
            raise HTTPException(409, str(e))
        return {"저장": res.저장, "실패": [list(x) for x in res.실패]}

    def llm_for(mode: str, model: str | None) -> LLMClient:
        # LLM 분석은 글(JSON)을 만드는 LLM 만 쓸 수 있다. 결정모델(카나나)은 확률만 내므로 목록에 없다.
        # 모델 이름을 그대로 서버로 넘기므로 설정에 적힌 것만 받는다. 안 고르면 LLM_MODEL.
        if mode != "llm" or not model:
            return client
        if model not in review_models:
            raise HTTPException(400, "LLM 모델 목록에 없는 모델입니다")
        return review_client(model)

    @app.post("/api/notices/{notice_id}/analyze")
    def analyze_saved(notice_id: str, mode: Literal["rule", "llm"] = "rule", model: str | None = None) -> dict:
        check_id(notice_id)
        llm = llm_for(mode, model)
        try:
            with store.lock(notice_id):
                files = store.files(notice_id)
                if not files:
                    raise HTTPException(400, "저장된 공고문이 없습니다. 먼저 [가져오기]를 눌러 주세요")
                with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
                    report = analyze_files(files, llm, Path(tmp), mode=mode).model_dump()
                store.save_result(notice_id, report)
        except StoreBusy as e:
            raise HTTPException(409, str(e))
        return report

    def rubric_source(notice_id: str, index: int) -> tuple[Rubric, str]:
        """저장된 결과의 index 번째 채점표와 그 출처 위치의 원문([검토]·[LLM 검토] 공용)."""
        result = store.load_result(notice_id)
        if not result:
            raise HTTPException(400, "분석 결과가 없습니다. 먼저 [채점표 분석하기]를 눌러 주세요")
        if not 0 <= index < len(result["결과"]):
            raise HTTPException(404, "없는 채점표입니다")
        rubric = Rubric.model_validate(result["결과"][index]["채점표"])
        try:
            with store.lock(notice_id):
                with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
                    # 출처 파일이 zip 안에 있었을 수 있어 분석 때처럼 풀어서 같은 이름을 찾는다.
                    files = unpack_uploads(store.files(notice_id), Path(tmp))
                    path = next((f for f in files if f.name == rubric.출처.파일), None)
                    source = source_text(path, rubric.출처.근거) if path else ""
        except StoreBusy as e:
            raise HTTPException(409, str(e))
        return rubric, source

    @app.get("/api/review-models")
    def list_review_models() -> dict:
        return {"모델": review_models}

    @app.post("/api/notices/{notice_id}/review")
    def review(notice_id: str, index: int, model: str) -> dict:
        check_id(notice_id)
        # 모델 이름을 그대로 서버로 넘기므로 설정에 적힌 것만 받는다.
        if model not in review_models:
            raise HTTPException(400, "검토 모델 목록에 없는 모델입니다")
        rubric, source = rubric_source(notice_id, index)
        t0 = time.time()
        rv = review_rubric(review_client(model), rubric, source)
        return rv.model_dump() | {"모델": model, "초": round(time.time() - t0, 1)}

    @app.post("/api/notices/{notice_id}/check")
    def check(notice_id: str) -> dict:
        check_id(notice_id)
        need_kanana()
        result = store.load_result(notice_id)
        if not result or not result["결과"]:
            raise HTTPException(400, "검토할 채점표가 없습니다. 먼저 [채점표 분석하기]를 눌러 주세요")
        rubrics = [Rubric.model_validate(x["채점표"]) for x in result["결과"]]
        t0 = time.time()
        try:
            with store.lock(notice_id):
                with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
                    checks = check_rubrics(rubrics, store.files(notice_id), Path(tmp))
        except StoreBusy as e:
            raise HTTPException(409, str(e))
        return {"검토": checks, "초": round(time.time() - t0, 1)}

    @app.post("/api/check")
    def check_upload(files: list[UploadFile], report: str = Form(...)) -> dict:
        # 직접 올린 파일은 서버에 남지 않으므로, 분석 결과와 파일을 다시 받아 원문을 읽는다.
        need_kanana()
        try:
            rubrics = [Rubric.model_validate(x["채점표"]) for x in json.loads(report)["결과"]]
        except (ValueError, KeyError, TypeError):
            raise HTTPException(400, "분석 결과(JSON)를 읽지 못했습니다")
        if not rubrics:
            raise HTTPException(400, "검토할 채점표가 없습니다. 먼저 [채점표 분석하기]를 눌러 주세요")
        t0 = time.time()
        with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
            saved = save_uploads(files, Path(tmp))
            checks = check_rubrics(rubrics, saved, Path(tmp) / "work")
        return {"검토": checks, "초": round(time.time() - t0, 1)}

    def save_uploads(files: list[UploadFile], tmp: Path) -> list[Path]:
        up = Path(tmp) / "upload"
        up.mkdir()
        saved, remaining = [], max_bytes
        for i, f in enumerate(files):
            name = Path((f.filename or "upload").replace("\\", "/")).name or "upload"
            # 다른 폴더에서 받은 같은 이름 파일(공고문.hwp 등)이 서로 덮어쓰지 않게 순번 폴더에 둔다.
            slot = up / f"{i:03d}"
            slot.mkdir()
            path = slot / name
            try:
                remaining -= _copy_limited(f.file, path, remaining)
            except OverflowError:
                raise HTTPException(413, f"업로드 합계가 {max_bytes // (1024 * 1024)}MB 를 넘습니다")
            saved.append(path)
        return saved

    def check_rubrics(rubrics: list[Rubric], files: list[Path], tmp: Path) -> list[dict]:
        """[검토]: 채점표마다 출처 원문을 다시 읽어 결정모델(카나나)에 묻는다."""
        unpacked = unpack_uploads(files, tmp)  # 출처 파일이 zip 안에 있었을 수 있다
        out = []
        for r in rubrics:
            path = next((f for f in unpacked if f.name == r.출처.파일), None)
            source = source_text(path, r.출처.근거) if path else ""
            out.append(check_rubric(kanana_client, r, source).model_dump())
        return out

    def need_kanana() -> None:
        if kanana_client is None:
            raise HTTPException(400, "결정모델(카나나)이 연결되지 않았습니다. .env 에 KANANA_BASE_URL 을 넣어 주세요")

    @app.post("/api/analyze")
    def analyze(files: list[UploadFile], mode: Literal["rule", "llm"] = "rule", model: str | None = None) -> dict:
        llm = llm_for(mode, model)
        # 직접 올린 파일은 요청이 끝나면 지운다.
        with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
            saved = save_uploads(files, Path(tmp))
            report = analyze_files(saved, llm, Path(tmp) / "work", mode=mode)
            return report.model_dump()

    return app


def __getattr__(name: str):
    # 테스트가 .env·LLM 설정 없이 import 할 수 있게, uvicorn 이 app 을 찾을 때만 만든다.
    if name == "app":
        return create_app()
    raise AttributeError(name)
