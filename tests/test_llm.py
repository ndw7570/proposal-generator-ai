import json

import httpx
import pytest

from notice_analyzer.config import Settings
from notice_analyzer.detect import Candidate
from notice_analyzer.llm import OpenAICompatClient, analyze_candidate, parse_json_reply

GOOD = {
    "유형": "A", "평가단계": "서면", "총점": 100,
    "항목": [
        {"대항목": "스마트공장 구축 필요성", "배점": 30, "세부": []},
        {"대항목": "지원 적정성", "배점": 35, "세부": []},
        {"대항목": "공급기업 역량", "배점": 15, "세부": []},
        {"대항목": "도입기업 역량", "배점": 20, "세부": []},
    ],
    "출처": {"파일": "LLM이 지어낸 이름", "근거": "붙임 2 평가지표"},
}


class FakeClient:
    def __init__(self, reply: str):
        self.reply = reply
        self.calls = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.reply


CAND = Candidate(file="공고문.hwp", start=0, text="평가항목 배점 ...", score=3)


def test_parse_plain_json():
    assert parse_json_reply('{"유형": "E"}') == {"유형": "E"}


def test_parse_fenced_json():
    reply = '설명입니다.\n```json\n{"유형": "B", "항목": [{"대항목": "x}", "배점": 1}]}\n```\n끝'
    assert parse_json_reply(reply)["유형"] == "B"


def test_parse_garbage_raises():
    with pytest.raises(ValueError):
        parse_json_reply("모르겠습니다")


def test_parse_truncated_raises():
    with pytest.raises(ValueError):
        parse_json_reply('{"유형": "A", "항목": [')


def test_analyze_with_fake_client():
    client = FakeClient(json.dumps(GOOD, ensure_ascii=False))
    r = analyze_candidate(client, CAND)
    assert r.유형 == "A"
    assert [i.대항목 for i in r.항목][0] == "스마트공장 구축 필요성"
    assert len(r.항목) == 4
    assert r.출처.파일 == "공고문.hwp"  # 파일명은 LLM 답이 아니라 우리가 안다
    assert CAND.text in client.calls[0][1]


def test_analyze_bad_reply_marks_failed():
    r = analyze_candidate(FakeClient("죄송하지만 " * 100), CAND)
    assert r.유형 == "판정실패"
    assert r.출처.파일 == "공고문.hwp"
    assert r.출처.근거.startswith("죄송하지만")
    assert len(r.출처.근거) <= 200


def test_analyze_schema_violation_marks_failed():
    r = analyze_candidate(FakeClient('{"유형": "Z"}'), CAND)
    assert r.유형 == "판정실패"


def test_openai_compat_request_shape():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": "응답"}}]})

    c = OpenAICompatClient("http://llm.local/v1/", "m1", api_key="k", transport=httpx.MockTransport(handler))
    assert c.complete("시스템", "사용자") == "응답"
    assert seen["url"] == "http://llm.local/v1/chat/completions"
    assert seen["body"]["model"] == "m1"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "시스템"}
    assert seen["body"]["temperature"] == 0
    assert seen["auth"] == "Bearer k"


def test_settings_env_overrides_dotenv(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("LLM_BASE_URL=http://a/v1\nLLM_MODEL=from-file\nLLM_TIMEOUT=30\n", encoding="utf-8")
    monkeypatch.setenv("LLM_MODEL", "from-env")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    s = Settings.load(env)
    assert s.llm_base_url == "http://a/v1"
    assert s.llm_model == "from-env"
    assert s.llm_timeout == 30.0
    assert s.llm_api_key is None


class RaisingClient:
    def complete(self, system, user):
        raise httpx.ReadTimeout("timed out")


def test_llm_call_error_marks_failed_not_raise():
    r = analyze_candidate(RaisingClient(), CAND)
    assert r.유형 == "판정실패"
    assert r.출처.근거 == "LLM 호출 실패: ReadTimeout"


def _capture_body(**kw):
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})

    OpenAICompatClient("http://l/v1", "m", transport=httpx.MockTransport(handler), **kw).complete("s", "u")
    return seen["body"]


def test_reasoning_effort_sent_when_set():
    assert _capture_body(reasoning_effort="none")["reasoning_effort"] == "none"


def test_reasoning_effort_omitted_by_default():
    assert "reasoning_effort" not in _capture_body()


def test_settings_reasoning_effort(tmp_path, monkeypatch):
    for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_REASONING_EFFORT"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text("LLM_REASONING_EFFORT=none\n", encoding="utf-8")
    assert Settings.load(env).llm_reasoning_effort == "none"
    assert Settings.load(tmp_path / "없음.env").llm_reasoning_effort is None


def test_null_content_marks_failed():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": None}}]})

    c = OpenAICompatClient("http://l/v1", "m", transport=httpx.MockTransport(handler))
    r = analyze_candidate(c, CAND)
    assert r.유형 == "판정실패"


def test_evidence_is_candidate_text_not_llm_copy():
    # LLM 에게 원문 300자를 다시 쓰게 하면 답이 길어져 느리다. 근거는 우리가 가진 후보 원문으로 채운다.
    from notice_analyzer.llm import SYSTEM_PROMPT
    long = Candidate(file="a.hwp", start=0, text="평가항목 " + "가" * 500, score=3)
    r = analyze_candidate(FakeClient('{"유형":"D"}'), long)
    assert r.출처.근거 == long.text[:300]
    assert "근거" not in SYSTEM_PROMPT
