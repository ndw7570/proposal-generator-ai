import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from .model import Criteria, Requirement, exit_failures

SCHEMA = """
CREATE TABLE IF NOT EXISTS criteria (
    공고ID TEXT NOT NULL,
    범위 TEXT NOT NULL,
    판 INTEGER NOT NULL,
    상태 TEXT NOT NULL,
    본문 TEXT NOT NULL,
    저장시각 TEXT NOT NULL,
    PRIMARY KEY (공고ID, 범위, 판)
)
"""
NUMBERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS criteria_numbers (
    공고ID TEXT NOT NULL,
    범위 TEXT NOT NULL,
    최고번호 INTEGER NOT NULL,
    PRIMARY KEY (공고ID, 범위)
)
"""
NUMBER_PATTERN = re.compile(r"R(\d{2}|[1-9]\d{2,})")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class ConfirmBlocked(Exception):
    def __init__(self, failures: list[str]):
        super().__init__("; ".join(failures))
        self.failures = failures


class ScopeExists(Exception):
    pass


class CriteriaRepo:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(SCHEMA)
            conn.execute(NUMBERS_SCHEMA)

    def _connect(self):
        return closing(_Connection(self.db_path))

    def save(self, c: Criteria) -> Criteria:
        with self._connect() as conn:
            row = _latest_row(conn, c.공고ID, c.범위)
            previous = Criteria.model_validate_json(row["본문"]).요구 if row else []
            _check_numbers(previous, c.요구)
            numbered = _number_new_rows(previous, c.요구, _highest_used(conn, c.공고ID, c.범위))
            saved = _store(conn, row, c.model_copy(update={"요구": numbered}))
            conn.commit()
        return saved

    def save_draft(self, c: Criteria, overwrite: bool) -> Criteria:
        with self._connect() as conn:
            row = _latest_row(conn, c.공고ID, c.범위)
            if row is not None and not overwrite:
                raise ScopeExists(f"이미 기준표가 있다: {c.공고ID} / {c.범위}")
            start = _highest_used(conn, c.공고ID, c.범위)
            numbered = [r.model_copy(update={"번호": _format_number(start + n)}) for n, r in enumerate(c.요구, 1)]
            saved = _store(conn, row, c.model_copy(update={"요구": numbered}))
            conn.commit()
        return saved

    def latest(self, 공고ID: str, 범위: str) -> Criteria | None:
        with self._connect() as conn:
            row = _latest_row(conn, 공고ID, 범위)
        return Criteria.model_validate_json(row["본문"]) if row else None

    def versions(self, 공고ID: str, 범위: str) -> list[Criteria]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT 본문 FROM criteria WHERE 공고ID=? AND 범위=? ORDER BY 판",
                (공고ID, 범위),
            ).fetchall()
        return [Criteria.model_validate_json(r["본문"]) for r in rows]

    def scopes(self, 공고ID: str) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT 범위 FROM criteria WHERE 공고ID=? ORDER BY 범위", (공고ID,),
            ).fetchall()
        return [r["범위"] for r in rows]

    def all_scopes(self) -> list[tuple[str, str]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT DISTINCT 공고ID, 범위 FROM criteria ORDER BY 공고ID, 범위").fetchall()
        return [(r["공고ID"], r["범위"]) for r in rows]

    def confirm(self, 공고ID: str, 범위: str, 확정자: str, 확정일: str) -> Criteria:
        with self._connect() as conn:
            row = _latest_row(conn, 공고ID, 범위)
            if row is None:
                raise LookupError(f"저장된 기준이 없다: {공고ID} / {범위}")
            current = Criteria.model_validate_json(row["본문"])
            if current.상태 == "확정":
                raise ConfirmBlocked(["이미 확정된 판이다"])
            if not _is_date(확정일):
                raise ConfirmBlocked(["확정일이 YYYY-MM-DD 날짜가 아니다"])
            failures = exit_failures(current)
            if not 확정자.strip():
                failures.append("확정한 사람이 비어 있다")
            if failures:
                raise ConfirmBlocked(failures)
            done = current.model_copy(update={"상태": "확정", "확정자": 확정자, "확정일": 확정일})
            _update(conn, done)
            conn.commit()
        return done


class _Connection(sqlite3.Connection):
    def __init__(self, path):
        super().__init__(str(path))
        self.row_factory = sqlite3.Row


def _latest_row(conn, 공고ID, 범위):
    return conn.execute(
        "SELECT 판, 상태, 본문 FROM criteria WHERE 공고ID=? AND 범위=? ORDER BY 판 DESC LIMIT 1",
        (공고ID, 범위),
    ).fetchone()


def _store(conn, row, c: Criteria) -> Criteria:
    if row is None:
        saved = c.model_copy(update={"판": 1, "상태": "초안"})
        _insert(conn, saved)
    elif row["상태"] == "확정":
        saved = c.model_copy(update={"판": row["판"] + 1, "상태": "초안", "확정자": "", "확정일": ""})
        _insert(conn, saved)
    else:
        saved = c.model_copy(update={"판": row["판"], "상태": "초안"})
        _update(conn, saved)
    _reserve(conn, saved)
    return saved


def _number_value(번호: str) -> int:
    if not NUMBER_PATTERN.fullmatch(번호):
        raise ValueError(f"요구 문장 번호 형식이 틀렸다(R01, R100 형식): {번호!r}")
    return int(번호[1:])


def _format_number(n: int) -> str:
    return f"R{n:02d}"


def _highest_in(reqs: list[Requirement]) -> int:
    return max((_number_value(r.번호) for r in reqs), default=0)


def _highest_used(conn, 공고ID, 범위) -> int:
    reserved = conn.execute(
        "SELECT 최고번호 FROM criteria_numbers WHERE 공고ID=? AND 범위=?", (공고ID, 범위),
    ).fetchone()
    rows = conn.execute("SELECT 본문 FROM criteria WHERE 공고ID=? AND 범위=?", (공고ID, 범위)).fetchall()
    stored = max((_highest_in(Criteria.model_validate_json(r["본문"]).요구) for r in rows), default=0)
    return max(stored, reserved["최고번호"] if reserved else 0)


def _reserve(conn, c: Criteria):
    highest = max(_highest_used(conn, c.공고ID, c.범위), _highest_in(c.요구))
    conn.execute(
        "INSERT INTO criteria_numbers (공고ID, 범위, 최고번호) VALUES (?,?,?) "
        "ON CONFLICT(공고ID, 범위) DO UPDATE SET 최고번호=excluded.최고번호",
        (c.공고ID, c.범위, highest),
    )


def _number_new_rows(previous: list[Requirement], incoming: list[Requirement], highest_used: int) -> list[Requirement]:
    old = {r.번호 for r in previous}
    fresh = {r.번호 for r in incoming if r.번호 not in old and _number_value(r.번호) > highest_used}
    next_number = max([highest_used, *(_number_value(n) for n in fresh)])
    numbered = []
    for r in incoming:
        if r.번호 in old or r.번호 in fresh:
            numbered.append(r)
        else:
            next_number += 1
            numbered.append(r.model_copy(update={"번호": _format_number(next_number)}))
    return numbered


def _check_numbers(previous: list[Requirement], incoming: list[Requirement]):
    numbers = [r.번호 for r in incoming]
    for n in numbers:
        _number_value(n)
    duplicated = sorted({n for n in numbers if numbers.count(n) > 1})
    if duplicated:
        raise ValueError("요구 문장 번호가 겹친다: " + ", ".join(duplicated))
    old = [r.번호 for r in previous]
    missing = [n for n in old if n not in numbers]
    if missing:
        raise ValueError("이전 판의 요구 문장 번호가 빠졌다(지우려면 삭제 표시): " + ", ".join(missing))
    if [n for n in numbers if n in old] != old:
        raise ValueError("이전 요구 문장 번호의 순서가 바뀌었다")


def _is_date(text: str) -> bool:
    if not DATE_PATTERN.fullmatch(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _insert(conn, c: Criteria):
    conn.execute(
        "INSERT INTO criteria (공고ID, 범위, 판, 상태, 본문, 저장시각) VALUES (?,?,?,?,?,?)",
        (c.공고ID, c.범위, c.판, c.상태, c.model_dump_json(), _now()),
    )


def _update(conn, c: Criteria):
    conn.execute(
        "UPDATE criteria SET 상태=?, 본문=?, 저장시각=? WHERE 공고ID=? AND 범위=? AND 판=?",
        (c.상태, c.model_dump_json(), _now(), c.공고ID, c.범위, c.판),
    )


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
