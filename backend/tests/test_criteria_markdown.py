from pathlib import Path

import pytest

from notice_analyzer.criteria.markdown import load_criteria_md

FIXTURES = Path(__file__).parent / "fixtures" / "criteria"


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_daesang_gold():
    c = load_criteria_md(read("daesang.md"), "PBLN_TEST1")
    assert len([r for r in c.요구 if not r.삭제]) == 36
    assert {i.코드: i.배점 for i in c.항목} == {"S1": 20, "S2": 20, "S3": 15, "S4": 0, "S5": 25, "S6": 5, "S7": 10, "S8": 5, "S9": 0}
    assert c.요구[0].번호 == "R01" and c.요구[0].담당 == "S8"
    assert c.상태 == "확정" and c.확정일 == "2026-12-17"
    assert [g.코드 for g in c.관문][:5] == ["G1", "G2", "G3", "G4", "G5"]


def test_daesang_extras():
    c = load_criteria_md(read("daesang.md"), "PBLN_TEST1")
    assert c.관문[-1].코드 == "의무"
    assert c.범위.startswith("제조 공정·생산 AX")
    assert all(i.층1 and i.층2 and i.층3 for i in c.항목)
    assert all(getattr(c.한도, n).값 is None and not getattr(c.한도, n).공고에없음
               for n in ("분량한도", "지원한도", "부담비율", "사업기간"))


def test_kepco_gold_reference_items_and_annotated_owner():
    c = load_criteria_md(read("kepco.md"), "PBLN_TEST2")
    scores = {i.코드: i.배점 for i in c.항목}
    assert scores["S1"] is None and scores["S9"] is None
    assert abs(sum(v for v in scores.values() if v) - 100) <= 0.05
    assert len(c.요구) == 30
    assert next(r for r in c.요구 if r.번호 == "R08").담당 == "S6"


def test_missing_section_raises():
    with pytest.raises(ValueError, match="## 3. 요구 문장"):
        load_criteria_md("# 세부 기준표: x\n", "PBLN_X")


def test_missing_item_rows_filled_in_order():
    text = read("kepco.md")
    lines = [ln for ln in text.splitlines() if not ln.startswith("| S5 ")]
    c = load_criteria_md("\n".join(lines), "PBLN_TEST2")
    assert [i.코드 for i in c.항목] == [f"S{n}" for n in range(1, 10)]
    assert next(i for i in c.항목 if i.코드 == "S5").배점 is None


def test_duplicate_item_row_raises():
    text = read("kepco.md").replace("| S6 체계·역할 | 기본 | 9.3 |", "| S5 체계·역할 | 기본 | 9.3 |")
    with pytest.raises(ValueError, match="겹친다"):
        load_criteria_md(text, "PBLN_TEST2")
