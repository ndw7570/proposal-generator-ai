"""[LLM 검토]: 규칙(또는 LLM)으로 뽑은 채점표를 원문과 대조해 "일치/불일치 + 문제 목록"만 짧게 받는다.

구조화를 다시 시키지 않고 대조만 시키므로 답이 짧다(전체 구조화보다 빠름). 로컬 LLM 만 쓴다.
원문은 채점표 출처의 쪽(pdf) 또는 표(hwpx·hwp)를 다시 읽어 붙인다.
"""

import json
import re
from pathlib import Path
from typing import Literal

import httpx
import pymupdf
from pydantic import BaseModel, ValidationError

from .llm import LLMClient, parse_json_reply
from .rubric import Rubric
from .tables import extract_tables

MAX_SOURCE_CHARS = 6000  # 한 쪽~두 쪽 분량. 작은 로컬 모델 컨텍스트에도 들어간다

SYSTEM_PROMPT = """너는 정부지원사업 공고문의 채점표 추출 결과를 원문과 대조하는 검토자다.
원문(공고문 일부)과 추출 결과를 받는다. 추출 결과의 평가항목 이름·배점·세부 배점·총점·가점이
원문과 같은지 확인한다. 원문 표가 한 줄로 이어져 있을 수 있다.

JSON 한 개만 출력한다. 설명 문장, 마크다운 금지.
{"판정":"일치","문제":[]}  또는  {"판정":"불일치","문제":["사업성 배점: 원문 30, 결과 40"]}
문제는 최대 5개, 각 60자 이내. 원문에서 확인할 수 없는 것은 문제로 적지 않는다."""


class Review(BaseModel):
    판정: Literal["일치", "불일치", "판정실패"]
    문제: list[str] = []


def reasoning_for(model: str, default: str | None) -> str | None:
    # gpt-oss 는 생각 깊이로 low/medium/high 만 받는다(none 을 주면 무시되거나 거부될 수 있어 low 로 고정).
    return "low" if "gpt-oss" in model else default


def rubric_lines(r: Rubric) -> str:
    def n(x):
        return "?" if x is None else f"{x:g}"
    lines = [f"총점 {n(r.총점)}"]
    for it in r.항목:
        lines.append(f"{it.대항목} ({n(it.배점)}점)")
        lines += [f"  - {d.내용} ({n(d.배점)}점)" for d in it.세부]
    lines += r.가점 + r.감점
    return "\n".join(lines)


def _where(evidence: str) -> str:
    # 규칙 결과 근거: "표 인식(규칙) · 5쪽" / "· 21쪽~22쪽" / "· 표8" / "· 표5~표6"
    return evidence.rsplit("·", 1)[-1].strip() if "·" in evidence else ""


def source_text(path: Path, evidence: str) -> str:
    """채점표 출처 위치의 원문. 위치를 모르거나 읽지 못하면 "" (검토 불가)."""
    where = _where(evidence)
    if not where or not path.is_file():
        return ""
    ends = where.split("~")
    try:
        if path.suffix.lower() == ".pdf" and all(re.fullmatch(r"\d+쪽", e) for e in ends):
            a, b = (int(e[:-1]) for e in (ends[0], ends[-1]))
            with pymupdf.open(path) as doc:
                text = "\n".join(doc[i].get_text() for i in range(a - 1, min(b, len(doc))))
        else:
            tables = extract_tables(path)
            names = [w for w, _ in tables]
            if ends[0] not in names or ends[-1] not in names:
                return ""
            picked = tables[names.index(ends[0]):names.index(ends[-1]) + 1]
            text = "\n\n".join("\n".join(" | ".join(c.replace("\n", " ") for c in row) for row in rows)
                               for _, rows in picked)
    except Exception:  # 원문을 못 읽으면 검토만 못 할 뿐 분석 결과는 그대로다
        return ""
    return text.strip()[:MAX_SOURCE_CHARS]


def review_rubric(client: LLMClient, rubric: Rubric, source: str) -> Review:
    if not source:
        return Review(판정="판정실패", 문제=["원문 위치를 찾지 못해 검토할 수 없음"])
    user = f"[원문]\n{source}\n\n[추출 결과]\n{rubric_lines(rubric)}"
    try:
        return Review.model_validate(parse_json_reply(client.complete(SYSTEM_PROMPT, user)))
    except (httpx.HTTPError, TimeoutError, KeyError, IndexError, TypeError, ValueError,
            ValidationError, json.JSONDecodeError) as e:
        return Review(판정="판정실패", 문제=[f"AI 응답 오류: {type(e).__name__}"])
