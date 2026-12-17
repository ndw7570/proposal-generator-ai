import re

from ..llm import LLMClient, parse_json_reply
from ..rubric import Rubric
from .model import Criteria, Gate, Item, Limit, Limits, Requirement, RequiredTable, SourceDoc, complete_items

NOTICE_CHAR_LIMIT = 60_000

SYSTEM_PROMPT = """너는 정부지원사업 공고에서 사업계획서 채점 기준 초안을 뽑는 도우미다. 공고는 공개 자료다.
확정은 사람이 하므로 모르는 값은 지어내지 말고 비워 둔다. 모든 요구 문장에는 출처(파일 · 쪽 또는 절)를 단다.

용어
- 요구 문장: 공고 목적, 평가표, 테마정의서, 수요기관 과제서에서 "이것을 해 달라 · 보여 달라"는 뜻의 문장을 하나씩 떼어 낸 것. 한 문장에 요구가 둘이면 나눈다.

유형: 수요기관이 있고 실증 · 구매가 목적이면 "실증형", 도입기업 · 대표 공급기업 표가 있으면 "고객향", 둘 다 아니면 "R&D형".

자료: 공고 · 별첨 · 양식 · 테마정의서 · 수요기관 과제서 마다 있음(true/false)과 위치를 적는다.

관문(점검용, 코드 G1~G5 와 "의무"):
- G1 신청 자격: 신청 기관이 공고의 자격을 갖췄고 결격 사유가 없음. 이전 수혜 · 중복 수혜 제한은 G1 문장으로 뽑는다.
- G2 양식 준수: 공고 양식의 목차와 칸을 지킴
- G3 과제 · 테마 일치: 신청한 과제 · 테마와 본문 주제가 같음
- G4 사업비 규칙: 공고 · 지침의 비목 편성 규칙을 지킴. SW/HW 비중, 하드웨어 위주 구성 제한은 G4 문장으로 뽑는다.
- G5 사실 일치: 계획서 내용이 현장 · 현물과 같음
- 의무: 공고가 정한 의무 · 권고 사항(표준 적용, 로그 제출, 데이터 개방 등)
- 평가표의 감점 항목은 관문 또는 "의무" 문장으로 뽑는다. 가점은 뽑지 않고 버린다.
관문마다 문장, 통과조건, 출처를 적는다.

항목 S1~S9 (항목마다 배점):
- S1 고객 문제의 구체성: 고객 현장의 업무와 문제를 고객의 숫자와 현장의 언어로 설명하고 공고가 말하는 문제와 같은지 보이는 것
- S2 실행 계획의 구체성: 무엇을 어디에 어떻게 연결해 무엇이 나오는지. 범위, 데이터, 연동, 단계, 산출물
- S3 목표-실행-지표 연결: 성과지표가 문제가 나아졌는지를 재고 실행 결과로 그 수치가 바뀐다는 연결
- S4 AI 기술 적합성: 쓰려는 AI 기술이 이 문제의 성격에 맞고 범용 기술에 기대지 않는 것
- S5 수행 역량 · 레퍼런스: 이 과제를 해낼 수 있다는 증거. 데이터 · AI 기술력, 실적, 같은 유형의 성공 사례
- S6 추진 체계 · 역할: 누가 무엇을 맡고 고객 현장과 어떻게 함께 일하나
- S7 일정 · 산출물 · 위험 대응: 단계별 일정과 산출물, 현장에서 생길 위험과 대응
- S8 확산 · 상용화: 과제가 끝난 뒤 공고 목적(상용화, 확산, 판로)으로 이어지는 계획
- S9 사업비 산출 근거: 과업 대비 예산이 적정하고 산출식이 있는 것

배점 규칙: 공고 평가 항목 하나는 주된 S 하나에만 담고 나누지 않는다. 그래서 0점인 S가 생길 수 있다. 평가표가 없으면 기본 배점(S1 12, S2 23, S3 20, S4 8, S5 17, S6 8, S7 5, S8 5, S9 2)을 닿는 S 에만 주고 합 100으로 다시 맞춘다. 서면 · 서류 단계만 채점에 쓰고 발표 단계는 뺀다.

요구: 요구 문장마다 담당 항목 S 하나와 해당 관문을 정한다. 담당을 정할 수 없으면 "기타".

한도(기계가 검사할 값): 분량한도(쪽), 지원한도(금액), 부담비율(%), 사업기간. 값은 숫자만, 단위와 원문과 출처를 같이 적는다. 공고에 없으면 값을 null 로 두고 "공고에없음": true. 필수표는 이름과 최소개수와 출처.

JSON 한 개만 출력한다. 설명 문장, 마크다운 금지. 번호는 붙이지 않는다. 형식:
{"유형":"고객향","자료":[{"종류":"공고","있음":true,"위치":"공고문.hwp"}],
 "관문":[{"코드":"G1","문장":"...","통과조건":"...","출처":"공고 3장"}],
 "항목":[{"코드":"S1","배점":12__LAYERS__}],
 "요구":[{"문장":"...","출처":"공고 1장","담당":"S1","관문":["G1"]}],
 "한도":{"분량한도":{"값":30,"단위":"쪽","원문":"...","출처":"..."},"지원한도":{},"부담비율":{},"사업기간":{},
        "필수표":[{"이름":"공통지표","최소개수":1,"출처":"양식"}]}}"""

