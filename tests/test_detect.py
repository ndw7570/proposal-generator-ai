from pathlib import Path

from notice_analyzer.detect import MAX_CANDIDATES, WINDOW_CHARS, find_candidates

TEXT = Path(__file__).parent / "fixtures" / "text"


def load(name: str) -> str:
    return (TEXT / name).read_text(encoding="utf-8")


def test_spaced_keyword_found():
    text = "가" * 1000 + " 평 가 항 목   배 점 \n 기술성 30 사업성 40 " + "나" * 1000
    assert len(find_candidates("a.hwp", text)) >= 1


def test_smartfactory_window_has_table():
    c = find_candidates("a.hwp", load("smartfactory_127380.txt"))[0]
    assert c.file == "a.hwp"
    assert "스마트공장 구축 필요성" in c.text
    assert "총 점" in c.text


def test_techup_window():
    c = find_candidates("b.hwp", load("techup_126831.txt"))[0]
    assert "과제 수행" in c.text
    assert "파급효과" in c.text


def test_no_keyword_returns_empty():
    assert find_candidates("c.hwpx", load("overseas_125582.txt")) == []


def test_many_hits_capped():
    chunk = "본문 " * 300 + "배점 10 "
    text = chunk * 50  # 키워드 50번, 약 6만 자
    cands = find_candidates("d.pdf", text)
    assert 1 <= len(cands) <= MAX_CANDIDATES == 4
    assert all(len(c.text) <= WINDOW_CHARS == 3500 for c in cands)


def test_overlapping_windows_merged():
    text = "가" * 2000 + "평가항목" + "나" * 200 + "배점" + "다" * 200 + "평가지표" + "라" * 2000
    assert len(find_candidates("e.pdf", text)) == 1


def test_sorted_by_score_desc():
    weak = "배점" + "가" * 5000
    strong = "평가항목 배점 평가지표 10 20 30 40 50 15 25 35 45 5"
    cands = find_candidates("f.pdf", weak + strong + "나" * 3000)
    assert [c.score for c in cands] == sorted((c.score for c in cands), reverse=True)
    assert "평가지표" in cands[0].text
