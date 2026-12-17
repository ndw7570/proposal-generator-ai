import pytest

from notice_analyzer.criteria.model import (
    Criteria, Gate, Item, Limit, Limits, Requirement, complete_items, exit_failures, next_requirement_number,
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
        공고ID="N-1", 범위=범위, 유형="고객향", 관문=[Gate(코드="G1", 문장="g", 출처="공고 1장")], 항목=항목, 요구=요구, 한도=한도,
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


def test_exit_fails_when_type_blank():
    c = sample_criteria().model_copy(update={"유형": ""})
    assert "공고 유형이 비어 있다" in exit_failures(c)


def test_exit_fails_when_gate_source_blank():
    c = Criteria.model_validate(sample_criteria().model_dump() | {"관문": [
        {"코드": "G1", "문장": "g", "출처": "공고 1장"}, {"코드": "의무", "문장": "h"}, {"코드": "의무", "문장": "i", "출처": " "}]})
    assert "출처가 없는 관문: 의무-1, 의무-2" in exit_failures(c)


def test_exit_fails_when_limit_value_has_no_source():
    c = sample_criteria()
    c.한도.분량한도 = Limit(값=30, 단위="쪽", 출처="")
    c.한도.지원한도 = Limit(값=5, 단위="억원", 출처="공고 1장")
    assert "출처가 없는 한도 값: 분량한도" in exit_failures(c)


def test_gate_ids_assigned_unique_per_code():
    c = Criteria.model_validate(sample_criteria().model_dump() | {"관문": [{"코드": "G1", "문장": "a"}, {"코드": "의무", "문장": "b"},
                                                          {"코드": "의무", "문장": "c"}, {"코드": "G1", "문장": "d"}]})
    assert [g.id for g in c.관문] == ["G1-1", "의무-1", "의무-2", "G1-2"]


def test_gate_ids_kept_and_gaps_filled():
    c = Criteria.model_validate(sample_criteria().model_dump() | {"관문": [
        {"id": "G1-2", "코드": "G1", "문장": "a"}, {"코드": "G1", "문장": "b"}]})
    assert [g.id for g in c.관문] == ["G1-2", "G1-1"]


def test_duplicate_gate_ids_rejected():
    with pytest.raises(ValueError):
        Criteria.model_validate(sample_criteria().model_dump() | {"관문": [
            {"id": "x", "코드": "G1", "문장": "a"}, {"id": "x", "코드": "G2", "문장": "b"}]})


def test_complete_items_fills_orders_and_rejects_duplicates():
    items = complete_items([Item(코드="S3", 배점=40), Item(코드="S1", 배점=60)])
    assert [(i.코드, i.배점) for i in items] == [("S1", 60), ("S2", None), ("S3", 40)] + [(f"S{n}", None) for n in range(4, 10)]
    with pytest.raises(ValueError):
        complete_items([Item(코드="S1", 배점=1), Item(코드="S1", 배점=2)])
