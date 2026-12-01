"""가져온 공고를 공고별 폴더에 저장한다: notices/<공고ID>/{files/, meta.json, result.json}."""

import json
import re
import shutil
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


def _safe_name(name: str, idx: int, used: set[str]) -> str:
    base = _BAD_CHARS.sub("_", Path((name or "").replace("\\", "/")).name).strip(" .")
    base = base or f"파일{idx + 1}"
    candidate, k = base, 2
    while candidate in used:
        candidate, k = f"{k}_{base}", k + 1
    used.add(candidate)
    return candidate


class NoticeStore:
    def __init__(self, root: Path, http: httpx.Client | None = None, max_file_bytes: int = MAX_FILE_BYTES):
        self.root = Path(root) / "notices"
        self._http = http or httpx.Client(timeout=120, follow_redirects=True, headers=_HEADERS)
        self.max_file_bytes = max_file_bytes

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
        files_dir = d / "files"
        # 다시 가져오면 이전 파일을 지우고 새로 받는다(공고가 변경 공고로 바뀌는 일이 있다).
        shutil.rmtree(files_dir, ignore_errors=True)
        files_dir.mkdir(parents=True)
        result, used = SaveResult(), set()
        for idx, rf in enumerate(notice.파일):
            name = _safe_name(rf.이름, idx, used)
            target = files_dir / name
            try:
                self._download(rf.주소, target)
                result.저장.append(name)
            except _TooBig:
                target.unlink(missing_ok=True)
                result.실패.append((name, "크기 한도 초과"))
            except httpx.HTTPStatusError as e:
                target.unlink(missing_ok=True)
                result.실패.append((name, f"HTTP {e.response.status_code}"))
            except (httpx.HTTPError, OSError) as e:
                target.unlink(missing_ok=True)
                result.실패.append((name, type(e).__name__))
        (d / "result.json").unlink(missing_ok=True)  # 파일이 바뀌었으니 이전 분석은 무효
        meta = notice.model_dump() | {"저장": result.저장, "실패": result.실패}
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return result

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
