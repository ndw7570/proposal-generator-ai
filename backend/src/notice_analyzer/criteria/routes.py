import tempfile
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..extract import extract_text
from ..llm import LLMClient
from ..pipeline import analyze_files
from ..rubric import Rubric
from ..store import NoticeStore, StoreBusy
from .draft import draft_criteria
from .model import Criteria, exit_failures
from .repo import ConfirmBlocked, CriteriaRepo, ScopeExists

SCOPE_EXISTS = "이미 기준표가 있습니다. 덮어쓰려면 overwrite=true"


class DraftRequest(BaseModel):
    공고ID: str
    범위: str
    overwrite: bool = False


class ConfirmRequest(BaseModel):
    확정자: str
    확정일: str


def _check_scope(scope: str) -> str:
    stripped = scope.strip()
    if not stripped:
        raise HTTPException(422, "신청 범위가 비어 있습니다")
    if stripped in (".", ".."):
        raise HTTPException(422, "신청 범위로 . 이나 .. 은 쓸 수 없습니다")
    if "/" in stripped:
        raise HTTPException(422, "신청 범위에는 / 를 쓸 수 없습니다")
    return stripped


def make_criteria_router(repo: CriteriaRepo, store: NoticeStore, client: LLMClient, write_layers: bool,
                         tmp_root: Path | None, check_id) -> APIRouter:
    router = APIRouter(prefix="/api/criteria")

    def rubrics_for(notice_id: str, files: list[Path]) -> list[Rubric]:
        saved = store.load_result(notice_id)
        if saved is not None:
            return [Rubric.model_validate(r["채점표"]) for r in saved["결과"]]
        with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
            report = analyze_files(files, None, Path(tmp), mode="rule")
        return [r.채점표 for r in report.결과]

    def notice_text(files: list[Path]) -> str:
        texts = [t for t in (extract_text(p).text for p in files) if t]
        if not texts:
            raise HTTPException(422, "공고 글자를 읽지 못했습니다")
        return "\n\n".join(texts)

    @router.post("/draft")
    def draft(body: DraftRequest) -> Criteria:
        check_id(body.공고ID)
        scope = _check_scope(body.범위)
        if not body.overwrite and repo.latest(body.공고ID, scope) is not None:
            raise HTTPException(409, SCOPE_EXISTS)
        try:
            with store.lock(body.공고ID):
                files = store.files(body.공고ID)
                if not files:
                    raise HTTPException(409, "공고 파일을 먼저 가져오세요")
                text = notice_text(files)
                rubrics = rubrics_for(body.공고ID, files)
        except StoreBusy as e:
            raise HTTPException(409, str(e))
        try:
            drafted = draft_criteria(client, text, rubrics, body.공고ID, scope, write_layers)
        except httpx.HTTPError as e:
            raise HTTPException(502, f"공고용 AI 호출에 실패했습니다 ({type(e).__name__}): {e}")
        except ValueError as e:
            raise HTTPException(502, str(e))
        try:
            return repo.save_draft(drafted, body.overwrite)
        except ScopeExists:
            raise HTTPException(409, SCOPE_EXISTS)

    @router.get("/{notice_id}")
    def scopes(notice_id: str) -> dict:
        check_id(notice_id)
        return {"범위들": repo.scopes(notice_id)}

    def latest_or_404(notice_id: str, scope: str) -> Criteria:
        check_id(notice_id)
        found = repo.latest(notice_id, scope)
        if found is None:
            raise HTTPException(404, "저장된 기준표가 없습니다")
        return found

    @router.get("/{notice_id}/{scope}")
    def latest(notice_id: str, scope: str) -> Criteria:
        return latest_or_404(notice_id, scope)

    @router.get("/{notice_id}/{scope}/versions")
    def versions(notice_id: str, scope: str) -> list[Criteria]:
        check_id(notice_id)
        return repo.versions(notice_id, scope)

    @router.put("/{notice_id}/{scope}")
    def replace(notice_id: str, scope: str, body: Criteria) -> Criteria:
        check_id(notice_id)
        if _check_scope(scope) != scope:
            raise HTTPException(422, "신청 범위 앞뒤에 공백을 둘 수 없습니다")
        if body.공고ID != notice_id or body.범위 != scope:
            raise HTTPException(422, "경로와 본문의 공고ID · 범위가 다릅니다")
        try:
            return repo.save(body)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @router.post("/{notice_id}/{scope}/confirm")
    def confirm(notice_id: str, scope: str, body: ConfirmRequest) -> Criteria:
        check_id(notice_id)
        try:
            return repo.confirm(notice_id, scope, body.확정자, body.확정일)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ConfirmBlocked as e:
            raise HTTPException(422, {"failures": e.failures})

    @router.get("/{notice_id}/{scope}/exit")
    def exit_check(notice_id: str, scope: str) -> dict:
        return {"failures": exit_failures(latest_or_404(notice_id, scope))}

    return router
