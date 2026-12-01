"""채점표가 있을 법한 구간을 키워드로 찾아 잘라낸다. LLM 에 문서 전체 대신 이 구간만 보낸다."""

import re
from dataclasses import dataclass

KEYWORDS = ["평가항목", "평가지표", "평가기준", "심사항목", "심사기준", "선정기준", "배점", "평가표"]
MAX_CANDIDATES = 4
WINDOW_CHARS = 3500  # 작은 로컬 모델 컨텍스트에도 들어가는 크기
_BEFORE = 500
_AFTER = 3000

# 공문서는 "평 가 항 목" 처럼 글자 사이를 띄우는 경우가 많다.
_PATTERN = re.compile("|".join(r"\s*".join(map(re.escape, k)) for k in KEYWORDS))
_SMALL_NUMBER = re.compile(r"(?<!\d)\d{1,2}(?!\d)")


@dataclass
class Candidate:
    file: str
    start: int
    text: str
    score: int


def _score(text: str) -> int:
    return len(_PATTERN.findall(text)) + len(_SMALL_NUMBER.findall(text)) // 5


def find_candidates(file: str, text: str) -> list[Candidate]:
    spans: list[list[int]] = []
    for m in _PATTERN.finditer(text):
        a, b = max(0, m.start() - _BEFORE), min(len(text), m.start() + _AFTER)
        # 합쳐도 창 크기를 넘지 않을 때만 합친다. 넘으면 이 키워드에서 새 구간을 연다.
        # (예전엔 합친 뒤 고정 크기로 나눠, 표 머리 뒤 키워드 없는 표 본문 조각이 버려졌다 - 인천 MWC 공고 실측)
        if spans and a <= spans[-1][1] and b - spans[-1][0] <= WINDOW_CHARS:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])

    cands = [Candidate(file, a, text[a:b], _score(text[a:b])) for a, b in spans]

    # 동점이면 뒤쪽 우선: 평가표는 대개 문서 끝 "붙임" 에 있다.
    cands.sort(key=lambda c: (c.score, c.start), reverse=True)
    return cands[:MAX_CANDIDATES]
