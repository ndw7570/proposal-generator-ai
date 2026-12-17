from pathlib import Path

import pytest

from notice_analyzer.criteria.markdown import load_criteria_md
from notice_analyzer.criteria.model import Criteria, Limit, Limits, Requirement
from notice_analyzer.criteria.quality import PASS_OWNER, PASS_RECALL, QualityScore, score_draft

FIXTURES = Path(__file__).parent / "fixtures" / "criteria"


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def crit(rows, deleted=()):
    limit = Limit(값=None, 단위="", 공고에없음=True)
    return Criteria(
        공고ID="P", 범위="범위", 관문=[], 항목=[],
        요구=[Requirement(번호=n, 문장=s, 담당=o, 삭제=n in deleted) for n, s, o in rows],
        한도=Limits(분량한도=limit, 지원한도=limit, 부담비율=limit, 사업기간=limit),
    )


def test_identical_draft_scores_one():
    gold = load_criteria_md(read("kepco.md"), "P")
    s = score_draft(gold, gold)
    assert (s.뽑은비율, s.담당일치비율) == (1.0, 1.0)


def test_half_extracted_wrong_owner():
    gold = crit([("R01", "현장 문제를 기반으로 기술을 매칭한다", "S1"), ("R02", "실증 뒤 첫 구매로 잇는다", "S8")])
    draft = crit([("R01", "현장 문제를 기반으로 기술을 매칭한다", "S2")])
    s = score_draft(draft, gold)
    assert s.뽑은비율 == 0.5 and s.담당일치비율 == 0.0
    assert s.짝 == [("R01", "R01")]


def test_deleted_requirements_excluded_both_sides():
    gold = crit([("R01", "가나다라마바사", "S1"), ("R02", "전혀 다른 문장입니다", "S2")], deleted=("R02",))
    draft = crit([("R01", "가나다라마바사", "S1"), ("R09", "전혀 다른 문장입니다", "S2")], deleted=("R09",))
    s = score_draft(draft, gold)
    assert s.짝 == [("R01", "R01")] and s.뽑은비율 == 1.0


def test_draft_sentence_used_once_and_ties_pick_earlier():
    gold = crit([("R01", "동일한 문장", "S1"), ("R02", "동일한 문장", "S1")])
    draft = crit([("R05", "동일한 문장", "S1"), ("R06", "동일한 문장", "S1")])
    s = score_draft(draft, gold)
    assert s.짝 == [("R01", "R05"), ("R02", "R06")]


def test_zero_matches_owner_ratio_zero():
    gold = crit([("R01", "가나다라마바사", "S1")])
    draft = crit([("R01", "zzzzzzzz", "S1")])
    s = score_draft(draft, gold)
    assert (s.뽑은비율, s.담당일치비율, s.짝) == (0.0, 0.0, [])


def test_empty_gold_raises():
    with pytest.raises(ValueError):
        score_draft(crit([("R01", "문장", "S1")]), crit([]))


def test_pass_property():
    assert QualityScore(뽑은비율=PASS_RECALL, 담당일치비율=PASS_OWNER, 짝=[]).통과
    assert not QualityScore(뽑은비율=PASS_RECALL - 0.01, 담당일치비율=1.0, 짝=[]).통과
    assert not QualityScore(뽑은비율=1.0, 담당일치비율=PASS_OWNER - 0.01, 짝=[]).통과
