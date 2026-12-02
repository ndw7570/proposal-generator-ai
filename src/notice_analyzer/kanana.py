"""[검토] 버튼: 결정모델(카나나 kanana-2-v-decide)에 "원문에서 이 항목 배점이 N점인가?"를 항목마다 묻는다.

판단 모델은 글을 만들지 않고 예/아니오 확률만 돌려줘 1초 안팎이다(qwen 검토는 약 2분).
그래서 무엇이 틀렸는지 설명은 못 하고 의심 항목에 표시만 한다. 설명이 필요하면 [LLM 검토].
서버 규격: POST {base}/v1/systemone {"state": 원문, "questions": {키: {type, instructions, criteria}}}.
"""

import httpx
from pydantic import BaseModel
from typing import Literal

from .rubric import Rubric

# 2026-12-02 측정(규칙 채점표 12건, 배점 맞바꾼 오답 포함): 0.6 에서 정답 항목 37/41 통과, 오답 항목 18/24 잡음.
# 질문 문구를 바꾸면 확률 분포가 달라지므로 다시 재야 한다.
THRESHOLD = 0.6


class ItemCheck(BaseModel):
    대항목: str
    배점: float | None
    확률: float
    의심: bool


class Check(BaseModel):
    판정: Literal["확인", "의심", "판정실패"]
    항목: list[ItemCheck] = []
    문제: list[str] = []


class KananaClient:
    def __init__(self, base_url: str, timeout: float = 120):
        # 엔진이 꺼져 있으면 첫 요청이 40~55초 걸려 넉넉히 둔다.
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    def decide(self, state: str, questions: dict) -> dict:
        r = httpx.post(f"{self.base_url}/v1/systemone", json={"state": state, "questions": questions},
                       timeout=self.timeout)
        r.raise_for_status()
        return r.json()["answers"]


def _n(x: float | None) -> str:
    return "?" if x is None else f"{x:g}"


def item_questions(r: Rubric) -> dict:
    return {f"i{k}": {"type": "noul",
                      "instructions": f"원문 채점표에서 '{it.대항목}' 항목의 배점은 {_n(it.배점)}점인가?",
                      "criteria": {"true": f"원문에 '{it.대항목}' 배점이 {_n(it.배점)}점으로 적혀 있다",
                                   "false": "원문의 배점은 다른 숫자이다"}}
            for k, it in enumerate(r.항목)}


def check_rubric(client, rubric: Rubric, source: str) -> Check:
    if not source:
        return Check(판정="판정실패", 문제=["원문 위치를 찾지 못해 점검할 수 없음"])
    if not rubric.항목:
        return Check(판정="판정실패", 문제=["점검할 평가항목이 없음"])
    qs = item_questions(rubric)
    try:
        answers = client.decide(source, qs)
        probs = [float(answers[k]["noul"]) for k in qs]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        return Check(판정="판정실패", 문제=[f"카나나 응답 오류: {type(e).__name__}"])
    items = [ItemCheck(대항목=it.대항목, 배점=it.배점, 확률=round(p, 3), 의심=p < THRESHOLD)
             for it, p in zip(rubric.항목, probs)]
    return Check(판정="의심" if any(x.의심 for x in items) else "확인", 항목=items)
