import re
from datetime import date
from typing import Literal

from pydantic import BaseModel

STALE_YEARS = 3
COMPANY_MARKS = re.compile(r"㈜|\(주\)|주식회사")


class CaseCard(BaseModel):
    id: str
    종류: Literal["실적", "사례"]
    주장: str
    출처: str
    효과수치: str = ""
    규모: str = ""
    연도: int | None = None
    상태: Literal["완료", "진행 중", "모름"] = "모름"
    고객: str = ""
    실명허락: Literal["예", "아니오", "모름"] = "모름"
    산업: str = ""
    공정: list[str] = []
    문제유형: list[str] = []
    주체: str = ""
    발주처: str = ""
    수치증빙: bool = False
    묶음: list[str] = []
    메모: str = ""
    확인상태: Literal["확인 필요", "확인됨"] = "확인 필요"


class LinkedCase(BaseModel):
    id: str
    추정: bool = True


class ProductCard(BaseModel):
    id: str
    대표이름: str
    한줄설명: str
    출처: str
    다른이름: list[str] = []
    문제유형: list[str] = []
    주요기능: str = ""
    핵심기술: str = ""
    산업: list[str] = []
    공정: list[str] = []
    과제적용: list[str] = []
    제품수치: str = ""
    인증: str = ""
    출시: str = ""
    연결사례: list[LinkedCase] = []
    메모: str = ""
    확인상태: Literal["확인 필요", "확인됨"] = "확인 필요"

    @property
    def 구분(self) -> str:
        return {"P": "판매·개발 중", "X": "과제 산출물", "Q": "참여기관"}[self.id.split("-")[0]]


def check_reasons(card: CaseCard, today: date) -> list[str]:
    reasons = []
    if card.연도 is None:
        reasons.append("날짜 없음")
    elif today.year - card.연도 > STALE_YEARS:
        reasons.append("3년이 넘은 근거")
    if not card.수치증빙:
        reasons.append("수치 증빙 없음")
    if card.상태 == "진행 중":
        reasons.append("진행 중인 과제")
    return reasons


def _customer_core(name: str) -> str:
    return COMPANY_MARKS.sub("", name).strip()


def mask(text: str, card: CaseCard) -> str:
    core = _customer_core(card.고객)
    if card.실명허락 == "예" or not core:
        return text
    alias = f"{card.산업} A사".strip()
    pattern = re.compile(rf"(?:㈜|\(주\)|주식회사\s*)?{re.escape(core)}(?:㈜|\(주\))?")
    return pattern.sub(alias, text)
