import json

import httpx
import pytest

from notice_analyzer.writing.ledger import extract_current, extract_plan
from notice_analyzer.writing.local_model import LocalModel, NotLocal


class FakeModel:
    def __init__(self, replies):
        self.replies = list(replies)

    def ask_json(self, system, user):
        return self.replies.pop(0)


def test_public_address_is_refused():
    with pytest.raises(NotLocal):
        LocalModel("https://api.example.com/v1", "m")


def test_local_model_calls_ollama_chat():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"a": 1}'}})

    model = LocalModel("http://192.168.0.9:11434/v1", "m", transport=httpx.MockTransport(handler))
    assert model.ask_json("s", "u") == {"a": 1}
    assert seen["url"] == "http://192.168.0.9:11434/api/chat"
    assert seen["body"]["options"]["num_ctx"] == 32768 and seen["body"]["think"] is False


def test_two_bad_replies_raise():
    replies = iter(["말로 된 답", ""])
    model = LocalModel("http://localhost:11434/v1", "m", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"message": {"content": next(replies)}})))
    with pytest.raises(RuntimeError):
        model.ask_json("s", "u")


def test_extract_current_and_plan_rows():
    current = extract_current(FakeModel([{
        "values": [{"name": "충진 라인 불량률", "value": "3.2", "unit": "%", "meaning": "기준값", "quote": "불량률 3.2%"}],
        "problems": [{"text": "배치 간 수율 편차", "quote": "수율 편차가 크다"}, {"text": ""}],
    }]), "고객.pdf", "고객.pdf")
    assert [(r.종류, r.구분, r.이름, r.값, r.출처) for r in current] == [
        ("현황", "값", "충진 라인 불량률", "3.2", "고객.pdf"), ("현황", "문제", "배치 간 수율 편차", "", "고객.pdf")]
    assert all(r.상태 == "AI 추출 · 미확인" for r in current)
    plan = extract_plan(FakeModel([{"items": [
        {"type": "실행", "text": "수집 서버 구축", "org": "가나테크", "year": "1년차", "quote": "q"},
        {"type": "제외", "text": "MES 교체", "org": "", "year": "전체", "quote": "q"},
    ]}]), "구상.docx", "구상.docx")
    assert [(r.구분, r.이름, r.수행기관, r.연차) for r in plan] == [("실행", "수집 서버 구축", "가나테크", "1년차"),
                                                                ("제외", "MES 교체", "", "전체")]
