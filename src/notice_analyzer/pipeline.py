"""업로드 파일 묶음 → 파일별 상태 + 채점표 목록."""

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .detect import find_candidates
from .extract import extract_text
from .llm import LLMClient, analyze_candidate
from .rubric import Rubric, validate_rubric
from .structure import annotate
from .tables import rule_rubrics
from .unpack import unpack_uploads

_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
# 표 모양만으로는 사업계획서 평가표와 융자 신용평가표를 가를 수 없어 공고 전체 내용으로 C 를 붙인다.
# 파일 이름(예: "이자보전 지원(융자추천) 심사기준표.hwp")은 강한 신호라 "융자"까지 본다.
_LOAN = re.compile(r"융자|이차보전|이자보전|신용평가")
# 본문의 "융자"는 사업비 표("국고 지방비 융자 자부담")·평가방법에도 흔해 세지 않는다(실측: 청년어촌정착 7번).
# 융자 공고 본문엔 이차보전·신용평가가 수십 번 나온다(실측: 쇄빙선 30번+).
_LOAN_STRONG = re.compile(r"이차보전|이자보전|신용평가")
_LOAN_MIN_HITS = 3


class FileStatus(BaseModel):
    파일: str
    상태: str
    후보수: int = 0


class RubricResult(BaseModel):
    채점표: Rubric
    경고: list[str] = []


class AnalysisReport(BaseModel):
    파일들: list[FileStatus]
    결과: list[RubricResult]


def _dedupe_key(r: Rubric) -> tuple:
    # 같은 평가표가 hwp·pdf 로 함께 첨부되는 일이 흔하다. 항목 이름과 배점이 같으면 같은 표로 본다.
    # 항목이 빈 결과(C·D 등)는 비교할 내용이 없으므로 파일별로 따로 둔다.
    if not r.항목:
        return r.유형, r.출처.파일
    return r.유형, tuple((it.대항목.replace(" ", ""), it.배점) for it in r.항목)


def analyze_files(paths: list[Path], client: LLMClient | None, workdir: Path,
                  mode: Literal["rule", "llm"] = "rule") -> AnalysisReport:
    """mode="rule": 표 인식 규칙만(LLM 안 부름, 수 초). mode="llm": 규칙 없이 LLM 만(수 분).

    화면에서 버튼을 나눠 사람이 고른다([채점표 분석하기] / [LLM 분석]). 규칙이 놓친 공고마다
    자동으로 LLM 에 넘기면 수 분씩 기다리게 되어서다.
    """
    statuses: list[FileStatus] = []
    results: list[RubricResult] = []
    seen: set[tuple] = set()

    unpack_errors: list[tuple[str, str]] = []
    unpacked = unpack_uploads(paths, workdir, unpack_errors)
    statuses.extend(FileStatus(파일=name, 상태=reason) for name, reason in unpack_errors)

    def add(rubric: Rubric) -> None:
        key = _dedupe_key(rubric)
        if key not in seen:
            seen.add(key)
            rubric = annotate(rubric)
            results.append(RubricResult(채점표=rubric, 경고=validate_rubric(rubric)))

    # 1단계: 글자 추출 + 규칙(표 인식). 몇 초면 끝난다.
    texts: list[tuple[Path, str]] = []
    rule_hits: dict[Path, list[Rubric]] = {}
    for path in unpacked:
        ext = extract_text(path)
        if ext.status != "ok":
            statuses.append(FileStatus(파일=path.name, 상태=ext.status))
            continue
        texts.append((path, ext.text))
        rule_hits[path] = rule_rubrics(path) if mode == "rule" else []

    loan = (sum(len(_LOAN_STRONG.findall(text)) for _, text in texts) >= _LOAN_MIN_HITS
            or any(_LOAN.search(p.name) for p in unpacked))
    if loan:
        rule_hits = {p: [r.model_copy(update={"유형": "C"}) for r in rs] for p, rs in rule_hits.items()}

    if mode == "rule":
        for path, _ in texts:
            found = rule_hits[path]
            for r in found:
                add(r)
            state = "ok · 표 인식 " + ",".join(dict.fromkeys(r.유형 for r in found)) if found else "ok · 표 인식 없음"
            statuses.append(FileStatus(파일=path.name, 상태=state))
        results.sort(key=lambda r: _ORDER[r.채점표.유형])
        return AnalysisReport(파일들=statuses, 결과=results)

    # LLM 모드: 키워드 후보 구간마다 LLM 판정·구조화.
    for path, text in texts:
        cands = find_candidates(path.name, text)
        if not cands:
            statuses.append(FileStatus(파일=path.name, 상태="ok · 후보 없음"))
            continue

        kinds = []
        for cand in cands:
            rubric = analyze_candidate(client, cand)
            if rubric.유형 not in kinds:
                kinds.append(rubric.유형)
            if rubric.유형 in _ORDER:  # E·판정실패는 파일 상태에만 남긴다
                add(rubric)
        statuses.append(FileStatus(파일=path.name, 상태="ok · 판정 " + ",".join(kinds), 후보수=len(cands)))

    results.sort(key=lambda r: _ORDER[r.채점표.유형])  # 안정 정렬: 같은 유형은 업로드 순서 유지
    return AnalysisReport(파일들=statuses, 결과=results)
