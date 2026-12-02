import json
import zipfile

import pymupdf

from notice_analyzer.review import Review, review_rubric, rubric_lines, source_text, reasoning_for
from notice_analyzer.rubric import Detail, Item, Rubric, Source

RUB = Rubric(유형="A", 총점=100, 항목=[
    Item(대항목="기술성", 배점=60, 세부=[Detail(내용="혁신성", 배점=30), Detail(내용="완성도", 배점=30)]),
    Item(대항목="사업성", 배점=40)], 가점=["가점: 최대 5점"],
    출처=Source(파일="a.pdf", 근거="표 인식(규칙) · 2쪽"))


class Fake:
    def __init__(self, reply):
        self.reply, self.user = reply, ""

    def complete(self, system, user):
        self.user = user
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def test_rubric_lines_lists_items_details_and_bonus():
    s = rubric_lines(RUB)
    assert "기술성 (60점)" in s and "  - 혁신성 (30점)" in s and "사업성 (40점)" in s
    assert "총점 100" in s and "가점: 최대 5점" in s


def test_review_ok_and_problems():
    c = Fake(json.dumps({"판정": "불일치", "문제": ["사업성 배점 원문 30, 결과 40"]}, ensure_ascii=False))
    r = review_rubric(c, RUB, "원문 표 글자")
    assert r == Review(판정="불일치", 문제=["사업성 배점 원문 30, 결과 40"])
    assert "원문 표 글자" in c.user and "기술성 (60점)" in c.user


def test_review_bad_reply_is_failure_not_crash():
    assert review_rubric(Fake("모르겠다"), RUB, "x").판정 == "판정실패"
    assert review_rubric(Fake(TimeoutError("t")), RUB, "x").판정 == "판정실패"
    assert review_rubric(Fake('{"판정":"애매"}'), RUB, "x").판정 == "판정실패"  # 정해진 값만 인정


def test_review_without_source_is_failure_without_llm_call():
    c = Fake('{"판정":"일치","문제":[]}')
    assert review_rubric(c, RUB, "").판정 == "판정실패" and c.user == ""


def test_source_text_pdf_pages(tmp_path):
    p = tmp_path / "a.pdf"
    doc = pymupdf.open()
    for t in ("첫쪽", "평가표 기술성 60", "셋째쪽"):
        doc.new_page().insert_text((72, 72), t, fontname="korea")
    doc.save(p)
    assert "평가표" in source_text(p, "표 인식(규칙) · 2쪽") and "첫쪽" not in source_text(p, "표 인식(규칙) · 2쪽")
    assert "셋째쪽" in source_text(p, "표 인식(규칙) · 2쪽~3쪽")


def test_source_text_hwpx_table(tmp_path):
    from test_tables import _hwpx_with_table
    p = tmp_path / "a.hwpx"
    _hwpx_with_table(p, [(0, 0, "평가항목", 1), (0, 1, "배점", 1), (1, 0, "기술성", 1), (1, 1, "60", 1)])
    assert source_text(p, "표 인식(규칙) · 표1") == "평가항목 | 배점\n기술성 | 60"


def test_source_text_unknown_location_empty(tmp_path):
    assert source_text(tmp_path / "none.pdf", "LLM 판정") == ""


def test_reasoning_for_gpt_oss():
    assert reasoning_for("gpt-oss:120b", "none") == "low"  # gpt-oss 는 none 을 받지 않는다
    assert reasoning_for("qwen3.8:27b", "none") == "none"
