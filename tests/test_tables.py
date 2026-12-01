import zipfile
from pathlib import Path

import pytest

from notice_analyzer.tables import extract_tables, parse_rubric_table, rule_rubrics

REAL = Path(__file__).parent / "fixtures" / "real"

# 실측: 인천 MWC 공고 6쪽 표를 PyMuPDF find_tables 로 뽑은 모양(합쳐진 칸은 빈칸)
INCHEON = [
    ["구분", "평가항목", "평가기준", "배점"],
    ["정량 (20)", "글로벌 진출 역량", "◦'23~'25년 글로벌 진출 실적 보유 이력", "5"],
    ["", "", "◦글로벌 이벤트 참가 및 어워즈 수상 이력", "5"],
    ["", "", "◦제품 및 서비스 관련 해외 인증/특허 보유", "5"],
    ["", "인천소재", "◦공고일 기준 인천소재 본사(5점), 공장/연구소(3점)", "5"],
    ["정성 (80)", "기 술 성", "◦기업 보유 기술의 혁신성", "15"],
    ["", "사 업 성", "◦비즈니스 모델(BM) 명확성", "15"],
    ["", "글로벌 역량", "◦해외기업·기관과 사업추진 경험", "20"],
    ["", "참여 적정성", "◦신청기업의 지원 목적", "30"],
    ["합 계", "", "", "100"],
]

# 실측: 대구 AX R&D 공고 20쪽 표
DAEGU = [
    ["평가항목", "주요 세부 항목", "배점"],
    ["수행계획의 충실성 (30)", "∘ 과제 제안요청서(RFP)와의 부합성", "5"],
    ["", "∘ 목표의 구체성", "10"],
    ["", "∘ 연구내용 방법 및 추진전략의 적절성", "15"],
    ["연구개발과제의 창의성 (15)", "∘ 연구개발 도전·혁신성 및 창의성", "15"],
    ["연구개발 역량 (25)", "∘ 연구책임자의 원활한 연구 추진 가능성", "15"],
    ["", "∘ 참여연구원 등 연구조직 역량", "10"],
    ["성과활용 (30)", "∘ 사업화 계획 및 가능성", "10"],
    ["", "∘ 지역 기여도", "10"],
    ["", "∘ 기대효과", "10"],
]


def test_incheon_table():
    r = parse_rubric_table(INCHEON, "mwc.pdf", "6쪽")
    assert r.유형 == "A" and r.총점 == 100
    assert [(i.대항목, i.배점, i.방식) for i in r.항목] == [
        ("글로벌 진출 역량", 15, "정량"), ("인천소재", 5, "정량"), ("기술성", 15, "정성"),
        ("사업성", 15, "정성"), ("글로벌 역량", 20, "정성"), ("참여 적정성", 30, "정성")]
    assert [d.배점 for d in r.항목[0].세부] == [5, 5, 5]
    assert r.항목[0].세부[1].내용.startswith("◦글로벌 이벤트")
    assert r.출처.파일 == "mwc.pdf" and "6쪽" in r.출처.근거


def test_daegu_table_subtotals_from_names():
    r = parse_rubric_table(DAEGU, "ax.pdf", "20쪽")
    assert [(i.대항목, i.배점) for i in r.항목] == [
        ("수행계획의 충실성", 30), ("연구개발과제의 창의성", 15), ("연구개발 역량", 25), ("성과활용", 30)]
    assert r.총점 == 100  # 합계 줄이 없으면 대항목 합
    assert [d.배점 for d in r.항목[2].세부] == [15, 10]


def test_table_without_points_header_ignored():
    rows = [["구분", "내용"], ["신청기간", "12.1~12.20"], ["문의", "담당자"]]
    assert parse_rubric_table(rows, "a.pdf", "1쪽") is None


def test_sum_mismatch_rejected_for_llm_fallback():
    rows = [["평가항목", "배점"], ["기술성", "40"], ["사업성", "40"], ["합계", "100"]]
    assert parse_rubric_table(rows, "a.pdf", "1쪽") is None


def test_single_item_table_rejected():
    rows = [["평가항목", "배점"], ["기술성", "100"]]
    assert parse_rubric_table(rows, "a.pdf", "1쪽") is None


def test_points_with_unit_and_spaced_header():
    rows = [["평 가 항 목", "배  점"], ["기술성", "60점"], ["사업성", "40점"], ["계", "100점"]]
    r = parse_rubric_table(rows, "a.hwpx", "표1")
    assert [(i.대항목, i.배점) for i in r.항목] == [("기술성", 60), ("사업성", 40)]


