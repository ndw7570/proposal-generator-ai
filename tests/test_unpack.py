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


def test_password_entry_reported_not_raised(tmp_path):
    z = tmp_path / "pw.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("secret.pdf", b"x")
        zf.writestr("ok.pdf", b"o")
    _mark_first_entry_encrypted(z)
    errors = []
    out = unpack_uploads([z], tmp_path / "w", errors)
    assert [p.name for p in out] == ["ok.pdf"]
    assert errors and errors[0][0] == "secret.pdf" and errors[0][1].startswith("오류:")


def test_corrupt_zip_reported(tmp_path):
    z = tmp_path / "bad.zip"
    with zipfile.ZipFile(z, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("a.pdf", b"AAAAAAAAAAAAAAAA")
    data = bytearray(z.read_bytes())
    i = data.find(b"AAAA")
    data[i:i + 4] = b"BBBB"  # 내용만 바꿔 CRC 불일치
    z.write_bytes(bytes(data))
    errors = []
    assert unpack_uploads([z], tmp_path / "w", errors) == []
    assert errors[0][0] == "a.pdf"


def test_dotdot_entry_is_skipped(tmp_path):
    z = tmp_path / "dd.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("sub/..", b"x")
        zf.writestr("ok.pdf", b"o")
    assert [p.name for p in unpack_uploads([z], tmp_path / "w", [])] == ["ok.pdf"]


def test_unpacked_size_cap(tmp_path, monkeypatch):
    import notice_analyzer.unpack as up
    monkeypatch.setattr(up, "MAX_UNPACKED_BYTES", 100)
    z = tmp_path / "bomb.zip"
    with zipfile.ZipFile(z, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("small.pdf", b"s" * 10)
        zf.writestr("big.pdf", b"0" * 10_000)
    errors = []
    out = unpack_uploads([z], tmp_path / "w", errors)
    assert [p.name for p in out] == ["small.pdf"]
    assert errors == [("big.pdf", "오류: 압축 해제 한도 초과")]
    assert not list((tmp_path / "w").rglob("big.pdf"))


def test_entry_count_cap(tmp_path, monkeypatch):
    import notice_analyzer.unpack as up
    monkeypatch.setattr(up, "MAX_ENTRIES", 2)
    z = tmp_path / "many.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for i in range(5):
            zf.writestr(f"{i}.pdf", b"x")
    errors = []
    assert len(unpack_uploads([z], tmp_path / "w", errors)) == 2
    assert errors == [("many.zip", "오류: 항목 수 한도 초과(5개 중 2개만)")]


def test_same_named_zips_do_not_collide(tmp_path):
    outs = []
    for d, content in (("d1", b"one"), ("d2", b"two")):
        (tmp_path / d).mkdir()
        z = tmp_path / d / "bundle.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("a.pdf", content)
        outs.append(z)
    out = unpack_uploads(outs, tmp_path / "w")
    assert sorted(p.read_bytes() for p in out) == [b"one", b"two"]


def _mark_first_entry_encrypted(path):
    """zipfile 은 쓰기 때 암호 비트를 지우므로, 첫 항목의 지역·중앙 헤더 플래그를 직접 켠다."""
    data = bytearray(path.read_bytes())
    assert data[:4] == b"PK"
    data[6] |= 0x1
    c = data.find(b"PK")
    data[c + 8] |= 0x1
    path.write_bytes(bytes(data))
