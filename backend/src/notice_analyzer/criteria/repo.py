import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .model import Criteria, exit_failures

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


class ConfirmBlocked(Exception):
    def __init__(self, failures: list[str]):
        super().__init__("; ".join(failures))
        self.failures = failures


class CriteriaRepo:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(SCHEMA)

    def _connect(self):
        return closing(_Connection(self.db_path))

    def save(self, c: Criteria) -> Criteria:
        with self._connect() as conn:
            row = _latest_row(conn, c.공고ID, c.범위)
            if row is None:
                saved = c.model_copy(update={"판": 1, "상태": "초안"})
                _insert(conn, saved)
            elif row["상태"] == "확정":
                saved = c.model_copy(update={"판": row["판"] + 1, "상태": "초안", "확정자": "", "확정일": ""})
                _insert(conn, saved)
            else:
                saved = c.model_copy(update={"판": row["판"], "상태": "초안"})
                _update(conn, saved)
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

    def confirm(self, 공고ID: str, 범위: str, 확정자: str, 확정일: str) -> Criteria:
        with self._connect() as conn:
            row = _latest_row(conn, 공고ID, 범위)
            if row is None:
                raise LookupError(f"저장된 기준이 없다: {공고ID} / {범위}")
            current = Criteria.model_validate_json(row["본문"])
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