LAYERS_PROMPT = """
항목마다 층1(있다: 있어야 할 내용과 근거), 층2(이어진다: 앞 항목과의 연결), 층3(맞는다: 이 공고의 요구 문장에 정확히 답함)을 이 공고의 말로 다시 쓴다. 공통 기준보다 구체적이어야 한다."""

_LAYERS_FORMAT = ',"층1":"...","층2":"...","층3":"..."'

_ITEM_CODE = re.compile(r"^S[1-9](?!\d)")
_GATE_CODE = re.compile(r"^G[1-5]")


def _owner(raw) -> str:
    m = _ITEM_CODE.match(str(raw or "").strip().upper())
    return m.group(0) if m else "기타"


def _gate_code(raw) -> str:
    m = _GATE_CODE.match(str(raw or "").strip().upper())
    return m.group(0) if m else "의무"


def _requirement_gates(raw) -> list[str]:
    codes = []
    for g in raw if isinstance(raw, list) else []:
        text = str(g or "").strip().upper()
        m = _GATE_CODE.match(text)
        if m:
            codes.append(m.group(0))
        elif text == "의무":
            codes.append("의무")
    return list(dict.fromkeys(codes))


def _number(raw) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    return float(raw)


def _text(raw) -> str:
    return "" if raw is None else str(raw)


def _rows(raw, name: str) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise ValueError(f"'{name}' 칸이 객체 목록이 아니다")
    return raw


def _limit(raw) -> Limit:
    if not isinstance(raw, dict):
        return Limit(값=None, 단위="")
    return Limit(값=_number(raw.get("값")), 단위=_text(raw.get("단위")), 원문=_text(raw.get("원문")),
                 출처=_text(raw.get("출처")), 공고에없음=raw.get("공고에없음") is True)


def _rubric_scores(rubrics: list[Rubric]) -> str:
    lines = []
    for r in rubrics:
        scored = [f"- {i.대항목}: {i.배점:g}점" for i in r.항목 if i.배점 is not None]
        if scored:
            lines.append(f"[{r.출처.파일} / 평가단계 {r.평가단계 or '미상'} / 총점 {r.총점 if r.총점 is not None else '미상'}]")
            lines.extend(scored)
    if not lines:
        return "공고 평가표 배점: 없음(기본 배점을 쓴다)"
    return "공고 평가표 배점(그대로 쓰고, 공고 항목 하나는 주된 S 하나에만 담는다):\n" + "\n".join(lines)


def draft_criteria(client: LLMClient, notice_text: str, rubrics: list[Rubric], 공고ID: str,
                   범위: str, write_layers: bool) -> Criteria:
    system = SYSTEM_PROMPT.replace("__LAYERS__", _LAYERS_FORMAT if write_layers else "")
    if write_layers:
        system += LAYERS_PROMPT
    user = f"{_rubric_scores(rubrics)}\n\n신청 범위: {범위}\n\n공고 글:\n{notice_text[:NOTICE_CHAR_LIMIT]}"
    data = parse_json_reply(client.complete(system, user))

    items = []
    for row in _rows(data.get("항목"), "항목"):
        code = _owner(row.get("코드"))
        if code == "기타":
            raise ValueError(f"항목 코드가 S1~S9 가 아니다: {row.get('코드')!r}")
        layers = {k: _text(row.get(k)) for k in ("층1", "층2", "층3")} if write_layers else {}
        items.append(Item(코드=code, 배점=_number(row.get("배점")), **layers))

    gates = [Gate(코드=_gate_code(row.get("코드")), 문장=_text(row.get("문장")), 통과조건=_text(row.get("통과조건")),
                  출처=_text(row.get("출처"))) for row in _rows(data.get("관문"), "관문")]

    reqs = []
    for n, row in enumerate(_rows(data.get("요구"), "요구"), start=1):
        reqs.append(Requirement(
            번호=f"R{n:02d}", 문장=_text(row.get("문장")), 출처=_text(row.get("출처")), 담당=_owner(row.get("담당")),
            관문=_requirement_gates(row.get("관문"))))

    raw_limits = data.get("한도") if isinstance(data.get("한도"), dict) else {}
    tables = [RequiredTable(이름=_text(t.get("이름")), 최소개수=int(_number(t.get("최소개수")) or 0), 출처=_text(t.get("출처")))
              for t in _rows(raw_limits.get("필수표"), "필수표")]
    limits = Limits(분량한도=_limit(raw_limits.get("분량한도")), 지원한도=_limit(raw_limits.get("지원한도")),
                    부담비율=_limit(raw_limits.get("부담비율")), 사업기간=_limit(raw_limits.get("사업기간")),
                    필수표=tables)

    sources = [SourceDoc(종류=_text(s.get("종류")), 있음=s.get("있음") is True, 위치=_text(s.get("위치")))
               for s in _rows(data.get("자료"), "자료")]
    kind = data.get("유형") if data.get("유형") in ("실증형", "고객향", "R&D형") else ""
    return Criteria(공고ID=공고ID, 범위=범위, 유형=kind, 자료=sources, 관문=gates, 항목=complete_items(items), 요구=reqs, 한도=limits)
