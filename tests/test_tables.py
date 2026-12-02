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


# ---- 배점 열 없는 표: 배점이 이름 괄호 안에만 있다 (2026-12-02 표본 50건에서 놓친 모양) ----

# 실측: 청년 테크업 공고 3쪽(kordoc). 세부 배점은 내용 끝 괄호.
TECHUP = [
    ["평가항목(비중)", "내용"],
    ["기업 현황(10)", "- 기술 적합성, 조직, 재무 역량"],
    ["거래 관계(15)", "- 대구·경북 내 기업과 거래 비중\n※ 서식 제1호에 기재"],
    ["과제 수행 역량\n(65)", "- 기술성 및 사업화 가능성(25)"],
    ["", "- 과제 실행 및 운영 역량(25)"],
    ["", "- 후속 R&D 지원사업 등 성과 확산 가능성(15)"],
    ["파급효과(10)", "- 지역 기여도"],
]


def test_named_points_table_without_points_column():
    r = parse_rubric_table(TECHUP, "t.hwp", "3쪽")
    assert [(i.대항목, i.배점) for i in r.항목] == [
        ("기업 현황", 10), ("거래 관계", 15), ("과제 수행 역량", 65), ("파급효과", 10)]
    assert [d.배점 for d in r.항목[2].세부] == [25, 25, 15]
    assert r.항목[2].세부[0].내용 == "- 기술성 및 사업화 가능성"
    assert r.총점 == 100


# 실측(축약): 청년어촌정착 공고. 2단(평가지표→평가항목) + 척도 열, 한 표가 두 쪽(두 표)으로 갈라짐.
FISH_1 = [
    ["평가\n지표", "평가\n항목", "평가내용", "평가척도", "", ""],
    ["수산업\n경영비전\n(30)", "장기\n계획\n(10)", "1. 계획이 구체적인가?", "10", "8", "6"],
    ["", "", "", "□", "□", "□"],
    ["", "", "평가방법 : 연도별 목표 확인", "", "", ""],
    ["", "경영\n방법\n(20)", "2. 방법이 구체적인가?", "10", "8", "6"],
    ["경영계획\n구체성\n(50)", "품목\n선정\n(25)", "4. 품목이 명확한가?", "5", "4", "3"],
    ["", "판매\n계획\n(25)", "6. 판매 전략이 있는가?", "양호(5)", "", "불량(1)"],
]
FISH_2 = [
    ["평가\n지표", "평가\n항목", "평가내용", "", "평가척도", ""],
    ["개인\n역량\n(20)", "교육\n(10)", "10. 이수 시간은?", "", "100시간 이상\n(10)", "70~99\n(8)"],
    ["", "자격증\n(10)", "", "11. 자격증이 있는가?", "상\n(5)", "중\n(3)"],
    ["", "", "", "12. 그 밖의 자격증이 있는가?", "상\n(5)", "중\n(3)"],
    ["가점", "◦ 수산계 학교(학과) (3)\n◦ 가족단위 창업자(1)", "", "", "", ""],
]


def test_split_two_level_table_merged_across_pages(tmp_path, monkeypatch):
    import notice_analyzer.tables as tb
    p = tmp_path / "a.pdf"
    p.write_bytes(b"x")
    monkeypatch.setattr(tb, "extract_tables", lambda path: [("21쪽", FISH_1), ("22쪽", FISH_2)])
    rs = tb.rule_rubrics(p)
    assert len(rs) == 1
    r = rs[0]
    assert [(i.대항목, i.배점) for i in r.항목] == [
        ("수산업 경영비전", 30), ("경영계획 구체성", 50), ("개인 역량", 20)]
    assert [(d.내용, d.배점) for d in r.항목[2].세부] == [("교육", 10), ("자격증", 10)]
    assert r.가점 and "수산계 학교" in r.가점[0]
    assert "21쪽~22쪽" in r.출처.근거


def test_each_half_alone_is_not_a_rubric():
    from notice_analyzer.tables import parse_rubric_table as p
    assert p(FISH_1, "a.pdf", "21쪽") is None  # 80점뿐


