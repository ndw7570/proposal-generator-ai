from notice_analyzer.evidence.model import CaseCard, LinkedCase, ProductCard
from notice_analyzer.evidence.score import (
    Context, linked_cases, rank, recommend, same_product_candidates, score_case, score_product,
)

CTX = Context(고객="가나공업㈜", 산업="사출", 공정=["사출 성형"], 문제유형=["예측"])


def case(id, **kw):
    base = dict(id=id, 종류="실적", 주장="a", 출처="L1")
    base.update(kw)
    return CaseCard(**base)


def product(id, **kw):
    base = dict(id=id, 대표이름=f"제품{id}", 한줄설명="a", 출처="L1")
    base.update(kw)
    return ProductCard(**base)


def test_case_score_rules():
    full = case("A-1", 종류="사례", 고객="가나공업", 산업="사출", 공정=["사출 성형"], 문제유형=["예측"], 효과수치="3% → 1%")
    assert score_case(full, CTX)[0] == 3 + 2 + 1 + 2
    assert score_case(case("A-2", 문제유형=["예측"]), CTX)[0] == 1
    assert score_case(case("A-3", 문제유형=["인식"], 공정=["사출 성형"]), CTX)[0] == 0
    assert score_case(case("A-4", 효과수치="3% → 1%"), CTX)[0] == 0
    reasons = score_case(full, CTX)[1]
    assert reasons == ["같은 고객 +3", "같은 문제 유형 · 공정 +2", "같은 산업 +1", "효과 수치 +2"]


def test_product_score_rules():
    assert score_product(product("P-1", 문제유형=["예측"], 공정=["사출 성형"]), CTX)[0] == 3
    assert score_product(product("P-2"), CTX)[0] == 0


def test_rank_keeps_zero_scores_and_recommend_takes_three():
    cases = [case("A-1", 문제유형=["예측"]), case("A-2"), case("A-3", 고객="가나공업")]
    products = [product("P-1", 문제유형=["예측"], 공정=["사출 성형"])]
    ranked = rank(cases, products, CTX)
    assert [(c.id, c.score) for c in ranked] == [("A-3", 3), ("P-1", 3), ("A-1", 1), ("A-2", 0)]
    assert [c.id for c in recommend(cases, products, CTX)] == ["A-3", "P-1", "A-1"]
    assert ranked[1].kind == "제품"


def test_linked_cases_marks_guess_and_missing():
    p = product("P-1", 연결사례=[LinkedCase(id="A-1", 추정=True), LinkedCase(id="Z-9", 추정=False)])
    found = linked_cases(p, [case("A-1")])
    assert [(c.id, c.추정, c.missing) for c in found] == [("A-1", True, False), ("Z-9", False, True)]


def test_same_product_candidates_by_any_name():
    products = [product("P-1", 대표이름="Recipe.AI", 다른이름=["생산조건 최적화 AI"]), product("P-2", 대표이름="Quality.AI")]
    assert same_product_candidates("recipe ai", products) == ["P-1"]
    assert same_product_candidates("생산조건 최적화AI", products) == ["P-1"]
    assert same_product_candidates("Vision.AI", products) == []


def test_same_customer_needs_same_name_not_substring():
    ctx = Context(고객="LG화학")
    assert score_case(case("A-1", 고객="LG"), ctx)[0] == 0
    assert score_case(case("A-2", 고객="(주)LG화학"), ctx)[0] == 3
    assert score_case(case("A-3", 고객="LG화학 여수공장"), ctx)[0] == 3