def _hwpx_with_table(path: Path, cells: list[tuple[int, int, str, int]]):
    """cells: (row, col, text, rowSpan)."""
    ns = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"'
    rows: dict[int, list[str]] = {}
    for r, c, text, span in cells:
        tc = (f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p></hp:subList>'
              f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/><hp:cellSpan colSpan="1" rowSpan="{span}"/></hp:tc>')
        rows.setdefault(r, []).append(tc)
    nrows = max(r for r, *_ in cells) + 1
    ncols = max(c for _, c, *_ in cells) + 1
    trs = "".join(f"<hp:tr>{''.join(rows.get(i, []))}</hp:tr>" for i in range(nrows))
    xml = (f'<hs:sec {ns}><hp:p><hp:run><hp:t>평가기준</hp:t></hp:run></hp:p>'
           f'<hp:p><hp:run><hp:tbl rowCnt="{nrows}" colCnt="{ncols}">{trs}</hp:tbl></hp:run></hp:p></hs:sec>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/section0.xml", xml)


def test_hwpx_table_extracted_with_merged_cells(tmp_path):
    p = tmp_path / "a.hwpx"
    _hwpx_with_table(p, [
        (0, 0, "평가항목", 1), (0, 1, "세부", 1), (0, 2, "배점", 1),
        (1, 0, "기술성 (60)", 2), (1, 1, "혁신성", 1), (1, 2, "30", 1),
        (2, 1, "완성도", 1), (2, 2, "30", 1),
        (3, 0, "사업성", 1), (3, 1, "시장성", 1), (3, 2, "40", 1),
    ])
    tables = extract_tables(p)
    assert tables[0][1] == [["평가항목", "세부", "배점"], ["기술성 (60)", "혁신성", "30"],
                            ["", "완성도", "30"], ["사업성", "시장성", "40"]]
    rs = rule_rubrics(p)
    assert [(i.대항목, i.배점) for i in rs[0].항목] == [("기술성", 60), ("사업성", 40)]


def test_hwp_and_unknown_return_empty(tmp_path):
    p = tmp_path / "a.hwp"
    p.write_bytes(b"x")
    assert extract_tables(p) == [] and rule_rubrics(p) == []


@pytest.mark.skipif(not (REAL / "incheon_mwc.pdf").exists(), reason="실데이터 없음")
def test_real_incheon_pdf():
    rs = rule_rubrics(REAL / "incheon_mwc.pdf")
    assert [(i.대항목, i.배점) for i in rs[0].항목][-1] == ("참여 적정성", 30)
    assert rs[0].총점 == 100


# 실측: kordoc 이 스마트공장 공고 hwp 에서 돌려준 표 모양(머리 "평가 항목" 이 두 칸을 합쳐 세부 열 머리가 빈칸)
SMART = [
    ["평가 항목", "", "배점"],
    ["스마트공장 구축 필요성\n(30점)", "∘데이터 수집·분석 활용 계획", "15"],
    ["", "∘활용도", "15"],
    ["지원 적정성\n(35점)", "∘목적 부합", "15"],
    ["", "∘현재 모습", "10"],
    ["", "∘지능형공장 목표", "10"],
    ["공급기업 역량\n(15점)", "∘전문성", "15"],
    ["도입기업 역량\n(20점, 정량평가)", "∘매출액 증가율", "5"],
    ["", "∘영업이익 증가율", "5"],
    ["", "∘부채비율", "5"],
    ["", "∘수출실적 여부", "5"],
    ["총 점", "", "100"],
]


def test_merged_header_detail_column_and_subtotal_with_words():
    r = parse_rubric_table(SMART, "a.hwp", "12쪽")
    assert [(i.대항목, i.배점) for i in r.항목] == [
        ("스마트공장 구축 필요성", 30), ("지원 적정성", 35), ("공급기업 역량", 15), ("도입기업 역량", 20)]
    assert r.총점 == 100
    assert r.항목[3].방식 == "정량"
    assert [d.내용 for d in r.항목[1].세부] == ["∘목적 부합", "∘현재 모습", "∘지능형공장 목표"]


def test_hwp_tables_come_from_kordoc_bridge(tmp_path, monkeypatch):
    import notice_analyzer.tables as tb
    p = tmp_path / "a.hwp"
    p.write_bytes(b"x")
    monkeypatch.setattr(tb.kordoc_bridge, "hwp_tables", lambda path: [("3쪽", SMART)])
    rs = tb.rule_rubrics(p)
    assert rs[0].출처.근거 == "표 인식(규칙) · 3쪽"


def test_threshold_criteria_table_rejected():
    # 실측: 스마트공장 공고의 정량 기준표. 배점 열 아래가 "12%이상" 같은 구간이라 채점표가 아니다.
    rows = [["항목", "배점", "5점", "4점"],
            ["매출액증가율", "12%이상", "12%미만~9%이상", "9%미만"],
            ["영업이익증가율", "10%이상", "10%미만~7.5%이상", "7.5%미만"],
            ["부채비율", "60%미만", "60%이상", "100%이상"]]
    assert parse_rubric_table(rows, "a.hwp", "1쪽") is None


def test_without_total_row_sum_must_be_100():
    rows = [["평가항목", "배점"], ["기술성", "50"], ["사업성", "32"]]
    assert parse_rubric_table(rows, "a.hwp", "1쪽") is None


def test_subtotal_bonus_penalty_rows_separated():
    rows = [["평가항목", "배점"], ["기업 건실도", "50"], ["기술력", "20"], ["지역 경제 기여도", "30"],
            ["소계", "100"], ["가점 사항", "20"], ["감점 사항", "8"], ["합계", "100"]]
    r = parse_rubric_table(rows, "a.hwp", "1쪽")
    assert [(i.대항목, i.배점) for i in r.항목] == [("기업 건실도", 50), ("기술력", 20), ("지역 경제 기여도", 30)]
    assert r.가점 == ["가점 사항: 최대 20점"] and r.감점 == ["감점 사항: 최대 8점"]


def test_bonus_row_with_parenthesized_points():
    # 실측(스마트공장 14쪽): "가점(5점)" 행, 배점 칸 "(5)"
    rows = [["평가 항목", "", "배점"], ["기술성\n(60점)", "∘혁신성", "60"], ["사업성\n(40점)", "∘시장성", "40"],
            ["가점(5점)", "-", "(5)"], ["합 계", "", "100"]]
    r = parse_rubric_table(rows, "a.hwp", "14쪽")
    assert r.가점 == ["가점: 최대 5점"]
    assert [(i.대항목, i.배점) for i in r.항목] == [("기술성", 60), ("사업성", 40)]
