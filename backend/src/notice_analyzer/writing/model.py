from typing import Literal

from pydantic import BaseModel

from ..criteria.model import ItemCode


class Section(BaseModel):
    번호: str
    제목: str
    주S: ItemCode
    부S: list[ItemCode] = []
    요구: list[str] = []
    쪽수: float | None = None
    필수요소: list[str] = []


class Toc(BaseModel):
    공고ID: str
    범위: str
    기준표판: int
    섹션: list[Section]
    자리없는요구봤음: bool = False
    상태: Literal["초안", "확정"] = "초안"
    확정자: str = ""
    확정일: str = ""


LedgerKind = Literal["현황", "계획", "목표"]
LedgerStatus = Literal["확인됨", "AI 추출 · 미확인", "NEEDS DATA", "충돌"]
ID_PREFIX = {"현황": "B", "계획": "C", "목표": "T"}


class LedgerRow(BaseModel):
    id: str = ""
    종류: LedgerKind
    구분: str = ""
    이름: str
    값: str = ""
    단위: str = ""
    뜻: str = ""
    수행기관: str = ""
    연차: str = ""
    섹션: str = ""
    출처: str = ""
    원문: str = ""
    상태: LedgerStatus = "AI 추출 · 미확인"
    확인자: str = ""
    확인일: str = ""


class SectionDraft(BaseModel):
    섹션: str
    본문: str
    잠금: bool = False
    고친사람: str = ""
    생성시각: str = ""
    제외: dict[str, str] = {}
    다시확인: bool = False


PREVIEW_MARK = "미확인 초안"


class PreviewSection(BaseModel):
    섹션: str
    제목: str
    본문: str
    NEEDS_DATA: int
    미확인값: int
    AI기본값: int


class Preview(BaseModel):
    만든시각: str
    상태: Literal["진행 중", "완료", "실패"] = "진행 중"
    오류: str = ""
    전체섹션: int
    섹션: list[PreviewSection] = []
    표시: Literal["미확인 초안"] = PREVIEW_MARK
