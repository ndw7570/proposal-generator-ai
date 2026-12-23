"""[스파이크] 로컬 모델로 대상 계획서 한 장을 2~5단계 규칙대로 다시 쓰고 원본과 견준다(사람이 실행).

고객 원문(기밀 S)이 들어간 결과는 git 밖 data/spike/<시각>/ 에만 쓰고, 화면에는 수치만 찍는다.
모델은 .env 의 LLM_BASE_URL(로컬 Ollama)만 쓴다. 로컬 주소가 아니면 멈춘다.

사용: python -I scripts/spike_local_draft.py <원문 txt> <기준표 md> <근거 카드 md> <제품 카드 md> [이전 ledger.json]
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import httpx

from notice_analyzer.config import Settings
from notice_analyzer.llm import parse_json_reply

TARGET_LINES = (467, 557)
CUSTOMER_LINES = (23, 466)
PLAN_LINES = [(467, 696), (1280, 1490)]
TARGET_VALUE_LINES = (1491, 1525)
SECTION_TITLE = "Ⅱ-1 AI 응용제품 신속 상용화 계획 - 구현 범위 · 연차별 방안"
ASSIGNED = ["R06", "R09", "R10", "R22", "R23", "R24", "R26", "R27", "R28", "R29", "R30", "R31", "R32"]
CHUNK_CHARS = 8000
HYPE_WORDS = ["극대화", "근본적", "보장", "업계 최고", "획기적", "혁신적인", "완벽", "최초", "최고 수준"]
PRIVATE_HOST = re.compile(r"//(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|localhost|127\.)")
NUMBER = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|t|ton|톤|시간|h|분|건|명|개|억|만|원|ppm|배)?")
CITATION = re.compile(r"\[(?:근거\s*)?([A-Z]{1,2}-\d+(?:\s*,\s*[A-Z]{1,2}-\d+)*)\]")
YEARISH = re.compile(r"^(19|20)\d{2}$")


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
5-1 필수 요소 순서로 쓴다: 구축 범위(포함과 제외), 데이터 수집 위치·유형·주기, 연동 시스템, 연차 단계, 산출물, 문제 ↔ 실행 짝. 배정 요구 문장마다 답하는 문장을 쓰고 끝에 (R번호)를 단다. 사업 구상(C-)에 답할 거리가 없는 요구는 지어내지 말고 "제외 범위" 문단에 "제외 + 이유"로 쓰고 (R번호)를 단다.
5-1a 실행 항목 · 기관 역할 · 일정 · 산출물 · 인프라는 사업 구상(C-) 줄에 있는 것만 쓰고, 실행 항목마다 끝에 (수행기관)과 [근거 C-xx]를 단다. 목표값은 "목표"라고 밝히고 [근거 T-xx]를 단다. 현황값은 [근거 B-xx]를 단다. 숫자 뜻(기준값 / 증가분 / 목표값)과 단위는 장부 그대로 쓴다.
5-1b 고객 공정 · 설비 · 지표 이름은 장부의 원문 용어 그대로 쓴다. 공고 말로 바꾸지 않는다.
5-2 숫자가 있는 문장에는 [근거 id]를 단다. 근거가 없으면 숫자 대신 NEEDS DATA 라고 쓴다.
5-3 범위는 포함과 제외를 함께, 차별성은 "일반 ~와 달리"로 쓴다.
5-4 실행 항목마다 어떤 고객 문제를 푸는지 (문제n)으로 가리킨다. 문제 목록에 맞는 것이 없으면 달지 않는다.
5-5 같은 단계 이름을 기능 · 일정 · 산출물에 똑같이 쓴다.
5-6 과장어, 같은 문구 반복, 사업 구상에 없는 인력 감축 표현을 쓰지 않는다. 같은 목표치를 두 번 쓰지 않는다.
5-8 요구 문장과 무관한 문장으로 분량을 채우지 않는다.
5-9 제품은 제품 카드 대표 이름만, 한 줄 설명을 첫 문장으로. X- 는 "개발 경험"으로, Q- 는 참여기관 이름과 함께 쓴다. 효과 수치는 사례 카드(DS-)에서만 가져온다."""


def draft_section(model: LocalModel, reqs: dict[str, str], layers: str, ledger: list[dict],
                  cards_md: str, products_md: str) -> str:
    system = "너는 정부 지원사업 계획서의 한 장을 쓰는 작성자다. 양식 문체(◦ 큰 항목, - 세부 항목, 개조식 명사형 끝맺음)로 쓴다."
    parts = [
        f"장 제목: {SECTION_TITLE}",
        DRAFT_RULES,
        "배정 요구 문장:" + NL + NL.join(f"{k} {v}" for k, v in reqs.items()),
        "세부 기준표 층 기준(이 장이 맞춰야 할 것):" + NL + layers,
        "사업 구상(계획 빈칸):" + NL + _ledger_text(ledger, "계획", ["type", "text", "org", "year"]),
        "고객 현황(현황 빈칸):" + NL + _ledger_text(ledger, "현황", ["name", "value", "unit", "meaning"]),
        "목표(담당자 확정):" + NL + _ledger_text(ledger, "목표", ["name", "unit", "baseline", "target", "year"]),
        "고객 문제 목록:" + NL + _ledger_text(ledger, "문제", ["text"]),
        "근거 카드:" + NL + cards_md,
        "제품 카드:" + NL + products_md,
        "이 장의 본문만 써라.",
    ]
    return model.ask(system, (NL + NL).join(parts))


