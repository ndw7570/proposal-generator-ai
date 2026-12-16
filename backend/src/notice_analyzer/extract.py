"""공고 파일(pdf / hwpx / hwp)에서 글자를 뽑는다. 예외를 밖으로 던지지 않고 상태로 알린다."""

import html
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import olefile
import pymupdf

from . import kordoc_bridge

HWPTAG_PARA_TEXT = 67
_HWP_FLAG_COMPRESSED = 0x01
_HWP_FLAG_PASSWORD = 0x02  # 암호 설정 문서
_HWP_FLAG_ENCRYPTED = 0x04  # 배포용(암호화) 문서
MAX_STREAM_BYTES = 100 * 1024 * 1024  # 한 스트림을 풀었을 때 상한(압축 폭탄 방지)


@dataclass
class ExtractResult:
    text: str | None
    status: str


class _Encrypted(Exception):
    pass


class _TooBig(Exception):
    pass


def _pdf(path: Path) -> str:
    with pymupdf.open(path) as doc:
        return "\n".join(page.get_text() for page in doc)


def _hwpx(path: Path) -> str:
    lines = []
    with zipfile.ZipFile(path) as z:
        sections = sorted(
            (n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
            key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()),
        )
        for name in sections:
            info = z.getinfo(name)
            if info.file_size > MAX_STREAM_BYTES:
                raise _TooBig
            with z.open(info) as f:
                raw = f.read(MAX_STREAM_BYTES + 1)
            if len(raw) > MAX_STREAM_BYTES:
                raise _TooBig
            xml = raw.decode("utf-8", "replace")
            for para in xml.split("</hp:p>"):
                lines.append("".join(re.findall(r"<hp:t(?:\s[^>]*)?>([^<]*)</hp:t>", para)))
    return html.unescape("\n".join(lines)).strip()


def _hwp_para_text(buf: bytes) -> str:
    """HWP 문단 글자 레코드. 제어문자는 종류에 따라 1 또는 8 wchar 를 차지한다."""
    out, i, n = bytearray(), 0, len(buf) // 2
    while i < n:
        c = struct.unpack_from("<H", buf, i * 2)[0]
        if c in (10, 13):
            out += b"\n\x00"
            i += 1
        elif c == 9:
            out += b"\t\x00"
            i += 8
        elif c < 24:
            i += 8  # 확장·인라인 컨트롤(표, 그림, 각주 등)
        elif c < 32:
            i += 1
        else:
            out += buf[i * 2:i * 2 + 2]
            i += 1
    # 서로게이트 쌍이 두 단위로 나뉘어 있으므로 바이트를 모았다가 한 번에 디코드한다.
    return out.decode("utf-16le", "replace")


def _hwp(path: Path) -> str:
    # kordoc 이 있으면 그쪽이 더 정확하다(표·각주 포함). 없거나 실패하면 자체 파서.
    text = kordoc_bridge.hwp_text(path)
    if text and text.strip():
        return text
    ole = olefile.OleFileIO(path)
    try:
        header = ole.openstream("FileHeader").read()
        flags = struct.unpack_from("<I", header, 36)[0]
        if flags & (_HWP_FLAG_ENCRYPTED | _HWP_FLAG_PASSWORD):
            raise _Encrypted
        sections = sorted(
            (s for s in ole.listdir() if s[0] == "BodyText"),
            key=lambda s: int(s[1].removeprefix("Section")),
        )
        texts = []
        for s in sections:
            data = ole.openstream(s).read()
            if flags & _HWP_FLAG_COMPRESSED:
                d = zlib.decompressobj(-15)
                data = d.decompress(data, MAX_STREAM_BYTES + 1)
                if len(data) > MAX_STREAM_BYTES:
                    raise _TooBig
            pos = 0
            while pos + 4 <= len(data):
                h = struct.unpack_from("<I", data, pos)[0]
                pos += 4
                tag, size = h & 0x3FF, (h >> 20) & 0xFFF
                if size == 0xFFF:
                    size = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                if tag == HWPTAG_PARA_TEXT:
                    texts.append(_hwp_para_text(data[pos:pos + size]))
                pos += size
        return "\n".join(texts)
    finally:
        ole.close()


_READERS = {".pdf": _pdf, ".hwpx": _hwpx, ".hwp": _hwp}


def extract_text(path: Path) -> ExtractResult:
    ext = path.suffix.lower()
    reader = _READERS.get(ext)
    if reader is None:
        return ExtractResult(None, f"건너뜀({ext})")
    try:
        text = reader(path)
    except _Encrypted:
        return ExtractResult(None, "암호화 문서")
    except _TooBig:
        return ExtractResult(None, "오류: 압축 해제 한도 초과")
    except Exception as e:  # 깨진 파일 하나가 전체 분석을 멈추지 않게 한다
        return ExtractResult(None, f"오류: {type(e).__name__}")
    if not text or not text.strip():
        return ExtractResult(None, "글자 없음")
    return ExtractResult(text, "ok")
