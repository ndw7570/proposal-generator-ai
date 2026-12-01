import zipfile
from pathlib import Path

from notice_analyzer.unpack import unpack_uploads


class _RawNameInfo(zipfile.ZipInfo):
    """zipfile 은 비ASCII 이름에 UTF-8 비트를 켜 버리므로, 이름 바이트를 그대로 쓰게 해 CP949 zip 을 재현한다."""

    raw: bytes = b""

    def _encodeFilenameFlags(self):
        return self.raw, self.flag_bits & ~0x800


def _zip_with_raw_name(path: Path, raw_name: bytes, data: bytes = b"x"):
    info = _RawNameInfo(raw_name.decode("cp437"))
    info.raw = raw_name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(info, data)


def test_plain_file_passthrough(tmp_path):
    f = tmp_path / "a.pdf"
    f.write_bytes(b"%PDF")
    assert unpack_uploads([f], tmp_path / "w") == [f]


def test_zip_extracts_cp949_korean_name(tmp_path):
    z = tmp_path / "files.zip"
    _zip_with_raw_name(z, "공고문.hwp".encode("cp949"))
    out = unpack_uploads([z], tmp_path / "w")
    assert [p.name for p in out] == ["공고문.hwp"]
    assert out[0].read_bytes() == b"x"


def test_zip_utf8_name_kept(tmp_path):
    z = tmp_path / "files.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("평가표.pdf", b"y")  # 비ASCII → zipfile 이 UTF-8 비트를 켠다
    out = unpack_uploads([z], tmp_path / "w")
    assert [p.name for p in out] == ["평가표.pdf"]


def test_zip_slip_blocked(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../evil.txt", b"bad")
        zf.writestr("ok.txt", b"ok")
    work = tmp_path / "w"
    out = unpack_uploads([z], work)
    assert [p.name for p in out] == ["ok.txt"]
    assert not (tmp_path / "evil.txt").exists()
    assert not (work / "evil.txt").exists()


def test_nested_zip_one_level(tmp_path):
    inner = tmp_path / "inner.zip"
    with zipfile.ZipFile(inner, "w") as zf:
        zf.writestr("deep.pdf", b"d")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as zf:
        zf.write(inner, "inner.zip")
        zf.writestr("top.pdf", b"t")
    out = unpack_uploads([outer], tmp_path / "w")
    assert sorted(p.name for p in out) == ["inner.zip", "top.pdf"]


def test_directory_entries_ignored(tmp_path):
    z = tmp_path / "d.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("sub/", b"")
        zf.writestr("sub/a.pdf", b"a")
    out = unpack_uploads([z], tmp_path / "w")
    assert [p.name for p in out] == ["a.pdf"]
