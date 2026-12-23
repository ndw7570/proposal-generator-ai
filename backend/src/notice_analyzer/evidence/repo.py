import json
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel

from ..criteria.model import Requirement
from .model import CaseCard, ProductCard

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS projects (공고ID TEXT, 범위 TEXT, body TEXT NOT NULL, PRIMARY KEY (공고ID, 범위))",
    "CREATE TABLE IF NOT EXISTS requirement_settings (공고ID TEXT, 범위 TEXT, R TEXT, body TEXT NOT NULL,"
    " PRIMARY KEY (공고ID, 범위, R))",
    "CREATE TABLE IF NOT EXISTS pins (공고ID TEXT, 범위 TEXT, R TEXT, card_id TEXT, 가리기 INTEGER NOT NULL,"
    " PRIMARY KEY (공고ID, 범위, R, card_id))",
]
PRODUCT_ITEMS = {"S2", "S4"}
EVIDENCE_ITEMS = {"S5"}


class Project(BaseModel):
    고객: str = ""
    산업: str = ""
    공정: list[str] = []


class RequirementSetting(BaseModel):
    근거없음: bool = False
    문제유형: list[str] = []


class Pin(BaseModel):
    R: str
    card_id: str
    가리기: bool


class EvidenceRepo:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            for statement in SCHEMA:
                conn.execute(statement)
            conn.commit()

    def _connect(self):
        return closing(sqlite3.connect(self.path))

    def upsert_cards(self, cases: list[CaseCard], products: list[ProductCard]) -> None:
        rows = [(c.id, "case", c.model_dump_json()) for c in cases] + [(p.id, "product", p.model_dump_json()) for p in products]
        with self._connect() as conn:
            conn.executemany("INSERT OR REPLACE INTO cards (id, kind, body) VALUES (?,?,?)", rows)
            conn.commit()

    def _bodies(self, kind: str) -> list[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute("SELECT body FROM cards WHERE kind=? ORDER BY id", (kind,))]

    def cases(self) -> list[CaseCard]:
        return [CaseCard.model_validate_json(b) for b in self._bodies("case")]

    def products(self) -> list[ProductCard]:
        return [ProductCard.model_validate_json(b) for b in self._bodies("product")]

    def _card_row(self, card_id: str):
        with self._connect() as conn:
            return conn.execute("SELECT kind, body FROM cards WHERE id=?", (card_id,)).fetchone()

    def case(self, card_id: str) -> CaseCard:
        row = self._card_row(card_id)
        if row is None or row[0] != "case":
            raise LookupError(f"실적·사례 카드가 없다: {card_id}")
        return CaseCard.model_validate_json(row[1])

    def project(self, 공고ID: str, 범위: str) -> Project:
        with self._connect() as conn:
            row = conn.execute("SELECT body FROM projects WHERE 공고ID=? AND 범위=?", (공고ID, 범위)).fetchone()
        return Project.model_validate_json(row[0]) if row else Project()

    def set_project(self, 공고ID: str, 범위: str, project: Project) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO projects VALUES (?,?,?)", (공고ID, 범위, project.model_dump_json()))
            conn.commit()

    def requirement(self, 공고ID: str, 범위: str, R: str) -> RequirementSetting:
        with self._connect() as conn:
            row = conn.execute("SELECT body FROM requirement_settings WHERE 공고ID=? AND 범위=? AND R=?",
                               (공고ID, 범위, R)).fetchone()
        return RequirementSetting.model_validate_json(row[0]) if row else RequirementSetting()

    def set_requirement(self, 공고ID: str, 범위: str, R: str, 근거없음: bool, 문제유형: list[str]) -> None:
        if 근거없음 and any(p.R == R for p in self.pins(공고ID, 범위)):
            raise ValueError(f"{R} 에 고정한 카드가 있어 「근거 없음」으로 표시할 수 없다")
        body = RequirementSetting(근거없음=근거없음, 문제유형=문제유형).model_dump_json()
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO requirement_settings VALUES (?,?,?,?)", (공고ID, 범위, R, body))
            conn.commit()

    def pin(self, 공고ID: str, 범위: str, R: str, card_id: str) -> None:
        row = self._card_row(card_id)
        if row is None:
            raise LookupError(f"근거 카드가 없다: {card_id}")
        if self.requirement(공고ID, 범위, R).근거없음:
            raise ValueError(f"{R} 은 「근거 없음」으로 표시돼 있다. 먼저 표시를 푼다")
        masked = row[0] == "case" and CaseCard.model_validate_json(row[1]).실명허락 != "예"
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO pins VALUES (?,?,?,?,?)", (공고ID, 범위, R, card_id, int(masked)))
            conn.commit()

    def unpin(self, 공고ID: str, 범위: str, R: str, card_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM pins WHERE 공고ID=? AND 범위=? AND R=? AND card_id=?", (공고ID, 범위, R, card_id))
            conn.commit()

    def pins(self, 공고ID: str, 범위: str) -> list[Pin]:
        with self._connect() as conn:
            rows = conn.execute("SELECT R, card_id, 가리기 FROM pins WHERE 공고ID=? AND 범위=? ORDER BY R, card_id",
                                (공고ID, 범위)).fetchall()
        return [Pin(R=r, card_id=c, 가리기=bool(m)) for r, c, m in rows]


def exit_failures(repo: EvidenceRepo, 공고ID: str, 범위: str, requirements: list[Requirement]) -> list[str]:
    pins = repo.pins(공고ID, 범위)
    product_ids = {p.id for p in repo.products()}
    cases = {c.id: c for c in repo.cases()}
    failures = []
    for req in (r for r in requirements if not r.삭제):
        pinned = [p.card_id for p in pins if p.R == req.번호]
        none = repo.requirement(공고ID, 범위, req.번호).근거없음
        if req.담당 in PRODUCT_ITEMS and not none and not any(c in product_ids for c in pinned):
            failures.append(f"{req.번호}({req.담당}): 제품 카드를 고정하거나 「근거 없음」으로 표시하세요")
        if req.담당 in EVIDENCE_ITEMS and not none and not pinned:
            failures.append(f"{req.번호}({req.담당}): 근거를 고정하거나 「근거 없음」으로 표시하세요")
    for p in pins:
        card = cases.get(p.card_id)
        if card and card.실명허락 != "예" and not p.가리기:
            failures.append(f"{p.R}: {p.card_id} 고객 이름 가리기가 꺼져 있습니다(실명 허락이 「예」가 아님)")
    return failures
