from notice_analyzer.evidence.model import CaseCard
from notice_analyzer.writing.draft import card_sources
from notice_analyzer.writing.model import LedgerRow, Section, SectionDraft, Toc
from notice_analyzer.writing.review import export_markdown, review

TOC = Toc(공고ID="P", 범위="테마", 기준표판=1, 섹션=[
    Section(번호="1", 제목="문제 · 필요성", 주S="S1", 필수요소=["e"]),
    Section(번호="2", 제목="해결 · 실행", 주S="S2", 필수요소=["e"]),
    Section(번호="3", 제목="역량", 주S="S5", 필수요소=["e"]),
])
LEDGER = [
    LedgerRow(id="B-01", 종류="현황", 구분="값", 이름="불량률", 값="3.2", 단위="%", 출처="고객.pdf", 상태="확인됨"),
    LedgerRow(id="C-01", 종류="계획", 구분="실행", 이름="수집 서버 구축", 수행기관="가나테크", 출처="구상", 상태="확인됨"),
    LedgerRow(id="B-02", 종류="현황", 구분="값", 이름="처리 시간", 출처="", 상태="NEEDS DATA"),
]
CASE = CaseCard(id="AA-01", 종류="사례", 주장="가나공업 불량 감소", 출처="L1", 고객="가나공업", 산업="사출")
DRAFTS = [
    SectionDraft(섹션="2", 본문="- 수집 서버 구축 (가나테크) [근거 C-01] (R01)\n- 검사 장비 구축 (가나테크) (R02)\n- 처리 시간 NEEDS DATA"),
    SectionDraft(섹션="1", 본문="- 불량률 3.2% [근거 B-01]\n- 불량률 9% [근거 B-01]\n- 사례 [근거 AA-01]"),
]


def codes(items, section):
    return sorted(i.code for i in items if i.섹션 == section)


def test_review_runs_the_five_checks():
    items = review(DRAFTS, TOC, LEDGER, card_sources([CASE], []), ["AA-01"])
    assert codes(items, "1") == ["7-12"]
    assert "7-19" in codes(items, "2") and "7-11" in codes(items, "2")
    assert codes(items, "3") == ["7-11"]
    assert any(i.code == "7-12" and "AA-01" in i.message for i in items if i.섹션 == "")
    assert any(i.code == "7-11" and "B-02" in i.message for i in items if i.섹션 == "")
    assert {i.code for i in items} <= {"7-11", "7-12", "7-19", "7-20", "7-23"}


def test_export_strips_marks_masks_and_keeps_toc_order():
    text = export_markdown(DRAFTS, TOC, LEDGER, [CASE], "대상 테마", "2026-12-24 10:00")
    assert text.index("## 1. 문제 · 필요성") < text.index("## 2. 해결 · 실행") < text.index("## 3. 역량")
    body = text.split("## 근거 목록")[0]
    assert "[근거" not in body and "(R0" not in body
    assert "NEEDS DATA(초안 없음)" in body
    assert "가나공업" not in text and "사출 A사" in text
    assert "| C-01 |" in text and "2026-12-24 10:00" in text
