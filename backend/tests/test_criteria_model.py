from notice_analyzer.criteria.model import (
    Criteria, Gate, Item, Limit, Limits, Requirement, exit_failures, next_requirement_number,
)

한도_이름 = ("분량한도", "지원한도", "부담비율", "사업기간")


def sample_criteria(범위="범위A", 항목합=None, 항목=None, 요구=None, 한도_비움=False):
    if 항목 is None:
        항목 = [Item(코드="S2", 배점=항목합 if 항목합 is not None else 100)]
    if 요구 is None:
        요구 = [Requirement(번호="R01", 문장="a", 출처="공고 1장", 담당="S2")]
    if 한도_비움:
        한도 = Limits(**{n: Limit(값=None, 단위="") for n in 한도_이름})
    else:
        한도 = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True) for n in 한도_이름})
    return Criteria(
        공고ID="N-1", 범위=범위, 관문=[Gate(코드="G1", 문장="g")], 항목=항목, 요구=요구, 한도=한도,
    )


def test_exit_failures_lists_each_unmet_condition():
    c = sample_criteria(범위="", 항목합=90, 요구=[Requirement(번호="R01", 문장="a", 담당="기타")], 한도_비움=True)
    f = exit_failures(c)
    assert "신청 범위가 비어 있다" in f
    assert "배점 합계가 100이 아니다 (90)" in f
    assert "담당 항목이 없는 요구 문장: R01" in f
    assert "출처가 없는 요구 문장: R01" in f
    assert "값이 없는 한도: 분량한도, 지원한도, 부담비율, 사업기간" in f


def test_exit_failures_ignores_deleted_requirements_and_reference_items():
    c = sample_criteria(항목=[Item(코드="S1", 배점=None), Item(코드="S2", 배점=100)],
                        요구=[Requirement(번호="R01", 문장="a", 출처="공고 1장", 담당="S2"),
                              Requirement(번호="R02", 문장="b", 삭제=True)])
    assert exit_failures(c) == []


def test_sum_tolerance_accepts_rounded_scores():
    c = sample_criteria(항목=[Item(코드="S2", 배점=26.7), Item(코드="S3", 배점=73.33)])
    assert not any("배점 합계" in x for x in exit_failures(c))


def test_next_number_counts_deleted():
    reqs = [Requirement(번호="R01", 문장="a"), Requirement(번호="R02", 문장="b", 삭제=True)]
    assert next_requirement_number(reqs) == "R03"
    assert next_requirement_number([]) == "R01"


def test_next_number_goes_to_three_digits_after_99():
    assert next_requirement_number([Requirement(번호="R99", 문장="a")]) == "R100"
