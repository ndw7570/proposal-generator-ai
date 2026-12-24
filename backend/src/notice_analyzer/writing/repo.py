import json
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel

from .ledger import add_extracted, id_number, next_id
from .model import LedgerRow, Preview, SectionDraft, Toc

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS tocs (공고ID TEXT, 범위 TEXT, body TEXT NOT NULL, PRIMARY KEY (공고ID, 범위))",
    "CREATE TABLE IF NOT EXISTS ledger_rows (공고ID TEXT, 범위 TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY (공고ID, 범위, id))",
    "CREATE TABLE IF NOT EXISTS ledger_counters (공고ID TEXT, 범위 TEXT, 종류 TEXT, 최대 INTEGER NOT NULL,"
    " PRIMARY KEY (공고ID, 범위, 종류))",
    "CREATE TABLE IF NOT EXISTS drafts (공고ID TEXT, 범위 TEXT, 섹션 TEXT, body TEXT NOT NULL, PRIMARY KEY (공고ID, 범위, 섹션))",
    "CREATE TABLE IF NOT EXISTS sources (공고ID TEXT, 범위 TEXT, 이름 TEXT, 종류 TEXT, text TEXT NOT NULL,"
    " PRIMARY KEY (공고ID, 범위, 이름, 종류))",
    "CREATE TABLE IF NOT EXISTS previews (공고ID TEXT, 범위 TEXT, body TEXT NOT NULL, PRIMARY KEY (공고ID, 범위))",
]
FIXED_ROW_FIELDS = {"id", "종류"}


def _dump(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False)


class WritingRepo:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            for statement in SCHEMA:
                conn.execute(statement)
            conn.commit()

    def _connect(self):
        return closing(sqlite3.connect(self.path))

    def toc(self, nid: str, scope: str) -> Toc | None:
        with self._connect() as conn:
            found = conn.execute("SELECT body FROM tocs WHERE 공고ID=? AND 범위=?", (nid, scope)).fetchone()
        return Toc.model_validate_json(found[0]) if found else None

    def save_toc(self, toc: Toc) -> Toc:
        reopened = toc.model_copy(update={"상태": "초안", "확정자": "", "확정일": ""})
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO tocs VALUES (?,?,?)", (toc.공고ID, toc.범위, _dump(reopened)))
            _flag_drafts(conn, toc.공고ID, toc.범위)
            conn.commit()
        return reopened

    def confirm_toc(self, nid: str, scope: str, 확정자: str, 확정일: str) -> Toc:
        current = self.toc(nid, scope)
        if current is None:
            raise LookupError("저장된 목차가 없다")
        confirmed = current.model_copy(update={"상태": "확정", "확정자": 확정자, "확정일": 확정일})
        with self._connect() as conn:
            conn.execute("UPDATE tocs SET body=? WHERE 공고ID=? AND 범위=?", (_dump(confirmed), nid, scope))
            conn.commit()
        return confirmed

    def rows(self, nid: str, scope: str) -> list[LedgerRow]:
        with self._connect() as conn:
            found = conn.execute("SELECT body FROM ledger_rows WHERE 공고ID=? AND 범위=? ORDER BY rowid", (nid, scope)).fetchall()
        return [LedgerRow.model_validate_json(b) for (b,) in found]

    def add_rows(self, nid: str, scope: str, new: list[LedgerRow]) -> list[LedgerRow]:
        existing = self.rows(nid, scope)
        with self._connect() as conn:
            numbered = []
            for r in new:
                highest = _highest(conn, nid, scope, r.종류)
                row_id = next_id(r.종류, highest)
                conn.execute("INSERT OR REPLACE INTO ledger_counters VALUES (?,?,?,?)", (nid, scope, r.종류, id_number(row_id)))
                numbered.append(r.model_copy(update={"id": row_id}))
            merged = add_extracted(existing, numbered)[len(existing):]
            for r in merged:
                conn.execute("INSERT INTO ledger_rows VALUES (?,?,?,?)", (nid, scope, r.id, _dump(r)))
            _flag_drafts(conn, nid, scope)
            conn.commit()
        return merged

    def update_row(self, nid: str, scope: str, row_id: str, changes: dict) -> LedgerRow:
        blocked = FIXED_ROW_FIELDS & set(changes)
        if blocked:
            raise ValueError("바꿀 수 없는 칸: " + ", ".join(sorted(blocked)))
        current = next((r for r in self.rows(nid, scope) if r.id == row_id), None)
        if current is None:
            raise LookupError(f"장부 줄이 없다: {row_id}")
        updated = LedgerRow.model_validate({**current.model_dump(), **changes})
        with self._connect() as conn:
            conn.execute("UPDATE ledger_rows SET body=? WHERE 공고ID=? AND 범위=? AND id=?", (_dump(updated), nid, scope, row_id))
            _flag_drafts(conn, nid, scope)
            conn.commit()
        return updated

    def delete_row(self, nid: str, scope: str, row_id: str) -> None:
        with self._connect() as conn:
            deleted = conn.execute("DELETE FROM ledger_rows WHERE 공고ID=? AND 범위=? AND id=?", (nid, scope, row_id)).rowcount
            if not deleted:
                raise LookupError(f"장부 줄이 없다: {row_id}")
            _flag_drafts(conn, nid, scope)
            conn.commit()

    def draft(self, nid: str, scope: str, section: str) -> SectionDraft | None:
        with self._connect() as conn:
            found = conn.execute("SELECT body FROM drafts WHERE 공고ID=? AND 범위=? AND 섹션=?", (nid, scope, section)).fetchone()
        return SectionDraft.model_validate_json(found[0]) if found else None

    def drafts(self, nid: str, scope: str) -> list[SectionDraft]:
        with self._connect() as conn:
            found = conn.execute("SELECT body FROM drafts WHERE 공고ID=? AND 범위=?", (nid, scope)).fetchall()
        return [SectionDraft.model_validate_json(b) for (b,) in found]

    def save_draft(self, nid: str, scope: str, draft: SectionDraft) -> SectionDraft:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO drafts VALUES (?,?,?,?)", (nid, scope, draft.섹션, _dump(draft)))
            conn.commit()
        return draft

    def add_source(self, nid: str, scope: str, 이름: str, 종류: str, text: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?)", (nid, scope, 이름, 종류, text))
            conn.commit()

    def preview(self, nid: str, scope: str) -> Preview | None:
        with self._connect() as conn:
            found = conn.execute("SELECT body FROM previews WHERE 공고ID=? AND 범위=?", (nid, scope)).fetchone()
        return Preview.model_validate_json(found[0]) if found else None

    def save_preview(self, nid: str, scope: str, preview: Preview) -> Preview:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO previews VALUES (?,?,?)", (nid, scope, _dump(preview)))
            conn.commit()
        return preview


def _highest(conn, nid: str, scope: str, kind: str) -> int:
    found = conn.execute("SELECT 최대 FROM ledger_counters WHERE 공고ID=? AND 범위=? AND 종류=?", (nid, scope, kind)).fetchone()
    return found[0] if found else 0


def _flag_drafts(conn, nid: str, scope: str) -> None:
    for section, body in conn.execute("SELECT 섹션, body FROM drafts WHERE 공고ID=? AND 범위=?", (nid, scope)).fetchall():
        flagged = SectionDraft.model_validate_json(body).model_copy(update={"다시확인": True})
        conn.execute("UPDATE drafts SET body=? WHERE 공고ID=? AND 범위=? AND 섹션=?", (_dump(flagged), nid, scope, section))
