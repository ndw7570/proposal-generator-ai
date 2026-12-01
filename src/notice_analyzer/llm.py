"""로컬 LLM(OpenAI 호환)으로 후보 구간을 판정하고 채점표 JSON 으로 구조화한다."""

import json
import re
from typing import Protocol

import httpx
from pydantic import ValidationError

from .detect import Candidate
from .rubric import Rubric, Source

SYSTEM_PROMPT = """너는 한국 정부지원사업 공고문에서 채점 기준을 뽑는 도우미다.
주어진 글은 공고문 일부를 기계적으로 뽑은 것이라 표가 한 줄로 이어져 있을 수 있다.

먼저 이 글의 유형을 하나 고른다.
- A: 사업계획서 평가표 (서면·발표 심사에서 평가위원이 점수를 매기는 항목과 배점)
- B: 서류 기반 정량 배점표 (매출·수출실적·소재지 등 조건별로 점수가 정해진 표)
- C: 융자용 신용평가표 (은행·기관의 신용평가 항목과 배점)
- D: 평가·선정 기준을 언급만 하고 항목·배점 표는 없음
- E: 채점 기준과 무관

A·B 이면 항목 구조를 채운다. C·D·E 이면 항목은 빈 목록으로 둔다.
원문에 없는 배점을 지어내지 마라. 모르면 null.
근거에는 판단의 바탕이 된 원문을 300자 이내로 그대로 옮긴다.

JSON 한 개만 출력한다. 설명 문장, 마크다운 금지. 형식:
{"유형":"A","평가단계":"서면","총점":100,
 "항목":[{"대항목":"스마트공장 구축 필요성","배점":30,"방식":"정성",
          "세부":[{"내용":"제조공정 보유 또는 운영 계획","배점":15}]}],
 "척도":"매우우수10/우수8/보통6/미흡4/매우미흡2",
 "정량기준":[],"가점":[],"감점":[],
 "출처":{"근거":"원문 일부"}}"""

_FAILED_EXCERPT = 200


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class OpenAICompatClient:
    def __init__(self, base_url: str, model: str, api_key: str | None = None,
                 timeout: float = 120, transport: httpx.BaseTransport | None = None,
                 reasoning_effort: str | None = None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.reasoning_effort = reasoning_effort
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = httpx.Client(timeout=timeout, headers=headers, transport=transport)

    def complete(self, system: str, user: str) -> str:
        # response_format 은 보내지 않는다: 로컬 서버마다 지원 여부가 달라 요청 자체가 거부될 수 있다.
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if self.reasoning_effort:
            # 사고형 모델(qwen3, gpt-oss 등)은 생각 토큰 때문에 수 분씩 걸린다. "none" 이면 바로 답한다(실측).
            body["reasoning_effort"] = self.reasoning_effort
        r = self._http.post(self.url, json=body)
        r.raise_for_status()
        # 사고형 모델은 생각만 하다 끊기면 content 를 null 로 준다(관측). 빈 답으로 바꿔 판정실패로 흘려보낸다.
        return r.json()["choices"][0]["message"]["content"] or ""


def parse_json_reply(reply: str) -> dict:
    """LLM 답에서 첫 JSON 객체를 꺼낸다. 펜스·앞뒤 설명은 무시하고, 문자열 안의 중괄호는 세지 않는다."""
    start = reply.find("{")
    if start < 0:
        raise ValueError("JSON 객체가 없음")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(reply)):
        ch = reply[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(reply[start:i + 1])
    raise ValueError("JSON 이 닫히지 않음(잘린 답)")


def analyze_candidate(client: LLMClient, cand: Candidate) -> Rubric:
    try:
        reply = client.complete(SYSTEM_PROMPT, f"파일: {cand.file}\n\n{cand.text}")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
        # 시간 초과·서버 오류도 이 구간만 실패로 남기고 다른 파일 분석은 계속한다.
        return Rubric(유형="판정실패", 출처=Source(파일=cand.file, 근거=f"LLM 호출 실패: {type(e).__name__}"))
    try:
        data = parse_json_reply(reply)
        source = data.get("출처") if isinstance(data.get("출처"), dict) else {}
        data["출처"] = {"파일": cand.file, "근거": str(source.get("근거", ""))}
        return Rubric.model_validate(data)
    except (ValueError, ValidationError, json.JSONDecodeError, AttributeError):
        # 한 구간의 판정 실패가 전체 분석을 멈추지 않게, 원 답 일부를 남겨 둔다.
        return Rubric(유형="판정실패", 출처=Source(파일=cand.file, 근거=reply[:_FAILED_EXCERPT]))