# 실측: 남구 면접 평가표(hwpx). 대항목 이름엔 배점이 없고 문항 끝 괄호에만 있다.
INTERVIEW = [
    ["평가지표", "평가항목", "평가문항"],
    ["1. 경영에 대한 자세", "1.1. 경영관", "1.1.1 자세는 적절한가?(15)"],
    ["", "1.2. 목표의식", "1.2.1. 목표의식이 있는가?(15)"],
    ["", "1.3. 의지 및 열정", "1.3.1. 의지와 열정은 어떠한가?(10)"],
    ["2. 정착 가능성", "2.1. 지역사회 참여", "2.1.1. 지역과 함께하는가?(40)"],
    ["3. 창업 역량\n(20)", "3.1. 역량 개발 계획", "3.1.1. 계획은 적절한가?(10)"],
    ["", "3.2. 인성", "3.2.1. 인성이 있는가?(10)"],
]


def test_item_points_summed_from_question_points():
    r = parse_rubric_table(INTERVIEW, "a.hwpx", "표8")
    assert [(i.대항목, i.배점) for i in r.항목] == [
        ("1. 경영에 대한 자세", 40), ("2. 정착 가능성", 40), ("3. 창업 역량", 20)]
    assert r.항목[0].세부[0].내용 == "1.1. 경영관"


def test_named_points_sum_mismatch_rejected():
    # 실측(축약): KIMES 제출 양식 - 정량 65점만 있는 표. 100점이 아니면 채점표로 확정하지 않는다.
    rows = [["항목 및 배점", "", "세부항목"],
            ["기업 성장성 (20)", "수출액 (10)", "ㅇ 수출액 500만불 이상(10점)"],
            ["", "매출액 (10)", "ㅇ 매출액 50억원 이상(10)"],
            ["제품 경쟁력 (20)", "(20)", "ㅇ 인허가 보유(20)"],
            ["해외 마케팅 (20)", "실적 (10)", "ㅇ 5회 이상(10)"],
            ["", "홍보 (10)", "ㅇ 모두 보유(10)"],
            ["지역 기여도 (5)", "", "ㅇ 본사 소재(5)"],
            ["합계", "", ""]]
    assert parse_rubric_table(rows, "a.hwpx", "표16") is None


# 실측(축약): 북구 쇼핑몰 공고. "소계 100" 이 평가지표 열에 있고 척도(우수/보통/미흡)가 세부 아래 줄로 펼쳐진다.
BUKGU_ROWS = [["평가기준", "세부기준", "", "", "평가지표", "배점"],
        ["기본요건", "· 사업장 운영 여부", "", "", "적합/부적합", "-"],
        ["선정심사", "· 60점 이상 선정", "", "", "소계", "100"],
        ["운영 역량\n(35점)", "· 신청서 충실도", "우수", "20", "신청서", "20"],
        ["", "", "보통", "15", "", ""],
        ["", "· 배송 수준", "우수", "15", "", "15"],
        ["상품 경쟁력\n(40점)", "· 품질", "우수", "20", "", "20"],
        ["", "· 가격 경쟁력", "우수", "20", "", ""],
        ["", "", "", "", "", "20"],
        ["온라인 역량\n(25점)", "· 쇼핑몰 운영", "있음", "10", "", "10"],
        ["", "· 상세페이지", "있음", "5", "", "5"],
        ["", "· 홍보채널", "있음", "10", "", "10"]]


def test_subtotal_word_in_any_column_skipped():
    rows = BUKGU_ROWS
    r = parse_rubric_table(rows, "a.hwp", "1쪽")
    assert [(i.대항목, i.배점) for i in r.항목] == [("운영 역량", 35), ("상품 경쟁력", 40), ("온라인 역량", 25)]
    assert r.항목[1].세부[1].내용 == "· 가격 경쟁력"  # 배점이 다음 줄에 있어도 앞 세부에 붙인다


def test_partly_spaced_name_joined():
    rows = [["평가항목", "배점"], ["기 업 건실도", "50"], ["사업계획 타당성", "50"]]
    r = parse_rubric_table(rows, "a.hwp", "1쪽")
    assert r.항목[0].대항목 == "기업 건실도"


def test_scale_from_named_points_table(tmp_path, monkeypatch):
    import notice_analyzer.tables as tb
    p = tmp_path / "a.pdf"
    p.write_bytes(b"x")
    monkeypatch.setattr(tb, "extract_tables", lambda path: [("21쪽", FISH_1), ("22쪽", FISH_2)])
    r = tb.rule_rubrics(p)[0]
    assert r.항목[0].세부[0].척도 == "10/8/6"
    assert r.항목[1].세부[1].척도 == "양호(5)/불량(1)"
    assert r.항목[2].세부[0].척도 == "100시간 이상 (10)/70~99 (8)"
    assert r.항목[2].세부[1].척도 == "상 (5)/중 (3)"  # 문항 칸("11. …")은 척도가 아니다


