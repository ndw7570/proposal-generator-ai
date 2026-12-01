"""업로드 파일 정리: zip 은 풀고 나머지는 그대로 넘긴다."""

import zipfile
from pathlib import Path

_UTF8_FLAG = 0x800


def _entry_name(info: zipfile.ZipInfo) -> str:
    # 한국 공공기관 zip 은 대부분 UTF-8 비트 없이 CP949 로 이름을 쓴다.
    # zipfile 은 그런 이름을 cp437 로 읽으므로 바이트로 되돌려 CP949 로 다시 읽는다.
    if info.flag_bits & _UTF8_FLAG:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _extract_zip(zpath: Path, workdir: Path) -> list[Path]:
    dest_root = (workdir / zpath.stem).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    out = []
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            target = (dest_root / _entry_name(info)).resolve()
            if not target.is_relative_to(dest_root):
                continue  # zip slip: 압축 밖으로 나가는 경로는 버린다
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
            out.append(target)
    return out


def unpack_uploads(paths: list[Path], workdir: Path) -> list[Path]:
    """zip 은 workdir/<zip이름>/ 에 한 단계만 풀고, 나머지 파일은 그대로 돌려준다."""
    workdir.mkdir(parents=True, exist_ok=True)
    result: list[Path] = []
    for p in paths:
        if p.suffix.lower() == ".zip" and zipfile.is_zipfile(p):
            result.extend(_extract_zip(p, workdir))
        else:
            result.append(p)
    return result
