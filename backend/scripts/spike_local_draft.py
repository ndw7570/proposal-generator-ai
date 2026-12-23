"""[스파이크] 로컬 모델로 대상 계획서 한 장을 2~5단계 규칙대로 다시 쓰고 원본과 견준다(사람이 실행).

고객 원문(기밀 S)이 들어간 결과는 git 밖 data/spike/<시각>/ 에만 쓰고, 화면에는 수치만 찍는다.
모델은 .env 의 LLM_BASE_URL(로컬 Ollama)만 쓴다. 로컬 주소가 아니면 멈춘다.

사용: python -I scripts/spike_local_draft.py <원문 txt> <기준표 md> [이전 ledger.json]

3차(2026-12-23): 범위 문단은 코드가 만들고(writing.scope), 생성 뒤 writing.checks 로 대조한다.
계획 빈칸 중 동사 없는 실행 줄은 사람 확인(3-5) 대신 버린다. 판정은 사람이 원문 대조로 한다.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import httpx

from notice_analyzer.config import Settings
from notice_analyzer.llm import parse_json_reply
from notice_analyzer.writing.checks import (
    ACTION, PlanRow, check_citations, check_internal_marks, check_plan_lines, check_tech_table,
    mark_unsupported, parse_check_table, strip_internal_marks,
)
from notice_analyzer.writing.scope import scope_paragraph

TARGET_LINES = (467, 557)
CUSTOMER_LINES = (23, 466)
PLAN_LINES = [(467, 696), (1280, 1490)]
TARGET_VALUE_LINES = (1491, 1525)
TECH_TABLE_LINES = (469, 475)
SECTION_TITLE = "Ⅱ-1 AI 응용제품 신속 상용화 계획 - 구현 범위 · 연차별 방안"
ASSIGNED = ["R06", "R09", "R10", "R22", "R23", "R24", "R26", "R27", "R28", "R29", "R30", "R31", "R32"]
CHUNK_CHARS = 8000
HYPE_WORDS = ["극대화", "근본적", "보장", "업계 최고", "획기적", "혁신적인", "완벽", "최초", "최고 수준"]
PRIVATE_HOST = re.compile(r"//(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|localhost|127\.)")


class LocalModel:
    def __init__(self, settings: Settings):
        if not PRIVATE_HOST.search(settings.llm_base_url):
            raise SystemExit("LLM_BASE_URL 이 사내 · 로컬 주소가 아니다. 고객 자료는 로컬 모델로만 보낸다")
        self.url = re.sub(r"/v1/?$", "", settings.llm_base_url.rstrip("/")) + "/api/chat"
        self.model = settings.llm_model
        self.http = httpx.Client(timeout=1800)

    def ask(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 32768, "num_predict": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        r = self.http.post(self.url, json=body)
        r.raise_for_status()
        reply = r.json()["message"]["content"] or ""
        if not reply.strip():
            raise RuntimeError("로컬 모델이 빈 답을 줬다")
        return reply

    def ask_json(self, system: str, user: str) -> dict:
        last = None
        for _ in range(2):
            try:
                return parse_json_reply(self.ask(system, user))
            except ValueError as e:
                last = e
        raise RuntimeError(f"JSON 답을 두 번 못 받았다: {last}")


def lines(path: Path, span: tuple[int, int]) -> str:
    all_lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(all_lines[span[0] - 1: span[1]])


def requirement_rows(criteria_md: str) -> dict[str, str]:
    rows = {}
    for m in re.finditer(r"^\| (R\d{2}) \| (.+?) \| (.+?) \| (S\d) \|", criteria_md, re.M):
        rows[m.group(1)] = m.group(2)
    missing = [r for r in ASSIGNED if r not in rows]
    if missing:
        raise SystemExit(f"기준표에 배정 요구 문장이 없다: {missing}")
    return {r: rows[r] for r in ASSIGNED}


def layer_conditions(criteria_md: str) -> str:
    layers = criteria_md.split("## 5.", 1)[-1]
    found = [l for l in layers.splitlines() if l.startswith("| S2 실행") or l.startswith("| S4 AI")]
    if len(found) != 2:
        raise SystemExit("기준표에서 S2 · S4 층 기준 줄을 못 찾았다")
    return "\n".join(found)


LEDGER_SYSTEM = "너는 자료에서 사업계획서 빈칸 값을 뽑는다. 자료에 그대로 있는 것만 뽑는다. 지어내지 않는다. JSON 객체 하나로만 답한다."
NL = "\n"


def _chunks(text: str):
    for start in range(0, len(text), CHUNK_CHARS):
        yield text[start: start + CHUNK_CHARS]


def _extract_current(model: LocalModel, text: str) -> list[dict]:
    rows: list[dict] = []
    for chunk in _chunks(text):
        reply = model.ask_json(LEDGER_SYSTEM, (
            "아래는 고객 자료다. 고객의 지금 현황 숫자와 고객 공정 문제만 뽑아라. 목표 · 계획 값은 뽑지 않는다.\n"
            "숫자마다 뜻(기준값 / 증가분 / 기타)과 단위를 원문 그대로 남기고, 공정 · 설비 · 지표 이름은 원문 용어 그대로 쓴다.\n"
            '형식: {"values":[{"name":"원문 용어로 쓴 빈칸 이름","value":"값","unit":"원문 단위","meaning":"기준값|증가분|기타","quote":"원문 한 줄"}],'
            '"problems":[{"text":"원문 용어로 쓴 문제 한 문장","quote":"원문 한 줄"}]}\n\n' + chunk
        ))
        rows.extend({"kind": "현황", **v} for v in reply.get("values", []))
        rows.extend({"kind": "문제", **v} for v in reply.get("problems", []))
    return rows


def _extract_plan(model: LocalModel, text: str) -> list[dict]:
    rows: list[dict] = []
    for chunk in _chunks(text):
        reply = model.ask_json(LEDGER_SYSTEM, (
            "아래는 우리 컨소시엄의 사업 구상이다. 계획 빈칸을 뽑아라: 실행 항목(무엇을 구축 · 개발하나), 수행기관, 연차, "
            "산출물, 인프라 · 장비, 제외 범위. 자료에 없는 실행 항목을 만들지 않는다. 용어는 원문 그대로 쓴다.\n"
            '형식: {"items":[{"type":"실행|산출물|인프라|제외","text":"원문 용어로 쓴 내용","org":"수행기관(없으면 빈 문자열)",'
            '"year":"1년차|2년차|전체","quote":"원문 한 줄"}]}\n\n' + chunk
        ))
        rows.extend({"kind": "계획", **v} for v in reply.get("items", []))
    return rows


def _extract_targets(model: LocalModel, text: str) -> list[dict]:
    reply = model.ask_json(LEDGER_SYSTEM, (
        "아래는 담당자가 정한 성과지표 표다. 지표마다 이름, 단위, 기준값, 목표값, 연차를 원문 그대로 뽑아라.\n"
        '형식: {"targets":[{"name":"지표 이름","unit":"단위","baseline":"기준값(없으면 빈 문자열)","target":"목표값","year":"연차","quote":"원문 한 줄"}]}\n\n' + text
    ))
    return [{"kind": "목표", **v} for v in reply.get("targets", [])]


def build_ledger(model: LocalModel, source: Path) -> list[dict]:
    rows = _extract_current(model, lines(source, CUSTOMER_LINES))
    rows += _extract_plan(model, NL.join(lines(source, span) for span in PLAN_LINES))
    rows += _extract_targets(model, lines(source, TARGET_VALUE_LINES))
    counters: dict[str, int] = {}
    prefixes = {"현황": "B", "계획": "C", "목표": "T", "문제": "문제"}
    for r in rows:
        prefix = prefixes[r["kind"]]
        counters[prefix] = counters.get(prefix, 0) + 1
        r["id"] = f"{prefix}{counters[prefix]}" if prefix == "문제" else f"{prefix}-{counters[prefix]:02d}"
    return rows


def _ledger_text(ledger: list[dict], kind: str, fields: list[str]) -> str:
    return NL.join(r["id"] + " | " + " | ".join(str(r.get(f, "")) for f in fields) for r in ledger if r["kind"] == kind)


DRAFT_RULES = """규칙(꼭 지킨다):
5-1 구축 범위(포함 · 제외) 문단은 이미 주어졌다. 다시 쓰지 않는다. 이어서 필수 요소 순서로 쓴다: 데이터 수집 위치·유형·주기, 연동 시스템, 연차 단계, 산출물, 인프라, AI 기술. 배정 요구 문장에 답하는 문장 끝에 (R번호)를 단다. 제외된 요구는 다시 다루지 않는다.
5-1a 실행 항목 · 기관 역할 · 일정 · 산출물 · 인프라 · 시스템 이름은 사업 구상(C-) 줄에 있는 것만 쓰고, 그 줄의 [근거 C-xx]를 단다. 실행 항목마다 끝에 (수행기관)을 장부 값 그대로 단다. 장부에 수행기관이 비어 있으면 (NEEDS DATA)라고 쓴다. 장부에 연차가 "전체"이거나 비어 있으면 연차 아래에 두지 않는다. 목표값은 "목표"라고 밝히고 [근거 T-xx]를 단다. 현황값은 [근거 B-xx]를 단다.
5-1b 고객 공정 · 설비 · 지표 이름은 장부의 원문 용어 그대로 쓴다. 공고 말로 바꾸지 않는다.
5-2 근거 번호를 단 문장의 숫자와 영문 이름(시스템 · 장비 · 기술 이름)은 그 근거 줄에 있는 것만 쓴다. 없으면 쓰지 않는다.
5-4 실행 항목마다 어떤 고객 문제를 푸는지 문장으로 쓴다(예: "~ 문제를 줄이기 위해"). 문제 번호는 (문제n)으로 문장 뒤에 덧붙인다. 맞는 문제가 없으면 쓰지 않는다.
5-5 같은 단계 이름을 기능 · 일정 · 산출물에 똑같이 쓴다.
5-6 과장어, 같은 문구 반복, 사업 구상에 없는 인력 감축 표현을 쓰지 않는다. 같은 목표치를 두 번 쓰지 않는다. 산출물이 실행 항목과 같으면 따로 늘어놓지 않는다.
5-8 요구 문장과 무관한 문장으로 분량을 채우지 않는다.
7-21 AI 기술은 아래 체크표에서 V 인 것만 쓴다."""


def confirm_plan(ledger: list[dict]) -> list[dict]:
    return [r for r in ledger if not (r["kind"] == "계획" and r.get("type") == "실행" and not ACTION.search(r.get("text", "")))]


def plan_rows(ledger: list[dict]) -> list[PlanRow]:
    return [PlanRow(r["id"], r.get("type", ""), r.get("text", ""), r.get("org", ""), r.get("year", ""))
            for r in ledger if r["kind"] == "계획"]


def classify_requirements(model: LocalModel, reqs: dict[str, str], ledger: list[dict]) -> dict[str, str]:
    plan_ids = {r["id"] for r in ledger if r["kind"] == "계획"}
    reply = model.ask_json(
        "너는 사업계획서 작성자다. 요구 문장마다 사업 구상 줄 중 답이 되는 것을 고른다. JSON 객체 하나로만 답한다.",
        "요구 문장마다 답이 되는 사업 구상 id 를 고르고, 없으면 빈 목록과 제외 이유 한 문장(사업 구상에 무엇이 없어서 이번 범위에서 빼는지)을 써라.\n"
        '형식: {"R06":{"ids":["C-01"],"reason":""}, ...}\n\n요구 문장:\n'
        + NL.join(f"{k} {v}" for k, v in reqs.items())
        + "\n\n사업 구상:\n" + _ledger_text(ledger, "계획", ["type", "text", "org", "year"]),
    )
    excluded = {}
    for rid in reqs:
        entry = reply.get(rid) or {}
        ids = [i for i in entry.get("ids", []) if i in plan_ids]
        if not ids:
            excluded[rid] = entry.get("reason") or "사업 구상에 해당 실행 항목이 없어 이번 범위에서 뺀다"
    return excluded


def draft_body(model: LocalModel, reqs: dict[str, str], layers: str, ledger: list[dict],
               scope: str, tech_table: str) -> str:
    system = "너는 정부 지원사업 계획서의 한 장을 쓰는 작성자다. 양식 문체(◦ 큰 항목, - 세부 항목, 개조식 명사형 끝맺음)로 쓴다."
    parts = [
        f"장 제목: {SECTION_TITLE}",
        DRAFT_RULES,
        "이미 쓴 구축 범위 문단:" + NL + scope,
        "배정 요구 문장:" + NL + NL.join(f"{k} {v}" for k, v in reqs.items()),
        "세부 기준표 층 기준(이 장이 맞춰야 할 것):" + NL + layers,
        "AI 기술 체크표(V = 적용):" + NL + tech_table,
        "사업 구상(계획 빈칸):" + NL + _ledger_text(ledger, "계획", ["type", "text", "org", "year"]),
        "고객 현황(현황 빈칸):" + NL + _ledger_text(ledger, "현황", ["name", "value", "unit", "meaning"]),
        "목표(담당자 확정):" + NL + _ledger_text(ledger, "목표", ["name", "unit", "baseline", "target", "year"]),
        "고객 문제 목록:" + NL + _ledger_text(ledger, "문제", ["text"]),
        "구축 범위 다음부터 이 장의 나머지 본문만 써라.",
    ]
    return model.ask(system, (NL + NL).join(parts))


def ledger_sources(ledger: list[dict]) -> dict[str, str]:
    keys = ("name", "value", "unit", "text", "org", "year", "baseline", "target", "quote")
    return {r["id"]: " ".join(str(r.get(k, "")) for k in keys) for r in ledger}


def main(argv: list[str]) -> None:
    if len(argv) not in (3, 4):
        raise SystemExit(__doc__)
    source, criteria_path = Path(argv[1]), Path(argv[2])
    reused_ledger = Path(argv[3]) if len(argv) == 4 else None
    model = LocalModel(Settings.load())
    criteria_md = criteria_path.read_text(encoding="utf-8")
    reqs = requirement_rows(criteria_md)
    layers = layer_conditions(criteria_md)
    original = lines(source, TARGET_LINES)
    tech_table = lines(source, TECH_TABLE_LINES)
    out = Path(__file__).resolve().parents[1] / "data" / "spike" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    (out / "original.md").write_text(original, encoding="utf-8")

    raw = json.loads(reused_ledger.read_text(encoding="utf-8")) if reused_ledger else build_ledger(model, source)
    ledger = confirm_plan(raw)
    (out / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
    plan = plan_rows(ledger)
    excluded = classify_requirements(model, reqs, ledger)
    scope = scope_paragraph(plan, excluded)
    draft = scope + NL + NL + draft_body(model, reqs, layers, ledger, scope, tech_table)
    (out / "draft-raw.md").write_text(draft, encoding="utf-8")

    sources = ledger_sources(ledger)
    citation_findings = check_citations(draft, sources)
    marked = mark_unsupported(draft, citation_findings)
    findings = (citation_findings + check_plan_lines(marked, plan)
                + check_tech_table(marked, parse_check_table(tech_table)))
    exported = strip_internal_marks(marked)
    findings += check_internal_marks(exported)
    (out / "draft.md").write_text(marked, encoding="utf-8")
    (out / "export.md").write_text(exported, encoding="utf-8")
    (out / "checks.json").write_text(json.dumps([f.__dict__ for f in findings], ensure_ascii=False, indent=1), encoding="utf-8")

    summary = {
        "dropped_plan_rows": len(raw) - len(ledger),
        "excluded_requirements": sorted(excluded),
        "findings": {code: sum(f.code == code for f in findings) for code in ("5-2", "7-19", "7-20", "7-21", "7-23")},
        "chars": {"original": len(original), "export": len(exported)},
        "needs_data": marked.count("NEEDS DATA"),
        "hype_words": sum(exported.count(w) for w in HYPE_WORDS),
    }
    print(json.dumps(summary, ensure_ascii=True, indent=1))
    print(f"result folder: {out}")


if __name__ == "__main__":
    main(sys.argv)
