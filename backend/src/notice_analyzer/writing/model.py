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
