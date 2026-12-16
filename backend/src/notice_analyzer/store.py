"""가져온 공고를 공고별 폴더에 저장한다: notices/<공고ID>/{files/, meta.json, result.json}."""

import json
import re
import shutil
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from .bizinfo import Notice

MAX_FILE_BYTES = 50 * 1024 * 1024
_ID = re.compile(r"PBLN_\d+")
_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_CHUNK = 1024 * 1024
# 기업마당 내려받기는 일반 브라우저 UA 가 아니면 막힐 수 있어 흔한 값으로 둔다.
_HEADERS = {"User-Agent": "Mozilla/5.0"}


def valid_id(notice_id: str) -> bool:
    return bool(_ID.fullmatch(notice_id or ""))


@dataclass
class SaveResult:
    저장: list[str] = field(default_factory=list)
    실패: list[tuple[str, str]] = field(default_factory=list)


class _TooBig(Exception):
    pass


class StoreBusy(Exception):
    """같은 공고를 처리 중이거나, 저장 폴더의 파일이 다른 프로그램에 열려 있다."""


def _safe_name(name: str, idx: int, used: set[str]) -> str:
    base = _BAD_CHARS.sub("_", Path((name or "").replace("\\", "/")).name).strip(" .")
    base = base or f"파일{idx + 1}"
    candidate, k = base, 2
    # Windows 파일시스템은 대소문자를 구분하지 않으므로 A.pdf 와 a.pdf 를 같은 이름으로 본다.
    while candidate.casefold() in used:
        candidate, k = f"{k}_{base}", k + 1
    used.add(candidate.casefold())
    return candidate


class NoticeStore:
    def __init__(self, root: Path, http: httpx.Client | None = None, max_file_bytes: int = MAX_FILE_BYTES):
        self.root = Path(root) / "notices"
        self._http = http or httpx.Client(timeout=120, follow_redirects=True, headers=_HEADERS)
        self.max_file_bytes = max_file_bytes
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @contextmanager
    def lock(self, notice_id: str):
        """공고 하나에 가져오기·분석이 동시에 돌지 않게 한다. 이미 잡혀 있으면 기다리지 않고 StoreBusy."""
        with self._guard:
            lk = self._locks.setdefault(notice_id, threading.Lock())
        if not lk.acquire(blocking=False):
            raise StoreBusy("이 공고를 처리 중입니다. 끝난 뒤 다시 눌러 주세요")
        try:
            yield
        finally:
            lk.release()

    def _dir(self, notice_id: str) -> Path:
        if not valid_id(notice_id):
            raise ValueError(f"잘못된 공고ID: {notice_id!r}")
        return self.root / notice_id

    def saved_ids(self) -> set[str]:
        if not self.root.exists():
            return set()
        return {d.name for d in self.root.iterdir() if (d / "meta.json").exists()}

    def _download(self, url: str, target: Path) -> None:
        written = 0
        with self._http.stream("GET", url) as r:
            if r.status_code >= 400:
                raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
            with target.open("wb") as out:
                for chunk in r.iter_bytes(_CHUNK):
                    written += len(chunk)
                    if written > self.max_file_bytes:
                        raise _TooBig
                    out.write(chunk)

    def save(self, notice: Notice) -> SaveResult:
        d = self._dir(notice.공고ID)
        d.mkdir(parents=True, exist_ok=True)
        # 새 폴더에 다 받은 뒤 바꿔 끼운다. 도중에 실패해도 이전 파일이 반쯤 지워진 채 남지 않게.
        new_dir, files_dir, old_dir = d / "files.new", d / "files", d / "files.old"
        shutil.rmtree(new_dir, ignore_errors=True)
        new_dir.mkdir()
        result, used = SaveResult(), set()
        for idx, rf in enumerate(notice.파일):
            name = _safe_name(rf.이름, idx, used)
            target = new_dir / name
            try:
                self._download(rf.주소, target)
                result.저장.append(name)
            except _TooBig:
                target.unlink(missing_ok=True)
                result.실패.append((name, "크기 한도 초과"))
            except httpx.HTTPStatusError as e:
                target.unlink(missing_ok=True)
                result.실패.append((name, f"HTTP {e.response.status_code}"))
            except Exception as e:  # 잘못된 URL 등 어떤 오류든 그 파일만 실패로 남기고 계속한다
                target.unlink(missing_ok=True)
                result.실패.append((name, type(e).__name__))
        self._swap(new_dir, files_dir, old_dir)
        (d / "result.json").unlink(missing_ok=True)  # 파일이 바뀌었으니 이전 분석은 무효
        meta = notice.model_dump() | {"저장": result.저장, "실패": result.실패}
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return result

    @staticmethod
    def _swap(new_dir: Path, files_dir: Path, old_dir: Path) -> None:
        shutil.rmtree(old_dir, ignore_errors=True)
        if files_dir.exists():
            try:
                files_dir.rename(old_dir)
            except OSError:
                # Windows 에서 공고문을 뷰어로 열어 두면 폴더를 옮길 수 없다. 이전 파일은 그대로 둔다.
                shutil.rmtree(new_dir, ignore_errors=True)
                raise StoreBusy("저장된 공고 파일이 다른 프로그램에 열려 있습니다. 닫은 뒤 다시 가져오세요") from None
        new_dir.rename(files_dir)
        shutil.rmtree(old_dir, ignore_errors=True)

    def files(self, notice_id: str) -> list[Path]:
        files_dir = self._dir(notice_id) / "files"
        return sorted(p for p in files_dir.iterdir() if p.is_file()) if files_dir.exists() else []

    def meta(self, notice_id: str) -> dict | None:
        p = self._dir(notice_id) / "meta.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save_result(self, notice_id: str, report: dict) -> None:
        p = self._dir(notice_id) / "result.json"
        p.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    def load_result(self, notice_id: str) -> dict | None:
        p = self._dir(notice_id) / "result.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
