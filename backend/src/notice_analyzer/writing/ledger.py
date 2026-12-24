import re

from .model import ID_PREFIX, LedgerRow

OPEN_STATUSES = ("AI 추출 · 미확인", "충돌")


def next_id(종류: str, highest: int) -> str:
    return f"{ID_PREFIX[종류]}-{highest + 1:02d}"


def id_number(row_id: str) -> int:
    return int(row_id.split("-")[1])


def _key(name: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", name.lower())


def add_extracted(rows: list[LedgerRow], new: list[LedgerRow]) -> list[LedgerRow]:
    merged = list(rows)
    for incoming in new:
        clash = any(r.종류 == incoming.종류 and _key(r.이름) == _key(incoming.이름) and r.값.strip() != incoming.값.strip()
                    for r in merged)
        merged.append(incoming.model_copy(update={"상태": "충돌"}) if clash else incoming)
    return merged


def confirm(row: LedgerRow, 확인자: str, 오늘: str) -> LedgerRow:
    if not row.출처.strip():
        raise ValueError(f"{row.id}: 출처가 없어 확인할 수 없다")
    if not 확인자.strip():
        raise ValueError("확인한 사람 이름이 비어 있다")
    return row.model_copy(update={"상태": "확인됨", "확인자": 확인자.strip(), "확인일": 오늘})


def ledger_exit_failures(rows: list[LedgerRow]) -> list[str]:
    failures = []
    unconfirmed = [r.id for r in rows if r.상태 == "AI 추출 · 미확인"]
    if unconfirmed:
        failures.append("미확인 줄: " + ", ".join(unconfirmed))
    conflicts = [r.id for r in rows if r.상태 == "충돌"]
    if conflicts:
        failures.append("충돌 줄: " + ", ".join(conflicts))
    unsourced = [r.id for r in rows if r.상태 == "확인됨" and not r.출처.strip()]
    if unsourced:
        failures.append("출처 없는 확인 줄: " + ", ".join(unsourced))
    if not any(r.종류 == "계획" and r.구분 == "실행" for r in rows):
        failures.append("사업 구상(계획 · 실행) 줄이 없다")
    return failures
