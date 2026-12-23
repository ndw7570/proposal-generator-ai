import re
from typing import Literal

from pydantic import BaseModel

from .model import COMPANY_MARKS, CaseCard, ProductCard

RECOMMEND_COUNT = 3


class Context(BaseModel):
    고객: str = ""
    산업: str = ""
    공정: list[str] = []
    문제유형: list[str] = []


class Candidate(BaseModel):
    id: str
    kind: Literal["사례", "실적", "제품"]
    score: int
    reasons: list[str] = []
    추정: bool = False
    missing: bool = False


def _squash(text: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", COMPANY_MARKS.sub("", text).lower())


def _company(name: str) -> str:
    return _squash(COMPANY_MARKS.sub("", name).split()[0]) if name.split() else ""


def _overlaps(a: list[str], b: list[str]) -> bool:
    return any(x and y and (x in y or y in x) for x in map(_squash, a) for y in map(_squash, b))


def score_case(card: CaseCard, ctx: Context) -> tuple[int, list[str]]:
    points: list[tuple[int, str]] = []
    if ctx.고객 and card.고객 and _company(card.고객) == _company(ctx.고객):
        points.append((3, "같은 고객 +3"))
    same_type = _overlaps(card.문제유형, ctx.문제유형)
    if same_type and _overlaps(card.공정, ctx.공정):
        points.append((2, "같은 문제 유형 · 공정 +2"))
    elif same_type:
        points.append((1, "같은 문제 유형 +1"))
    if ctx.산업 and card.산업 and _overlaps([card.산업], [ctx.산업]):
        points.append((1, "같은 산업 +1"))
    if card.종류 == "사례" and card.효과수치:
        points.append((2, "효과 수치 +2"))
    return sum(p for p, _ in points), [r for _, r in points]


def score_product(card: ProductCard, ctx: Context) -> tuple[int, list[str]]:
    points: list[tuple[int, str]] = []
    if _overlaps(card.문제유형, ctx.문제유형):
        points.append((1, "같은 문제 유형 +1"))
    if _overlaps(card.공정, ctx.공정):
        points.append((2, "같은 공정 +2"))
    return sum(p for p, _ in points), [r for _, r in points]


def rank(cases: list[CaseCard], products: list[ProductCard], ctx: Context) -> list[Candidate]:
    found = [Candidate(id=c.id, kind=c.종류, score=s, reasons=r) for c in cases for s, r in [score_case(c, ctx)]]
    found += [Candidate(id=p.id, kind="제품", score=s, reasons=r) for p in products for s, r in [score_product(p, ctx)]]
    return sorted(found, key=lambda c: (-c.score, c.id))


def recommend(cases: list[CaseCard], products: list[ProductCard], ctx: Context) -> list[Candidate]:
    return rank(cases, products, ctx)[:RECOMMEND_COUNT]


def linked_cases(product: ProductCard, cases: list[CaseCard]) -> list[Candidate]:
    by_id = {c.id: c for c in cases}
    return [
        Candidate(id=link.id, kind=by_id[link.id].종류 if link.id in by_id else "사례", score=0,
                  추정=link.추정, missing=link.id not in by_id)
        for link in product.연결사례
    ]


def same_product_candidates(name: str, products: list[ProductCard]) -> list[str]:
    key = _squash(name)
    return [p.id for p in products if key and key in {_squash(n) for n in [p.대표이름, *p.다른이름]}]
