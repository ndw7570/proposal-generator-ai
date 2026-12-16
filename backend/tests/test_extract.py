import io
import struct
import zipfile
from pathlib import Path

import pymupdf
import pytest

from notice_analyzer import extract as ex
from notice_analyzer.extract import _hwp_para_text, extract_text

REAL = Path(__file__).parent / "fixtures" / "real"


def _pdf(path: Path, text: str | None):
    doc = pymupdf.open()
    page = doc.new_page()
    if text:
        # 기본 폰트는 한글이 없어 CJK 내장 폰트를 쓴다
        page.insert_text((72, 72), text, fontname="korea", fontfile=None)
    doc.save(path)


def test_pdf_text(tmp_path):
    p = tmp_path / "a.pdf"
    _pdf(p, "평가항목 배점")
    r = extract_text(p)
    assert r.status == "ok"
    assert "평가항목" in r.text


def test_pdf_without_text(tmp_path):
    p = tmp_path / "blank.pdf"
    _pdf(p, None)
    r = extract_text(p)
    assert r.status == "글자 없음"
    assert r.text is None


def test_hwpx_text(tmp_path):
    p = tmp_path / "a.hwpx"
    xml = ('<hs:sec xmlns:hp="x" xmlns:hs="y"><hp:p><hp:run><hp:t>평가항목</hp:t></hp:run></hp:p>'
           '<hp:p><hp:run><hp:t>배점 30</hp:t></hp:run></hp:p></hs:sec>')
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Contents/section0.xml", xml)
    r = extract_text(p)
    assert r.status == "ok"
    assert r.text.splitlines()[:2] == ["평가항목", "배점 30"]


def test_hwp_para_text_controls():
    def w(*codes):
        return b"".join(struct.pack("<H", c) for c in codes)

    buf = w(0xAC00) + w(0x0002, 0, 0, 0, 0, 0, 0, 0) + w(0xB098) + w(0x000D) + w(0xD83D, 0xDE00)
    assert _hwp_para_text(buf) == "가나\n😀"


def test_hwp_encrypted_flag(tmp_path, monkeypatch):
    p = tmp_path / "a.hwp"
    p.write_bytes(b"dummy")

    class FakeOle:
        def __init__(self, path):
            pass

        def openstream(self, name):
            header = bytearray(256)
            struct.pack_into("<I", header, 36, 0x04)
            return io.BytesIO(bytes(header))

        def close(self):
            pass

    monkeypatch.setattr(ex.olefile, "OleFileIO", FakeOle)
    r = extract_text(p)
    assert r.status == "암호화 문서"
    assert r.text is None


def test_unknown_ext(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"\x89PNG")
    r = extract_text(p)
    assert r.status == "건너뜀(.png)"
    assert r.text is None


def test_broken_file_no_raise(tmp_path):
    p = tmp_path / "broken.pdf"
    p.write_bytes(b"this is not a pdf")
    r = extract_text(p)
    assert r.status.startswith("오류:")
    assert r.text is None


@pytest.mark.skipif(not REAL.exists(), reason="실데이터 없음")
def test_real_samples():
    files = [f for f in REAL.iterdir() if f.suffix.lower() in (".hwp", ".hwpx", ".pdf")]
    assert files
    for f in files:
        r = extract_text(f)
        assert r.status == "ok", (f.name, r.status)
        assert len(r.text) >= 100, f.name


def _fake_ole(flags, body=b""):
    class FakeOle:
        def __init__(self, path):
            pass

        def openstream(self, name):
            if name == "FileHeader":
                header = bytearray(256)
                struct.pack_into("<I", header, 36, flags)
                return io.BytesIO(bytes(header))
            return io.BytesIO(body)

        def listdir(self):
            return [["FileHeader"], ["BodyText", "Section0"]]

        def close(self):
            pass

    return FakeOle


def test_hwp_password_flag(tmp_path, monkeypatch):
    p = tmp_path / "pw.hwp"
    p.write_bytes(b"dummy")
    monkeypatch.setattr(ex.olefile, "OleFileIO", _fake_ole(0x02 | 0x01))  # 압축 + 암호 설정
    assert extract_text(p).status == "암호화 문서"


def test_hwp_decompress_cap(tmp_path, monkeypatch):
    import zlib as _z
    p = tmp_path / "bomb.hwp"
    p.write_bytes(b"dummy")
    comp = _z.compressobj(9, _z.DEFLATED, -15)
    body = comp.compress(b"\x00" * 5_000_000) + comp.flush()
    monkeypatch.setattr(ex.olefile, "OleFileIO", _fake_ole(0x01, body))
    monkeypatch.setattr(ex, "MAX_STREAM_BYTES", 1_000_000)
    assert extract_text(p).status == "오류: 압축 해제 한도 초과"


def test_hwpx_section_cap(tmp_path, monkeypatch):
    p = tmp_path / "big.hwpx"
    with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("Contents/section0.xml", "<hp:p><hp:t>" + "가" * 100_000 + "</hp:t></hp:p>")
    monkeypatch.setattr(ex, "MAX_STREAM_BYTES", 1000)
    assert extract_text(p).status == "오류: 압축 해제 한도 초과"


def test_hwp_text_prefers_kordoc(tmp_path, monkeypatch):
    p = tmp_path / "a.hwp"
    p.write_bytes(b"x")
    monkeypatch.setattr(ex.kordoc_bridge, "hwp_text", lambda path: "평가항목 배점 (kordoc)")
    r = extract_text(p)
    assert r.status == "ok" and r.text.endswith("(kordoc)")


def test_hwp_text_falls_back_when_kordoc_unavailable(tmp_path, monkeypatch):
    p = tmp_path / "pw.hwp"
    p.write_bytes(b"dummy")
    monkeypatch.setattr(ex.kordoc_bridge, "hwp_text", lambda path: None)
    monkeypatch.setattr(ex.olefile, "OleFileIO", _fake_ole(0x02))
    assert extract_text(p).status == "암호화 문서"  # 자체 파서 경로로 처리됨
