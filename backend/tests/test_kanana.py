import httpx

from notice_analyzer.kanana import THRESHOLD, check_rubric, item_questions
from notice_analyzer.rubric import Item, Rubric, Source

RUB = Rubric(유형="A", 총점=100, 항목=[Item(대항목="기술성", 배점=60), Item(대항목="사업성", 배점=40)],
             출처=Source(파일="a.pdf", 근거="표 인식(규칙) · 2쪽"))


class Fake:
    def __init__(self, probs=None, error=None):
        self.probs, self.error, self.calls = probs, error, []

    def decide(self, state, questions):
        self.calls.append((state, questions))
        if self.error:
            raise self.error
        return {k: {"type": "noul", "noul": p} for k, p in zip(questions, self.probs)}


def test_one_yes_no_question_per_item_with_name_and_points():
    qs = item_questions(RUB)
    assert list(qs) == ["i0", "i1"]
    assert qs["i0"]["type"] == "noul" and "'기술성'" in qs["i0"]["instructions"] and "60점" in qs["i0"]["instructions"]


def test_low_probability_item_is_flagged():
    c = Fake([0.93, THRESHOLD - 0.01])
    ck = check_rubric(c, RUB, "원문 표")
    assert ck.판정 == "의심"
    assert [x.의심 for x in ck.항목] == [False, True] and ck.항목[1].대항목 == "사업성"
    assert len(c.calls) == 1 and c.calls[0][0] == "원문 표"  # 질문을 한 요청에 묶는다


def test_all_high_is_ok():
    assert check_rubric(Fake([0.9, 0.9]), RUB, "x").판정 == "확인"


def test_no_source_or_server_error_is_failure_not_crash():
    c = Fake([0.9, 0.9])
    assert check_rubric(c, RUB, "").판정 == "판정실패" and c.calls == []
    assert check_rubric(Fake(error=httpx.ConnectError("x")), RUB, "x").판정 == "판정실패"
    assert check_rubric(Fake(error=KeyError("answers")), RUB, "x").판정 == "판정실패"
