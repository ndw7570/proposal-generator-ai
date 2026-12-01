"""채점표 데이터 모델과 배점 합계 검증. 필드 이름이 곧 출력 JSON 의 한글 키다."""

from typing import Literal

from pydantic import BaseModel

RubricType = Literal["A", "B", "C", "D", "E", "판정실패"]
DEFAULT_TOTAL = 100


class Detail(BaseModel):
    내용: str
    배점: float | None = None


class Item(BaseModel):
    대항목: str
    배점: float | None = None
    방식: str = ""
    세부: list[Detail] = []


class Source(BaseModel):
    파일: str
    근거: str = ""


class Rubric(BaseModel):
    유형: RubricType
    평가단계: str = ""
    총점: float | None = None
    항목: list[Item] = []
    척도: str = ""
    정량기준: list[str] = []
    가점: list[str] = []
    감점: list[str] = []
    출처: Source


def _n(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def validate_rubric(r: Rubric) -> list[str]:
    """A·B 유형만 배점 합을 맞춰 본다. 틀리면 사람이 검수할 경고 문구를 돌려준다."""
    if r.유형 not in ("A", "B"):
        return []
    warnings = []
    for it in r.항목:
        if it.배점 is None:
            warnings.append(f"'{it.대항목}' 배점 없음")
            continue
        pts = [d.배점 for d in it.세부 if d.배점 is not None]
        if pts and sum(pts) != it.배점:
            warnings.append(f"'{it.대항목}' 세부 합 {_n(sum(pts))} ≠ 배점 {_n(it.배점)}")
    known = [it.배점 for it in r.항목 if it.배점 is not None]
    total = r.총점 if r.총점 is not None else DEFAULT_TOTAL
    if known and len(known) == len(r.항목) and sum(known) != total:
        warnings.append(f"대항목 합 {_n(sum(known))} ≠ 총점 {_n(total)}")
    return warnings