def test_scale_rows_below_detail_in_points_table():
    r = parse_rubric_table(BUKGU_ROWS, "a.hwp", "1쪽")
    assert r.항목[0].세부[0].척도 == "우수 20/보통 15"
    assert r.항목[0].세부[1].척도 == "우수 15"
    assert r.항목[1].세부[1].척도 == "우수 20"


def test_tables_without_scale_have_empty_scale():
    assert all(d.척도 == "" for it in parse_rubric_table(INCHEON, "m.pdf", "6쪽").항목 for d in it.세부)


def test_sentence_in_blank_header_column_is_not_scale():
    # 리뷰 재현: "평가내용" 머리가 지표·착안사항 두 칸을 덮는 표. 착안사항 문장은 척도가 아니다.
    rows = [["평가항목", "평가내용", "", "배점"],
            ["기술성 (50점)", "독창성", "기존 제품 대비 차별성과 독창성이 우수한가", "30"],
            ["", "완성도", "", "20"],
            ["사업성 (50점)", "시장성", "", "50"]]
    r = parse_rubric_table(rows, "a.hwp", "1쪽")
    assert r.항목[0].세부[0].척도 == ""


def test_scale_after_bonus_row_not_attached_to_previous_detail():
    # 리뷰 재현: 가점 줄 뒤의 칸이 앞 세부(시장성)의 척도로 붙으면 안 된다.
    rows = [["평가항목", "세부", "", "배점"],
            ["기술성 (50점)", "혁신성", "상 50", "50"],
            ["사업성 (50점)", "시장성", "상 50", "50"],
            ["가점", "", "", "5"],
            ["", "", "여성기업 2", ""]]
    r = parse_rubric_table(rows, "a.hwp", "1쪽")
    assert r.항목[1].세부[0].척도 == "상 50"


# 실측(축약): 전북 마을기업 사무장 평가기준.hwpx - 단계별 표(재무 30 + 대면 70), 합계 줄 "총 점(70)".
FACE = [
    ["평가항목", "평가지표", "배점", "", "평가점수"],
    ["매출액\n규모\n(20)", "◦ 5억원 이상", "S", "20", ""],
    ["", "◦ 3억원 이상 5억원 미만", "A", "18", ""],
    ["지역\n활성화\n기여도\n(30)", "◦ 지역 연계 활동 수", "5개", "30", ""],
    ["", "", "4개", "28", ""],
    ["지원사업\n적합성\n(20)", "◦ 사무장의 중요도", "항목당\nS (5)\nA (4)", "", ""],
    ["총    점(70)", "", "", "", ""],
]
FIN = [
    ["평가항목", "", "지표", "배점", "", "", "평가점수"],
    ["성장성", "10", "◦ 매출액 증가율(성장률)", "30%이상", "A", "10점", ""],
    ["", "", "", "10%이상 30%미만", "B", "8점", ""],
    ["수익성", "10", "◦ 영업이익률", "8%이상", "A", "10점", ""],
    ["안정성", "10", "◦ 부채비율", "100%이하", "A", "10점", ""],
    ["총 점(30)", "", "", "", "", "", ""],
]


def test_stage_table_total_in_parentheses_and_grade_points_column():
    r = parse_rubric_table(FACE, "a.hwpx", "표8")
    assert [(i.대항목, i.배점) for i in r.항목] == [("매출액 규모", 20), ("지역 활성화 기여도", 30), ("지원사업 적합성", 20)]
    assert r.총점 == 70


def test_item_points_in_blank_header_column_next_to_name():
    r = parse_rubric_table(FIN, "a.hwpx", "표5")
    assert [(i.대항목, i.배점) for i in r.항목] == [("성장성", 10), ("수익성", 10), ("안정성", 10)]
    assert r.총점 == 30


def test_stage_overview_table_not_a_rubric():
    rows = [["연번", "구분", "세부내용"], ["1", "현장실사\n(배점없음)", "◦ 실사일"], ["2", "재무평가\n(30)", "◦ 평가일"],
            ["3", "대면평가\n(70)", "◦ 평가일시"], ["4", "가점사항\n(7)", "◦ 평가방법"], ["총점", "", "최대(107)"]]
    assert parse_rubric_table(rows, "a.hwpx", "표3") is None