def judge_requirements(model: LocalModel, text: str, reqs: dict[str, str]) -> dict[str, str]:
    reply = model.ask_json(
        "너는 사업계획서 심사위원이다. 본문이 요구 문장에 답하는지 판정한다. JSON 객체 하나로만 답한다.",
        "요구 문장마다 판정: 정확(구체적으로 답함) / 일부(언급만) / 없음.\n"
        '형식: {"R06":"정확", ...}\n\n요구 문장:\n' + "\n".join(f"{k} {v}" for k, v in reqs.items()) +
        "\n\n본문:\n" + text,
    )
    return {r: str(reply.get(r, "판정 없음")) for r in reqs}


def judge_linkage(model: LocalModel, text: str) -> dict:
    return model.ask_json(
        "너는 사업계획서 심사위원이다. JSON 객체 하나로만 답한다.",
        "본문의 실행 항목(구축 · 개발 항목)을 세고, 그중 어떤 고객 문제를 푸는지 본문이 직접 밝힌 항목 수를 세라.\n"
        '형식: {"items": 정수, "linked": 정수}\n\n본문:\n' + text,
    )


def judge_quality(model: LocalModel, original: str, draft: str) -> dict:
    return model.ask_json(
        "너는 사업계획서 심사위원이다. 두 본문을 같은 기준으로 견준다. JSON 객체 하나로만 답한다.",
        "B 를 A 와 견줘 하나를 골라라: 비슷함 / 나음 / 못함. 기준: 구체성, 고객 공정 언어, 범위의 명확성, "
        "문제-실행 연결, 과장 없음.\n"
        '형식: {"verdict":"비슷함|나음|못함","reasons":["이유 3개 이내"]}\n\n'
        f"A(원본):\n{original}\n\nB(새 초안):\n{draft}",
    )


def unsourced_numbers(text: str, known_ids: set[str]) -> tuple[int, int, list[str]]:
    unsourced = 0
    numbered = 0
    for sentence in re.split(r"(?<=[.다。])\s+|\n", text):
        cleaned = CITATION.sub("", sentence)
        cleaned = re.sub(r"\(?R\d{2}\)?|문제\d+|[A-Z]{1,2}-\d+|\d{4}년|\d+차년도|\d+단계|\d+\)|^\s*\d+\.", "", cleaned)
        nums = [n for n in NUMBER.findall(cleaned) if n.strip() and not YEARISH.match(n.strip())]
        if not nums:
            continue
        numbered += 1
        if not CITATION.search(sentence) and "NEEDS DATA" not in sentence:
            unsourced += 1
    cited = {i.strip() for group in CITATION.findall(text) for i in group.split(",")}
    unknown = sorted(cited - known_ids)
    return numbered, unsourced, unknown


def main(argv: list[str]) -> None:
    if len(argv) not in (5, 6):
        raise SystemExit(__doc__)
    source, criteria_path, cards_path, products_path = (Path(a) for a in argv[1:5])
    reused_ledger = Path(argv[5]) if len(argv) == 6 else None
    model = LocalModel(Settings.load())
    criteria_md = criteria_path.read_text(encoding="utf-8")
    cards_md = cards_path.read_text(encoding="utf-8")
    products_md = products_path.read_text(encoding="utf-8")
    reqs = requirement_rows(criteria_md)
    original = lines(source, TARGET_LINES)
    out = Path(__file__).resolve().parents[1] / "data" / "spike" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)

    layers = layer_conditions(criteria_md)
    if reused_ledger:
        ledger = json.loads(reused_ledger.read_text(encoding="utf-8"))
    else:
        ledger = build_ledger(model, source)
    (out / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
    draft = draft_section(model, reqs, layers, ledger, cards_md, products_md)
    (out / "draft.md").write_text(draft, encoding="utf-8")
    (out / "original.md").write_text(original, encoding="utf-8")

    known = {r["id"] for r in ledger} | set(re.findall(r"\b([A-Z]{1,2}-\d+)\b", cards_md + products_md))
    result = {f"ledger_{k}": sum(r["kind"] == k for r in ledger) for k in ("현황", "계획", "목표", "문제")}
    for name, text in (("original", original), ("draft", draft)):
        numbered, unsourced, unknown = unsourced_numbers(text, known)
        verdicts = judge_requirements(model, text, reqs)
        result[name] = {
            "chars": len(text),
            "requirements": verdicts,
            "counts": {k: list(verdicts.values()).count(k) for k in ("정확", "일부", "없음")},
            "number_sentences": numbered,
            "unsourced_number_sentences": unsourced,
            "unknown_citation_ids": len(unknown),
            "needs_data": text.count("NEEDS DATA"),
            "hype_words": sum(text.count(w) for w in HYPE_WORDS),
            "linkage": judge_linkage(model, text),
        }
    result["quality"] = judge_quality(model, original, draft)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {k: v for k, v in result.items() if k != "quality"}
    summary["quality_verdict"] = result["quality"].get("verdict")
    for side in ("original", "draft"):
        summary[side] = {k: v for k, v in summary[side].items() if k != "requirements"}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"결과 폴더: {out}")


if __name__ == "__main__":
    main(sys.argv)
