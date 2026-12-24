import tempfile
import threading
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..criteria.model import Criteria
from ..criteria.repo import CriteriaRepo
from ..evidence.model import CaseCard, ProductCard
from ..evidence.repo import EvidenceRepo, exit_failures as evidence_exit_failures
from ..evidence.score import Context, recommend
from ..extract import extract_text
from .draft import card_sources, write_section
from .ledger import confirm, conflicting, extract_current, extract_plan, ledger_exit_failures
from .local_model import NotLocal, TextModel
from .model import LedgerRow, Preview, Section, SectionDraft, Toc
from .preview import CardPick, preview_section
from .repo import WritingRepo
from .review import ReviewItem, export_markdown, review
from .toc import build_toc, toc_exit_failures, unassigned

NOT_CONFIRMED = "1단계 세부 기준표를 먼저 확정하세요"
TOC_NOT_CONFIRMED = "2단계 목차를 먼저 확정하세요"
TEXT_SUFFIXES = {".txt", ".md"}
DEFAULT_SECTION_ITEM = {"현황": "S1", "계획": "S2", "목표": "S3"}
UNCONFIRMED_CARD = "확인 필요"


class ProjectView(BaseModel):
    공고ID: str
    범위: str
    기준표상태: str
    목차상태: str


class TocView(BaseModel):
    목차: Toc
    저장됨: bool
    자리없는요구: list[str]
    실패: list[str]
    다시확인: bool = False


class PersonRequest(BaseModel):
    이름: str


class LedgerView(BaseModel):
    줄: list[LedgerRow]
    실패: list[str]


class ManualRow(LedgerRow):
    입력자: str


class DraftSlot(BaseModel):
    섹션: Section
    초안: SectionDraft | None


class DraftsView(BaseModel):
    섹션: list[DraftSlot]
    열림실패: list[str]


class DraftEdit(BaseModel):
    본문: str
    고친사람: str


def _person(name: str) -> str:
    if not name.strip():
        raise HTTPException(422, "사람 이름을 적어 주세요")
    return name.strip()


def _read_upload(f: UploadFile, tmp: Path) -> tuple[str, str]:
    name = Path((f.filename or "upload").replace("\\", "/")).name or "upload"
    path = tmp / name
    path.write_bytes(f.file.read())
    if path.suffix.lower() in TEXT_SUFFIXES:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise HTTPException(422, f"{name}: 인코딩이 UTF-8 이 아니다. UTF-8 로 저장해 다시 올리세요")
        if not text.strip():
            raise HTTPException(422, f"{name}: 글자 없음")
        return name, text
    result = extract_text(path)
    if result.text is None:
        raise HTTPException(422, f"{name}: {result.status}")
    return name, result.text


