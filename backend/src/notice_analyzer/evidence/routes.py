from collections.abc import Callable
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..criteria.model import Requirement
from ..criteria.repo import CriteriaRepo
from .model import CaseCard, ProductCard, check_reasons, mask
from .repo import CardState, EvidenceRepo, Pin, Project, RequirementSetting, exit_failures
from .score import Candidate, Context, linked_cases, rank, recommend

NOT_CONFIRMED = "1단계 세부 기준표를 먼저 확정하세요"


class CaseView(CaseCard):
    편집: CardState
    확인사유: list[str]
    초안문장: str
    초안효과: str


class ProductView(ProductCard):
    편집: CardState
    구분명: str


class Cards(BaseModel):
    cases: list[CaseView]
    products: list[ProductView]


class RequirementView(BaseModel):
    요구: Requirement
    설정: RequirementSetting
    고정: list[Pin]


class Candidates(BaseModel):
    추천: list[Candidate]
    전체: list[Candidate]


class ConflictChoice(BaseModel):
    take_new: bool


class PinRequest(BaseModel):
    R: str
    card_id: str


def _case_view(card: CaseCard, state: CardState, today: date) -> CaseView:
    return CaseView(**card.model_dump(), 편집=state, 확인사유=check_reasons(card, today), 초안문장=mask(card.주장, card),
                    초안효과=mask(card.효과수치, card))


def make_evidence_router(repo: EvidenceRepo, criteria: CriteriaRepo, today: Callable[[], date] = date.today) -> APIRouter:
    router = APIRouter(prefix="/api/evidence")

    def requirements(notice_id: str, scope: str) -> list[Requirement]:
        found = criteria.latest(notice_id, scope)
        if found is None or found.상태 != "확정":
            raise HTTPException(409, NOT_CONFIRMED)
        return [r for r in found.요구 if not r.삭제]

    def requirement(notice_id: str, scope: str, R: str) -> Requirement:
        for r in requirements(notice_id, scope):
            if r.번호 == R:
                return r
        raise HTTPException(404, f"요구 문장이 없습니다: {R}")

    @router.get("/cards")
    def cards() -> Cards:
        return Cards(cases=[_case_view(c, repo.card_state(c.id), today()) for c in repo.cases()],
                     products=[ProductView(**p.model_dump(), 편집=repo.card_state(p.id), 구분명=p.구분) for p in repo.products()])

    @router.patch("/cards/{card_id}")
    def edit_card(card_id: str, body: dict[str, Any]) -> CardState:
        try:
            repo.edit_card(card_id, body)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(422, str(e))
        return repo.card_state(card_id)

    @router.post("/cards/{card_id}/conflicts/{field}")
    def resolve_conflict(card_id: str, field: str, body: ConflictChoice) -> CardState:
        try:
            repo.resolve_conflict(card_id, field, body.take_new)
        except LookupError as e:
            raise HTTPException(404, str(e))
        return repo.card_state(card_id)

    @router.get("/{notice_id}/{scope}/project")
    def get_project(notice_id: str, scope: str) -> Project:
        return repo.project(notice_id, scope)

    @router.put("/{notice_id}/{scope}/project")
    def put_project(notice_id: str, scope: str, body: Project) -> Project:
        repo.set_project(notice_id, scope, body)
        return body

    @router.get("/{notice_id}/{scope}/requirements")
    def list_requirements(notice_id: str, scope: str) -> list[RequirementView]:
        pins = repo.pins(notice_id, scope)
        return [RequirementView(요구=r, 설정=repo.requirement(notice_id, scope, r.번호),
                                고정=[p for p in pins if p.R == r.번호])
                for r in requirements(notice_id, scope)]

    @router.put("/{notice_id}/{scope}/requirements/{R}")
    def put_requirement(notice_id: str, scope: str, R: str, body: RequirementSetting) -> RequirementSetting:
        requirement(notice_id, scope, R)
        try:
            repo.set_requirement(notice_id, scope, R, body.근거없음, body.문제유형)
        except ValueError as e:
            raise HTTPException(409, str(e))
        return body

    @router.get("/{notice_id}/{scope}/candidates")
    def candidates(notice_id: str, scope: str, R: str) -> Candidates:
        requirement(notice_id, scope, R)
        project = repo.project(notice_id, scope)
        ctx = Context(고객=project.고객, 산업=project.산업, 공정=project.공정,
                      문제유형=repo.requirement(notice_id, scope, R).문제유형)
        cases, products = repo.cases(), repo.products()
        return Candidates(추천=recommend(cases, products, ctx), 전체=rank(cases, products, ctx))

    @router.get("/products/{product_id}/linked")
    def linked(product_id: str) -> list[Candidate]:
        for p in repo.products():
            if p.id == product_id:
                return linked_cases(p, repo.cases())
        raise HTTPException(404, f"제품 카드가 없습니다: {product_id}")

    @router.post("/{notice_id}/{scope}/pins")
    def pin(notice_id: str, scope: str, body: PinRequest) -> list[Pin]:
        requirement(notice_id, scope, body.R)
        try:
            repo.pin(notice_id, scope, body.R, body.card_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(409, str(e))
        return repo.pins(notice_id, scope)

    @router.delete("/{notice_id}/{scope}/pins")
    def unpin(notice_id: str, scope: str, R: str, card_id: str) -> list[Pin]:
        requirement(notice_id, scope, R)
        try:
            repo.unpin(notice_id, scope, R, card_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
        return repo.pins(notice_id, scope)

    @router.get("/{notice_id}/{scope}/exit")
    def exit_check(notice_id: str, scope: str) -> list[str]:
        return exit_failures(repo, notice_id, scope, requirements(notice_id, scope))

    return router
