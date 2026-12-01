"""업로드 파일 정리: zip 은 풀고 나머지는 그대로 넘긴다."""

import zipfile
from pathlib import Path

_UTF8_FLAG = 0x800
_CHUNK = 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024  # zip 하나를 풀었을 때 합계 상한(압축 폭탄 방지)
MAX_ENTRIES = 500

Errors = list[tuple[str, str]]


class _TooBig(Exception):
    pass


def _entry_name(info: zipfile.ZipInfo) -> str:
    # 한국 공공기관 zip 은 대부분 UTF-8 비트 없이 CP949 로 이름을 쓴다.
    # zipfile 은 그런 이름을 cp437 로 읽으므로 바이트로 되돌려 CP949 로 다시 읽는다.
    if info.flag_bits & _UTF8_FLAG:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _copy_entry(z: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path, budget: int) -> int:
    # 헤더의 file_size 는 거짓일 수 있으므로 실제로 풀리는 바이트를 세며 복사한다.
    written = 0
    with z.open(info) as src, target.open("wb") as dst:
        while chunk := src.read(_CHUNK):
            written += len(chunk)
            if written > budget:
                raise _TooBig
            dst.write(chunk)
    return written


def _extract_zip(zpath: Path, dest_root: Path, errors: Errors) -> list[Path]:
    dest_root = dest_root.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    out: list[Path] = []
    try:
        z = zipfile.ZipFile(zpath)
    except (zipfile.BadZipFile, OSError) as e:
        errors.append((zpath.name, f"오류: {type(e).__name__}"))
        return out
    with z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        if len(entries) > MAX_ENTRIES:
            errors.append((zpath.name, f"오류: 항목 수 한도 초과({len(entries)}개 중 {MAX_ENTRIES}개만)"))
            entries = entries[:MAX_ENTRIES]
        budget = MAX_UNPACKED_BYTES
        for info in entries:
            name = _entry_name(info)
            target = (dest_root / name).resolve()
            if target == dest_root or not target.is_relative_to(dest_root):
                continue  # zip slip·"sub/.." 같은 이름은 버린다
            try:
                if info.file_size > budget:
                    raise _TooBig
                target.parent.mkdir(parents=True, exist_ok=True)
                budget -= _copy_entry(z, info, target, budget)
                out.append(target)
            except _TooBig:
                target.unlink(missing_ok=True)
                errors.append((Path(name).name, "오류: 압축 해제 한도 초과"))
            except Exception as e:  # 암호·CRC 오류·쓸 수 없는 이름: 그 항목만 실패로 남긴다
                target.unlink(missing_ok=True)
                errors.append((Path(name).name, f"오류: {type(e).__name__}"))
    return out


def unpack_uploads(paths: list[Path], workdir: Path, errors: Errors | None = None) -> list[Path]:
    """zip 은 한 단계만 풀고 나머지 파일은 그대로 돌려준다. 풀지 못한 항목은 errors 에 (이름, 사유) 로 남긴다."""
    errors = [] if errors is None else errors
    workdir.mkdir(parents=True, exist_ok=True)
    result: list[Path] = []
    for idx, p in enumerate(paths):
        if p.suffix.lower() == ".zip":
            # 이름이 같은 zip 이 여러 개 올라와도 서로 덮어쓰지 않게 순번 폴더에 푼다.
            result.extend(_extract_zip(p, workdir / f"{idx:03d}_{p.stem}", errors))
        else:
            result.append(p)
    return result
