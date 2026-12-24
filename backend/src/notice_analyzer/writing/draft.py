from ..criteria.model import Criteria
from ..evidence.model import CaseCard, ProductCard, mask
from .checks import PlanRow, check_citations, mark_unsupported
from .model import LedgerRow, Section, SectionDraft
from .scope import scope_paragraph

NL = "\n"
SCOPE_ITEM = "S2"
DEFAULT_REASON = "사업 구상에 해당 실행 항목이 없어 이번 범위에서 뺀다"
SYSTEM = "너는 정부 지원사업 계획서의 한 장을 쓰는 작성자다. 양식 문체(◦ 큰 항목, - 세부 항목, 개조식 명사형 끝맺음)로 쓴다."
CLASSIFY_SYSTEM = "너는 사업계획서 작성자다. 요구 문장마다 사업 구상 줄 중 답이 되는 것을 고른다. JSON 객체 하나로만 답한다."
SCOPE_RULE = "5-1 구축 범위(포함 · 제외) 문단은 이미 주어졌다. 다시 쓰지 않는다. 제외된 요구는 다시 다루지 않는다."
SECTION_RULE = "5-1 필수 요소 순서로 쓴다. 제외된 요구는 다시 다루지 않는다."
RULES = """규칙(꼭 지킨다):
5-1 배정 요구 문장에 답하는 문장 끝에 (R번호)를 단다.
5-1a 실행 항목 · 기관 역할 · 일정 · 산출물 · 인프라 · 시스템 이름은 사업 구상(C-) 줄에 있는 것만 쓰고, 그 줄의 [근거 C-xx]를 단다. 실행 항목마다 끝에 (수행기관)을 장부 값 그대로 단다. 장부에 수행기관이 비어 있으면 (NEEDS DATA)라고 쓴다. 장부에 연차가 "전체"이거나 비어 있으면 연차 아래에 두지 않는다. 목표값은 "목표"라고 밝히고 [근거 T-xx]를 단다. 현황값은 [근거 B-xx]를 단다. 사업 구상 줄이 없으면 실행 항목을 쓰지 않고 NEEDS DATA 라고 쓴다.
5-1b 고객 공정 · 설비 · 지표 이름은 장부의 원문 용어 그대로 쓴다. 공고 말로 바꾸지 않는다.
5-1c 서술 문단과 표 하나를 기본 틀로 한다. 같은 문장 틀을 잇달아 되풀이하지 않는다.
5-2 숫자가 있는 문장에는 [근거 id]를 단다. 근거 번호를 단 문장의 숫자와 영문 이름(시스템 · 장비 · 기술 이름)은 그 근거 줄에 있는 것만 쓴다. 근거가 없으면 숫자 대신 NEEDS DATA 라고 쓴다.
5-4 실행 항목마다 어떤 고객 문제를 푸는지 문장으로 쓴다(예: "~ 문제를 줄이기 위해"). 맞는 문제가 없으면 쓰지 않는다.
5-5 같은 단계 이름을 기능 · 일정 · 산출물에 똑같이 쓴다.
5-6 과장어, 같은 문구 반복, 사업 구상에 없는 인력 감축 표현을 쓰지 않는다.
5-8 요구 문장과 무관한 문장으로 분량을 채우지 않는다.
5-9 제품은 근거 카드의 대표 이름만 쓰고, 효과 수치는 사례 카드에서 가져와 [근거 카드 id]를 단다."""
LEDGER_FIELDS = ("이름", "값", "단위", "뜻", "수행기관", "연차", "원문")


def usable_rows(ledger: list[LedgerRow]) -> list[LedgerRow]:
    return [r for r in ledger if r.상태 != "충돌"]


def plan_rows(ledger: list[LedgerRow]) -> list[PlanRow]:
    return [PlanRow(r.id, r.구분, r.이름, r.수행기관, r.연차) for r in usable_rows(ledger) if r.종류 == "계획"]


def ledger_sources(ledger: list[LedgerRow]) -> dict[str, str]:
    return {r.id: " ".join(getattr(r, f) for f in LEDGER_FIELDS) for r in usable_rows(ledger)}


