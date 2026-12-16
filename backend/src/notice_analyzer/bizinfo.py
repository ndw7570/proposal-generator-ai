"""기업마당 지원사업정보 API → 공고 목록."""

import html
import re
from typing import Literal

import httpx
from pydantic import BaseModel

API_URL = "https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do"
FINANCE = "금융"


class RemoteFile(BaseModel):
    이름: str
    주소: str
    구분: Literal["공고문", "첨부"]


class Notice(BaseModel):
    공고ID: str
    공고명: str
    대분류: str = ""
    중분류: str = ""
    대상: str = ""
    소관기관: str = ""
    수행기관: str = ""
    신청기간: str = ""
    등록일: str = ""
    상세링크: str = ""
    요약: str = ""
    파일: list[RemoteFile] = []


class BizinfoError(Exception):
    pass


def _clean(text: str | None) -> str:
    text = re.sub(r"<br\s*/?>|</p>", "\n", text or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", text)).strip()


def _files(it: dict) -> list[RemoteFile]:
    out = []
    # 이름이 비어도 주소가 있으면 받는다(저장소가 "파일N" 으로 이름을 붙인다).
    if it.get("printFlpthNm"):
        out.append(RemoteFile(이름=it.get("printFileNm") or "", 주소=it["printFlpthNm"], 구분="공고문"))
    names = (it.get("fileNm") or "").split("@")
    urls = (it.get("flpthNm") or "").split("@")
    for name, url in zip(names, urls):
        if url:
            out.append(RemoteFile(이름=name, 주소=url, 구분="첨부"))
    return out


def _notice(it: dict) -> Notice:
    s = lambda k: str(it.get(k) or "").strip()  # noqa: E731
    return Notice(
        공고ID=s("pblancId"), 공고명=s("pblancNm"), 대분류=s("pldirSportRealmLclasCodeNm"),
        중분류=s("pldirSportRealmMlsfcCodeNm"), 대상=s("trgetNm"), 소관기관=s("jrsdInsttNm"),
        수행기관=s("excInsttNm"), 신청기간=s("reqstBeginEndDe"), 등록일=s("creatPnttm")[:10],
        상세링크=s("pblancUrl"), 요약=_clean(it.get("bsnsSumryCn")), 파일=_files(it),
    )


class BizinfoClient:
    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None, timeout: float = 60):
        self._key = api_key
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def fetch_all(self) -> list[Notice]:
        params = {"crtfcKey": self._key, "dataType": "json", "searchCnt": "0"}
        try:
            r = self._http.get(API_URL, params=params)
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPStatusError as e:
            # 요청 URL 에 인증키가 들어 있으므로 예외 원문을 그대로 싣지 않는다.
            raise BizinfoError(f"기업마당 API 오류: HTTP {e.response.status_code}") from None
        except (httpx.HTTPError, ValueError) as e:
            raise BizinfoError(f"기업마당 API 연결 실패: {type(e).__name__}") from None
        if isinstance(data, dict) and data.get("reqErr"):
            raise BizinfoError(f"API 거부: {data['reqErr']}")
        items = data.get("jsonArray", []) if isinstance(data, dict) else []
        notices = [_notice(it) for it in items if it.get("pblancId")]
        notices.sort(key=lambda n: n.등록일, reverse=True)
        return notices


def filter_notices(items: list[Notice], q: str = "", field: str = "", exclude_finance: bool = True) -> list[Notice]:
    q = q.strip().lower()
    out = []
    for n in items:
        if exclude_finance and n.대분류 == FINANCE and field != FINANCE:
            continue
        if field and n.대분류 != field:
            continue
        if q and q not in f"{n.공고명} {n.소관기관} {n.수행기관}".lower():
            continue
        out.append(n)
    return out
