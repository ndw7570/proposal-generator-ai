from datetime import date

from notice_analyzer.evidence.model import CaseCard, ProductCard, check_reasons, mask

TODAY = date(2026, 12, 23)


def case(**kw):
    base = dict(id="DS-01", 종류="사례", 주장="가나공업 라인의 불량을 줄였다", 출처="L10",
                고객="가나공업㈜", 산업="자동차부품", 공정=["사출"], 문제유형=["예측"], 주체="인터엑스",
                효과수치="불량률 3% → 1%", 연도=2025, 상태="완료", 수치증빙=True)
    base.update(kw)
    return CaseCard(**base)


def test_defaults_are_cautious():
    c = CaseCard(id="KP-01", 종류="실적", 주장="a", 출처="L1")
    assert c.실명허락 == "모름" and c.확인상태 == "확인 필요" and c.수치증빙 is False


def test_check_reasons():
    assert check_reasons(case(), TODAY) == []
    assert check_reasons(case(연도=2022), TODAY) == ["3년이 넘은 근거"]
    assert check_reasons(case(연도=None), TODAY) == ["날짜 없음"]
    assert check_reasons(case(수치증빙=False), TODAY) == ["수치 증빙 없음"]
    assert check_reasons(case(상태="진행 중"), TODAY) == ["진행 중인 과제"]


def test_mask_hides_customer_unless_allowed():
    assert mask("가나공업㈜ 라인과 가나공업 창고", case()) == "자동차부품 A사 라인과 자동차부품 A사 창고"
    assert mask("(주)가나공업 라인", case()) == "자동차부품 A사 라인"
    assert mask("가나공업㈜ 라인", case(실명허락="예")) == "가나공업㈜ 라인"
    assert mask("가나공업 라인", case(산업="")) == "A사 라인"
    assert mask("아무 문장", case(고객="")) == "아무 문장"


def test_product_kind_comes_from_id():
    assert ProductCard(id="P-01", 대표이름="A", 한줄설명="a", 출처="L1").구분 == "판매·개발 중"
    assert ProductCard(id="X-02", 대표이름="B", 한줄설명="b", 출처="L1").구분 == "과제 산출물"
    assert ProductCard(id="Q-01", 대표이름="C", 한줄설명="c", 출처="L1").구분 == "참여기관"
