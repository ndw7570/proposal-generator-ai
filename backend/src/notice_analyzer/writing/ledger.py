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


def conflicting(rows: list[LedgerRow], row: LedgerRow) -> bool:
    return any(r.id != row.id and r.종류 == row.종류 and _key(r.이름) == _key(row.이름) and r.값.strip() != row.값.strip()
               for r in rows)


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


LEDGER_SYSTEM = "너는 자료에서 사업계획서 빈칸 값을 뽑는다. 자료에 그대로 있는 것만 뽑는다. 지어내지 않는다. JSON 객체 하나로만 답한다."
CHUNK_CHARS = 8000
CURRENT_PROMPT = (
    "아래는 고객 자료다. 고객의 지금 현황 숫자와 고객 공정 문제만 뽑아라. 목표 · 계획 값은 뽑지 않는다.\n"
    "숫자마다 뜻(기준값 / 증가분 / 기타)과 단위를 원문 그대로 남기고, 공정 · 설비 · 지표 이름은 원문 용어 그대로 쓴다.\n"
    '형식: {"values":[{"name":"원문 용어로 쓴 빈칸 이름","value":"값","unit":"원문 단위","meaning":"기준값|증가분|기타","quote":"원문 한 줄"}],'
    '"problems":[{"text":"원문 용어로 쓴 문제 한 문장","quote":"원문 한 줄"}]}\n\n'
)
PLAN_PROMPT = (
    "아래는 우리 컨소시엄의 사업 구상이다. 계획 빈칸을 뽑아라: 실행 항목(무엇을 구축 · 개발하나), 수행기관, 연차, "
    "산출물, 인프라 · 장비, 제외 범위. 자료에 없는 실행 항목을 만들지 않는다. 용어는 원문 그대로 쓴다.\n"
    '형식: {"items":[{"type":"실행|산출물|인프라|제외","text":"원문 용어로 쓴 내용","org":"수행기관(없으면 빈 문자열)",'
    '"year":"1년차|2년차|전체","quote":"원문 한 줄"}]}\n\n'
)


def _chunks(text: str):
    for start in range(0, len(text), CHUNK_CHARS):
        yield text[start: start + CHUNK_CHARS]


def _text(item: dict, key: str) -> str:
    return str(item.get(key) or "").strip()


def extract_current(model, text: str, source_name: str) -> list[LedgerRow]:
    rows = []
    for chunk in _chunks(text):
        reply = model.ask_json(LEDGER_SYSTEM, CURRENT_PROMPT + chunk)
        rows += [LedgerRow(종류="현황", 구분="값", 이름=_text(v, "name"), 값=_text(v, "value"), 단위=_text(v, "unit"),
                           뜻=_text(v, "meaning"), 원문=_text(v, "quote"), 출처=source_name)
                 for v in reply.get("values", []) if _text(v, "name")]
        rows += [LedgerRow(종류="현황", 구분="문제", 이름=_text(p, "text"), 원문=_text(p, "quote"), 출처=source_name)
                 for p in reply.get("problems", []) if _text(p, "text")]
    return rows


def extract_plan(model, text: str, source_name: str) -> list[LedgerRow]:
    rows = []
    for chunk in _chunks(text):
        reply = model.ask_json(LEDGER_SYSTEM, PLAN_PROMPT + chunk)
        rows += [LedgerRow(종류="계획", 구분=_text(i, "type") or "실행", 이름=_text(i, "text"), 수행기관=_text(i, "org"),
                           연차=_text(i, "year"), 원문=_text(i, "quote"), 출처=source_name)
                 for i in reply.get("items", []) if _text(i, "text")]
    return rows
