"""로컬 웹: 파일 업로드 → 채점표 분석 결과 JSON.

실행: python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
"""

import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from .config import Settings
from .llm import LLMClient, OpenAICompatClient
from .pipeline import analyze_files

MAX_BYTES = 50 * 1024 * 1024
_CHUNK = 1024 * 1024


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
_INDEX = Path(__file__).with_name("static") / "index.html"


def create_app(client: LLMClient | None = None, tmp_root: Path | None = None,
               max_bytes: int = MAX_BYTES) -> FastAPI:
    settings = Settings.load()
    if client is None:
        client = OpenAICompatClient(settings.llm_base_url, settings.llm_model,
                                    settings.llm_api_key, settings.llm_timeout,
                                    reasoning_effort=settings.llm_reasoning_effort)
    app = FastAPI(title="공고 분석")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return _INDEX.read_text(encoding="utf-8")

    @app.get("/api/health")
    def health() -> dict:
        return {"llm": settings.llm_base_url, "model": settings.llm_model}

    @app.post("/api/analyze")
    def analyze(files: list[UploadFile]) -> dict:
        # 올린 파일은 요청이 끝나면 지운다. 서버에 공고문을 쌓아 두지 않는다.
        with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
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
            report = analyze_files(saved, client, Path(tmp) / "work")
            return report.model_dump()

    return app


def __getattr__(name: str):
    # 테스트가 .env·LLM 설정 없이 import 할 수 있게, uvicorn 이 app 을 찾을 때만 만든다.
    if name == "app":
        return create_app()
    raise AttributeError(name)