def card_sources(cases: list[CaseCard], products: list[ProductCard]) -> dict[str, str]:
    sources = {c.id: " ".join([mask(c.주장, c), mask(c.효과수치, c), c.규모, c.출처]) for c in cases}
    sources |= {p.id: " ".join([p.대표이름, p.한줄설명, p.제품수치, *p.다른이름]) for p in products}
    return sources


def classify(model, reqs: dict[str, str], ledger: list[LedgerRow]) -> dict[str, str]:
    plan = plan_rows(ledger)
    if not plan:
        return {rid: DEFAULT_REASON for rid in reqs}
    plan_ids = {r.id for r in plan}
    reply = model.ask_json(CLASSIFY_SYSTEM, (
        "요구 문장마다 답이 되는 사업 구상 id 를 고르고, 없으면 빈 목록과 제외 이유 한 문장(사업 구상에 무엇이 없어서 이번 범위에서 빼는지)을 써라.\n"
        '형식: {"R01":{"ids":["C-01"],"reason":""}, ...}\n\n요구 문장:\n'
        + NL.join(f"{k} {v}" for k, v in reqs.items())
        + "\n\n사업 구상:\n" + NL.join(f"{r.id} | {r.type} | {r.text} | {r.org} | {r.year}" for r in plan)
    ))
    excluded = {}
    for rid in reqs:
        entry = reply.get(rid) or {}
        if not [i for i in entry.get("ids", []) if i in plan_ids]:
            excluded[rid] = entry.get("reason") or DEFAULT_REASON
    return excluded


def _exclusion_block(excluded: dict[str, str]) -> str:
    if not excluded:
        return ""
    return NL.join(["◦ 이번 범위에서 다루지 않는 요구", "- 제외", *[f"  - {reason} ({rid})" for rid, reason in excluded.items()]])


def _rows_text(ledger: list[LedgerRow], kind: str) -> str:
    rows = [r for r in usable_rows(ledger) if r.종류 == kind]
    return NL.join(f"{r.id} | {r.구분} | " + " | ".join(getattr(r, f) for f in LEDGER_FIELDS[:-1]) for r in rows) or "(없음)"


def _layers(c: Criteria, code: str) -> str:
    item = next((i for i in c.항목 if i.코드 == code), None)
    if item is None:
        return "(없음)"
    return NL.join(f"{name}: {text}" for name, text in (("①층", item.층1), ("②층", item.층2), ("③층", item.층3)) if text.strip())


def write_section(model, section: Section, criteria: Criteria, ledger: list[LedgerRow], cards: dict[str, str],
                  now: str) -> SectionDraft:
    reqs = {r.번호: r.문장 for r in criteria.요구 if r.번호 in section.요구 and not r.삭제}
    excluded = classify(model, reqs, ledger) if reqs else {}
    is_scope = section.주S == SCOPE_ITEM
    head = scope_paragraph(plan_rows(ledger), excluded) if is_scope else _exclusion_block(excluded)
    parts = [
        f"장 제목: {section.제목}",
        RULES + NL + (SCOPE_RULE if is_scope else SECTION_RULE),
        "필수 요소(이 순서로):" + NL + NL.join(f"- {e}" for e in section.필수요소),
        ("이미 쓴 문단:" + NL + head) if head else "",
        "배정 요구 문장:" + NL + (NL.join(f"{k} {v}" for k, v in reqs.items() if k not in excluded) or "(없음)"),
        "세부 기준표 층 기준(이 장이 맞춰야 할 것):" + NL + _layers(criteria, section.주S),
        "사업 구상(계획 빈칸):" + NL + _rows_text(ledger, "계획"),
        "고객 현황(현황 빈칸, 구분 문제 = 고객 문제):" + NL + _rows_text(ledger, "현황"),
        "목표(담당자 확정):" + NL + _rows_text(ledger, "목표"),
        "고정 근거 카드:" + NL + (NL.join(f"{cid} | {text}" for cid, text in cards.items()) or "(없음)"),
        ("이미 쓴 문단 다음부터 " if head else "") + "이 장의 본문만 써라.",
    ]
    body = model.ask(SYSTEM, (NL + NL).join(p for p in parts if p))
    text = head + NL + NL + body if head else body
    sources = ledger_sources(ledger) | cards
    marked = mark_unsupported(text, check_citations(text, sources))
    return SectionDraft(섹션=section.번호, 본문=marked, 생성시각=now, 제외=excluded)
