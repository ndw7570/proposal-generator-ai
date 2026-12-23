from notice_analyzer.writing.checks import (
    PlanRow, check_citations, check_internal_marks, check_plan_lines, check_tech_table,
    mark_unsupported, parse_check_table, strip_internal_marks,
)
from notice_analyzer.writing.scope import scope_paragraph

SOURCES = {
    "C-01": "설비(PLC/HMI) 기반 공정 데이터 수집 체계 구축 ERP 연계",
    "B-01": "제조원가 차이 약 1000원/kg",
}


def codes(findings):
    return [f.code for f in findings]


def test_citation_flags_names_missing_from_cited_row():
    text = "- 연동 대상: PLC, MES, OPC UA, ERP [근거 C-01]"
    found = check_citations(text, SOURCES)
    assert codes(found) == ["5-2"]
    assert "MES" in found[0].message and "OPC UA" in found[0].message
    assert "ERP" not in found[0].message and "PLC" not in found[0].message


def test_citation_numbers_ignore_commas_and_short_form():
    assert check_citations("- 원가 차이 1,000원/kg [B-01]", SOURCES) == []
    found = check_citations("- 원가 차이 2,000원/kg [B-01]", SOURCES)
    assert "2000" in found[0].message


def test_citation_unknown_id():
    found = check_citations("- 무엇 [근거 C-99]", SOURCES)
    assert codes(found) == ["5-2"] and "C-99" in found[0].message


def test_citation_name_matching_ignores_case_and_separators():
    assert check_citations("- plc/hmi 수집 [C-01]", SOURCES) == []


def test_sentences_without_citation_are_not_checked_here():
    assert check_citations("- MES 를 쓴다", SOURCES) == []


def test_mark_unsupported_appends_needs_data_on_that_line():
    text = "첫 줄\n- 연동 대상: MES [근거 C-01]"
    marked = mark_unsupported(text, check_citations(text, SOURCES))
    first, second = marked.split("\n")
    assert first == "첫 줄"
    assert second.endswith("NEEDS DATA(근거에 없음: MES)")


def test_strip_internal_marks_removes_all_internal_ids():
    text = "- 수집 체계 구축 (인포트롤) [근거 C-01] (문제6, 문제14) (R22, R23) (C-01, C-02) [B-01, T-02]"
    stripped = strip_internal_marks(text)
    assert stripped == "- 수집 체계 구축 (인포트롤)"
    assert check_internal_marks(stripped) == []
    assert codes(check_internal_marks(text)) == ["7-23"]


PLAN = [
    PlanRow("C-01", "실행", "설비(PLC/HMI) 기반 공정 데이터 수집 체계 구축", "인포트롤", "1년차"),
    PlanRow("C-19", "실행", "공정 제어 로직 고도화 및 적용 확대", "인포트롤", "2년차"),
    PlanRow("C-43", "실행", "유량계 : 이성화설비 배출 유량 제어 자동화", "", "전체"),
]


def test_plan_lines_pass_when_org_and_year_match():
    text = "- 1년차: 기반 구축\n  - 데이터 수집 체계 구축 (인포트롤) [근거 C-01]"
    assert check_plan_lines(text, PLAN) == []


def test_action_line_without_plan_citation_is_outside_plan():
    text = "- 디지털트윈 시뮬레이터 구축 (인터엑스)"
    assert codes(check_plan_lines(text, PLAN)) == ["7-19"]


def test_filled_blank_org_and_wrong_year():
    text = "- 1년차: 기반\n  - 유량 제어 자동화 (인터엑스) [근거 C-43]\n  - 제어 로직 고도화 (인포트롤) [근거 C-19]"
    found = check_plan_lines(text, PLAN)
    assert codes(found) == ["7-20", "7-20", "7-20"]
    assert [f.line for f in found] == [2, 2, 3]


def test_blank_org_written_as_needs_data_passes():
    assert check_plan_lines("- 유량 제어 자동화 (NEEDS DATA) [근거 C-43]", PLAN) == []


CHECK_TABLE = """| 기본기술 | 기계학습(머신러닝) | V | 딥러닝 | V | 자연어처리(NLP) |  |
| 영상·이미지 인식 | V | 강화학습 |  | 기타(      ) |  |"""


def test_parse_check_table():
    table = parse_check_table(CHECK_TABLE)
    assert table["기계학습"] is True and table["강화학습"] is False and table["자연어처리"] is False
    assert table["영상·이미지 인식"] is True
    assert "기타" not in table


def test_unchecked_technology_in_body():
    found = check_tech_table("- 강화학습: 의사결정\n- 딥러닝: NIR 보정", parse_check_table(CHECK_TABLE))
    assert codes(found) == ["7-21"] and found[0].line == 1


def test_scope_paragraph_uses_plan_rows_only():
    text = scope_paragraph(
        PLAN + [PlanRow("C-60", "제외", "신규 라인 증설", "", "전체")],
        {"R29": "사업 구상에 디지털트윈 시뮬레이터가 없어 이번 범위에서 뺀다"},
    )
    assert "설비(PLC/HMI) 기반 공정 데이터 수집 체계 구축 (인포트롤)" in text
    assert "유량계 : 이성화설비 배출 유량 제어 자동화" in text
    assert "R29" in text and "디지털트윈 시뮬레이터가 없어" in text
    assert "신규 라인 증설" in text
    assert "에너지" not in text


def test_year_heading_scope_ends_at_same_indent():
    text = "- 1년차: 기반\n  - 데이터 수집 체계 구축 (인포트롤) [근거 C-01]\n- 유량 제어 자동화 (NEEDS DATA) [근거 C-43]"
    assert check_plan_lines(text, PLAN) == []


def test_parenthesis_inside_row_text_is_not_an_org():
    plan = [PlanRow("C-14", "산출물", "현장 관리도(엑셀) 기반 데이터셋", "", "1년차"),
            PlanRow("C-44", "인프라", "AI AGENT SERVER (특고압 서버실)", "", "전체")]
    text = "- 현장 관리도(엑셀) 기반 데이터셋 [근거 C-14]\n- AI AGENT SERVER (특고압 서버실) [근거 C-44]"
    assert check_plan_lines(text, plan) == []


def test_ids_in_parentheses_are_checked_as_citations():
    found = check_citations("- 연동 대상: PLC, MES (C-01)", SOURCES)
    assert codes(found) == ["5-2"] and "MES" in found[0].message