def make_writing_router(repo: WritingRepo, criteria: CriteriaRepo, evidence: EvidenceRepo,
                        model_factory: Callable[[], TextModel], tmp_root: Path | None = None,
                        today: Callable[[], date] = date.today,
                        start: Callable[[Callable[[], None]], None] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/writing")
    running: set[tuple[str, str]] = set()
    if start is None:
        def start(job: Callable[[], None]) -> None:
            threading.Thread(target=job, daemon=True).start()

    def confirmed(nid: str, scope: str) -> Criteria:
        found = [c for c in criteria.versions(nid, scope) if c.상태 == "확정"]
        if not found:
            raise HTTPException(409, NOT_CONFIRMED)
        return found[-1]

    def toc_view(nid: str, scope: str, c: Criteria) -> TocView:
        saved = repo.toc(nid, scope)
        toc = saved or build_toc(c)
        return TocView(목차=toc, 저장됨=saved is not None, 자리없는요구=unassigned(toc, c), 실패=toc_exit_failures(toc, c),
                       다시확인=saved is not None and saved.기준표판 != c.판)

    def confirmed_toc(nid: str, scope: str) -> Toc:
        confirmed(nid, scope)
        toc = repo.toc(nid, scope)
        if toc is None or toc.상태 != "확정":
            raise HTTPException(409, TOC_NOT_CONFIRMED)
        return toc

    def model() -> TextModel:
        try:
            return model_factory()
        except NotLocal as e:
            raise HTTPException(503, str(e))

    def call_model(work: Callable[[], object]):
        try:
            return work()
        except (RuntimeError, httpx.HTTPError) as e:
            raise HTTPException(502, f"로컬 모델 호출 실패: {e}")

    def ledger_view(nid: str, scope: str) -> LedgerView:
        rows = repo.rows(nid, scope)
        return LedgerView(줄=rows, 실패=ledger_exit_failures(rows))

    def section_for(toc: Toc, kind: str) -> str:
        item = DEFAULT_SECTION_ITEM[kind]
        return next((s.번호 for s in toc.섹션 if s.주S == item), "")

    def pinned_cards(nid: str, scope: str, reqs: set[str] | None = None) -> list[CaseCard | ProductCard]:
        ids = {p.card_id for p in evidence.pins(nid, scope) if reqs is None or p.R in reqs}
        return [c for c in [*evidence.cases(), *evidence.products()] if c.id in ids]

    def open_failures(nid: str, scope: str, c: Criteria) -> list[str]:
        toc = repo.toc(nid, scope)
        failures = [] if toc and toc.상태 == "확정" else [TOC_NOT_CONFIRMED]
        failures += ["3단계: " + f for f in ledger_exit_failures(repo.rows(nid, scope))]
        failures += ["4단계: " + f for f in evidence_exit_failures(evidence, nid, scope, c.요구)]
        return failures

    @router.get("/projects")
    def projects() -> list[ProjectView]:
        views = []
        for nid, scope in criteria.all_scopes():
            c = criteria.latest(nid, scope)
            toc = repo.toc(nid, scope)
            views.append(ProjectView(공고ID=nid, 범위=scope, 기준표상태=c.상태 if c else "", 목차상태=toc.상태 if toc else "없음"))
        return views

    @router.get("/{nid}/{scope}/toc")
    def get_toc(nid: str, scope: str) -> TocView:
        return toc_view(nid, scope, confirmed(nid, scope))

    @router.post("/{nid}/{scope}/toc")
    def save_toc(nid: str, scope: str, body: Toc) -> TocView:
        c = confirmed(nid, scope)
        repo.save_toc(body.model_copy(update={"공고ID": nid, "범위": scope, "기준표판": c.판}))
        return toc_view(nid, scope, c)

    @router.post("/{nid}/{scope}/toc/confirm")
    def confirm_toc(nid: str, scope: str, body: PersonRequest) -> TocView:
        c = confirmed(nid, scope)
        who = _person(body.이름)
        toc = repo.toc(nid, scope) or repo.save_toc(build_toc(c))
        failures = toc_exit_failures(toc.model_copy(update={"상태": "확정"}), c)
        if failures:
            raise HTTPException(422, failures)
        repo.confirm_toc(nid, scope, who, today().isoformat())
        return toc_view(nid, scope, c)

    @router.get("/{nid}/{scope}/ledger")
    def get_ledger(nid: str, scope: str) -> LedgerView:
        confirmed_toc(nid, scope)
        return ledger_view(nid, scope)

    @router.post("/{nid}/{scope}/ledger/files")
    def upload(nid: str, scope: str, files: list[UploadFile], 종류: Literal["현황", "계획"]) -> LedgerView:
        toc = confirmed_toc(nid, scope)
        with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
            texts = [_read_upload(f, Path(tmp)) for f in files]
        llm = model()
        extractor = extract_current if 종류 == "현황" else extract_plan
        extracted = [(name, text, call_model(lambda: extractor(llm, text, name))) for name, text in texts]
        for name, text, rows in extracted:
            repo.add_source(nid, scope, name, 종류, text)
            repo.add_rows(nid, scope, [r.model_copy(update={"섹션": section_for(toc, r.종류)}) for r in rows])
        return ledger_view(nid, scope)

    @router.post("/{nid}/{scope}/ledger/rows")
    def add_row(nid: str, scope: str, body: ManualRow) -> LedgerView:
        toc = confirmed_toc(nid, scope)
        who = _person(body.입력자)
        row = LedgerRow(**body.model_dump(exclude={"입력자", "id"}))
        if row.상태 != "NEEDS DATA":
            row = row.model_copy(update={"상태": "확인됨", "출처": f"담당자 입력({who})", "확인자": who,
                                         "확인일": today().isoformat()})
        if not row.섹션:
            row = row.model_copy(update={"섹션": section_for(toc, row.종류)})
        repo.add_rows(nid, scope, [row])
        return ledger_view(nid, scope)

    @router.patch("/{nid}/{scope}/ledger/rows/{row_id}")
    def edit_row(nid: str, scope: str, row_id: str, body: dict) -> LedgerView:
        confirmed_toc(nid, scope)
        try:
            repo.update_row(nid, scope, row_id, body)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(422, str(e))
        return ledger_view(nid, scope)

    @router.delete("/{nid}/{scope}/ledger/rows/{row_id}")
    def delete_row(nid: str, scope: str, row_id: str) -> LedgerView:
        confirmed_toc(nid, scope)
        try:
            repo.delete_row(nid, scope, row_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
        return ledger_view(nid, scope)

    @router.post("/{nid}/{scope}/ledger/rows/{row_id}/confirm")
    def confirm_row(nid: str, scope: str, row_id: str, body: PersonRequest) -> LedgerView:
        confirmed_toc(nid, scope)
        row = next((r for r in repo.rows(nid, scope) if r.id == row_id), None)
        if row is None:
            raise HTTPException(404, f"장부 줄이 없다: {row_id}")
        if row.상태 == "충돌" and conflicting(repo.rows(nid, scope), row):
            raise HTTPException(409, f"{row.id}: 값이 다른 같은 빈칸이 남아 있습니다. 맞지 않는 줄을 지운 뒤 확인하세요")
        try:
            done = confirm(row, body.이름, today().isoformat())
        except ValueError as e:
            raise HTTPException(422, str(e))
        repo.update_row(nid, scope, row_id, done.model_dump(exclude={"id", "종류"}))
        return ledger_view(nid, scope)

    @router.get("/{nid}/{scope}/drafts")
    def get_drafts(nid: str, scope: str) -> DraftsView:
        c = confirmed(nid, scope)
        toc = repo.toc(nid, scope) or build_toc(c)
        return DraftsView(섹션=[DraftSlot(섹션=s, 초안=repo.draft(nid, scope, s.번호)) for s in toc.섹션],
                          열림실패=open_failures(nid, scope, c))

    def section_of(toc: Toc, number: str) -> Section:
        found = next((s for s in toc.섹션 if s.번호 == number), None)
        if found is None:
            raise HTTPException(404, f"섹션이 없다: {number}")
        return found

    @router.post("/{nid}/{scope}/drafts/{number}/generate")
    def generate(nid: str, scope: str, number: str) -> SectionDraft:
        c = confirmed(nid, scope)
        failures = open_failures(nid, scope, c)
        if failures:
            raise HTTPException(409, failures)
        section = section_of(repo.toc(nid, scope), number)
        current = repo.draft(nid, scope, number)
        if current and current.잠금:
            raise HTTPException(409, "사람이 고친 초안이라 잠겨 있습니다. 잠금을 풀어야 다시 생성합니다")
        cards = pinned_cards(nid, scope, set(section.요구))
        sources = card_sources([x for x in cards if isinstance(x, CaseCard)], [x for x in cards if isinstance(x, ProductCard)])
        llm = model()
        now = datetime.now().isoformat(timespec="seconds")
        draft = call_model(lambda: write_section(llm, section, c, repo.rows(nid, scope), sources, now))
        return repo.save_draft(nid, scope, draft)

    @router.put("/{nid}/{scope}/drafts/{number}")
    def edit_draft(nid: str, scope: str, number: str, body: DraftEdit) -> SectionDraft:
        confirmed_toc(nid, scope)
        current = repo.draft(nid, scope, number) or SectionDraft(섹션=number, 본문="")
        edited = current.model_copy(update={"본문": body.본문, "잠금": True, "고친사람": _person(body.고친사람), "다시확인": False})
        return repo.save_draft(nid, scope, edited)

    @router.post("/{nid}/{scope}/drafts/{number}/unlock")
    def unlock(nid: str, scope: str, number: str) -> SectionDraft:
        current = repo.draft(nid, scope, number)
        if current is None:
            raise HTTPException(404, f"초안이 없다: {number}")
        return repo.save_draft(nid, scope, current.model_copy(update={"잠금": False}))

    def review_inputs(nid: str, scope: str):
        toc = confirmed_toc(nid, scope)
        cards = pinned_cards(nid, scope)
        cases = [x for x in cards if isinstance(x, CaseCard)]
        products = [x for x in cards if isinstance(x, ProductCard)]
        return toc, cards, card_sources(cases, products)

    @router.get("/{nid}/{scope}/review")
    def get_review(nid: str, scope: str) -> list[ReviewItem]:
        toc, cards, sources = review_inputs(nid, scope)
        unconfirmed = [x.id for x in cards if x.확인상태 == UNCONFIRMED_CARD]
        return review(repo.drafts(nid, scope), toc, repo.rows(nid, scope), sources, unconfirmed)

    @router.get("/{nid}/{scope}/export.md")
    def export(nid: str, scope: str) -> PlainTextResponse:
        toc, cards, _ = review_inputs(nid, scope)
        text = export_markdown(repo.drafts(nid, scope), toc, repo.rows(nid, scope), cards, f"{nid} {scope}",
                               datetime.now().strftime("%Y-%m-%d %H:%M"))
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": "attachment; filename=export.md"})

    def card_pick(nid: str, scope: str, section: Section) -> CardPick:
        pins = evidence.pins(nid, scope)
        cases, products = evidence.cases(), evidence.products()
        project = evidence.project(nid, scope)
        chosen: set[str] = set()
        recommended = 0
        for rid in section.요구:
            pinned = {p.card_id for p in pins if p.R == rid}
            setting = evidence.requirement(nid, scope, rid)
            if pinned:
                chosen |= pinned
            elif not setting.근거없음:
                ctx = Context(고객=project.고객, 산업=project.산업, 공정=project.공정, 문제유형=setting.문제유형)
                top = recommend(cases, products, ctx)[:1]
                chosen |= {t.id for t in top}
                recommended += len(top)
        return CardPick(card_sources([c for c in cases if c.id in chosen], [p for p in products if p.id in chosen]), recommended)

    @router.post("/{nid}/{scope}/preview")
    def start_preview(nid: str, scope: str) -> Preview:
        c = criteria.latest(nid, scope)
        if c is None:
            raise HTTPException(404, "세부 기준표가 없습니다. 1단계 기준표 초안부터 만드세요")
        key = (nid, scope)
        if key in running:
            raise HTTPException(409, "미리보기를 이미 만드는 중입니다")
        saved = repo.toc(nid, scope)
        toc = saved or build_toc(c)
        ledger = repo.rows(nid, scope)
        llm = model()
        preview = repo.save_preview(nid, scope, Preview(만든시각=datetime.now().isoformat(timespec="seconds"),
                                                        전체섹션=len(toc.섹션)))
        running.add(key)

        def job() -> None:
            current = preview
            try:
                for section in toc.섹션:
                    done = preview_section(llm, section, c, ledger, card_pick(nid, scope, section), saved is not None)
                    current = repo.save_preview(nid, scope, current.model_copy(update={"섹션": [*current.섹션, done]}))
                repo.save_preview(nid, scope, current.model_copy(update={"상태": "완료"}))
            except Exception as e:
                repo.save_preview(nid, scope, current.model_copy(update={"상태": "실패", "오류": f"{type(e).__name__}: {e}"}))
            finally:
                running.discard(key)

        start(job)
        return preview

    @router.get("/{nid}/{scope}/preview")
    def get_preview(nid: str, scope: str) -> Preview:
        found = repo.preview(nid, scope)
        if found is None:
            raise HTTPException(404, "아직 만든 미리보기가 없습니다")
        if found.상태 == "진행 중" and (nid, scope) not in running:
            return found.model_copy(update={"상태": "실패", "오류": "중단됨(서버가 다시 켜졌거나 작업이 끊겼습니다). 다시 만드세요"})
        return found

    return router
