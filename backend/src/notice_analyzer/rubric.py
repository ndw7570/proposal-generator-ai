"""채점표 데이터 모델과 배점 합계 검증. 필드 이름이 곧 출력 JSON 의 한글 키다."""

from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

RubricType = Literal["A", "B", "C", "D", "E", "판정실패"]
DEFAULT_TOTAL = 100


class _LLMModel(BaseModel):
    """로컬 LLM 은 빈 칸을 null 로 준다. 기본값이 있는 칸의 null 은 기본값으로 바꿔 통째 거부를 막는다."""

    @model_validator(mode="before")
    @classmethod
    def _drop_nulls(cls, data):
        if isinstance(data, dict):
            fields = cls.model_fields
            return {k: v for k, v in data.items()
                    if not (v is None and k in fields and fields[k].default is not None
                            and not fields[k].is_required())}
        return data


class Detail(_LLMModel):
    내용: str
    배점: float | None = None
    척도: str = ""  # 점수 단계 "10/8/6/3/1" - 표에 있을 때만
    분량비율: float | None = None  # 세부 배점 / 대항목 배점


class Item(_LLMModel):
    대항목: str
    배점: float | None = None
    방식: str = ""
    표준분류: str = ""  # 보조 표시(taxonomy). 목차는 원래 이름을 쓴다
    분량비율: float | None = None  # 배점 / 총점
    세부: list[Detail] = []


class Source(_LLMModel):
    파일: str
    근거: str = ""


class Rubric(_LLMModel):
    유형: RubricType
    평가단계: str = ""
    총점: float | None = None
    항목: list[Item] = []
    척도: str = ""
    정량기준: list[str] = []
    가점: list[str] = []
    감점: list[str] = []
    출처: Source

    @field_validator("정량기준", "가점", "감점", mode="before")
    @classmethod
    def _flatten(cls, v):
        # 모델이 문자열 대신 {"항목":…, "기준":…} 객체를 주기도 한다(실측). 정보는 살려 한 줄로 편다.
        if not isinstance(v, list):
            return v
        return [" / ".join(f"{k}: {x}" for k, x in it.items()) if isinstance(it, dict) else
                ("" if it is None else str(it)) for it in v]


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
