from typing import Literal, get_args

from pydantic import BaseModel, model_validator

ItemCode = Literal["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]
GateCode = Literal["G1", "G2", "G3", "G4", "G5", "의무"]

ITEM_CODES: tuple[str, ...] = get_args(ItemCode)
TOTAL_SCORE = 100
SCORE_TOLERANCE = 0.05


class Requirement(BaseModel):
    번호: str
    문장: str
    출처: str = ""
    담당: ItemCode | Literal["기타"] = "기타"
    관문: list[GateCode] = []
    삭제: bool = False


class Gate(BaseModel):
    id: str = ""
    코드: GateCode
    문장: str
    통과조건: str = ""
    출처: str = ""
    사람확인: Literal["", "예", "아니오"] = ""


class Item(BaseModel):
    코드: ItemCode
    배점: float | None
    층1: str = ""
    층2: str = ""
    층3: str = ""


class Limit(BaseModel):
    값: float | None
    단위: str
    원문: str = ""
    출처: str = ""
    공고에없음: bool = False


class RequiredTable(BaseModel):
    이름: str
    최소개수: int
    출처: str = ""


class Limits(BaseModel):
    분량한도: Limit
    지원한도: Limit
    부담비율: Limit
    사업기간: Limit
    필수표: list[RequiredTable] = []


class SourceDoc(BaseModel):
    종류: str
    있음: bool
    위치: str = ""


class Criteria(BaseModel):
    공고ID: str
    범위: str
    유형: Literal["실증형", "고객향", "R&D형", ""] = ""
    판: int = 1
    상태: Literal["초안", "확정"] = "초안"
    확정일: str = ""
    확정자: str = ""
    자료: list[SourceDoc] = []
    관문: list[Gate]
    항목: list[Item]
    요구: list[Requirement]
    한도: Limits

    @model_validator(mode="after")
    def _assign_gate_ids(self):
        taken = [g.id for g in self.관문 if g.id]
        duplicated = sorted({i for i in taken if taken.count(i) > 1})
        if duplicated:
            raise ValueError("관문 id 가 겹친다: " + ", ".join(duplicated))
        used = set(taken)
        for gate in self.관문:
            if gate.id:
                continue
            n = 1
            while f"{gate.코드}-{n}" in used:
                n += 1
            gate.id = f"{gate.코드}-{n}"
            used.add(gate.id)
        return self


def complete_items(items: list[Item]) -> list[Item]:
    codes = [i.코드 for i in items]
    duplicated = sorted({c for c in codes if codes.count(c) > 1})
    if duplicated:
        raise ValueError("항목 코드가 겹친다: " + ", ".join(duplicated))
    by_code = {i.코드: i for i in items}
    return [by_code.get(code) or Item(코드=code, 배점=None) for code in ITEM_CODES]


LIMIT_NAMES = ("분량한도", "지원한도", "부담비율", "사업기간")


def exit_failures(c: Criteria) -> list[str]:
    failures = []
    if not c.범위.strip():
        failures.append("신청 범위가 비어 있다")
    if not c.유형:
        failures.append("공고 유형이 비어 있다")

    total = sum(i.배점 for i in c.항목 if i.배점 is not None)
    if abs(total - TOTAL_SCORE) > SCORE_TOLERANCE:
        failures.append(f"배점 합계가 100이 아니다 ({total:g})")

    live = [r for r in c.요구 if not r.삭제]
    no_owner = [r.번호 for r in live if r.담당 == "기타"]
    if no_owner:
        failures.append("담당 항목이 없는 요구 문장: " + ", ".join(no_owner))
    no_source = [r.번호 for r in live if not r.출처.strip()]
    if no_source:
        failures.append("출처가 없는 요구 문장: " + ", ".join(no_source))

    no_gate_source = [g.id for g in c.관문 if not g.출처.strip()]
    if no_gate_source:
        failures.append("출처가 없는 관문: " + ", ".join(no_gate_source))

    limits = {n: getattr(c.한도, n) for n in LIMIT_NAMES}
    empty_limits = [n for n, x in limits.items() if x.값 is None and not x.공고에없음]
    if empty_limits:
        failures.append("값이 없는 한도: " + ", ".join(empty_limits))
    unsourced_limits = [n for n, x in limits.items() if x.값 is not None and not x.출처.strip()]
    if unsourced_limits:
        failures.append("출처가 없는 한도 값: " + ", ".join(unsourced_limits))
    return failures


def next_requirement_number(reqs: list[Requirement]) -> str:
    highest = max((int(r.번호[1:]) for r in reqs), default=0)
    return f"R{highest + 1:02d}"
