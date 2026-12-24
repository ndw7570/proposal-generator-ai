from ..criteria.model import TOTAL_SCORE, SCORE_TOLERANCE, Criteria
from .model import Section, Toc

DEFAULT_SECTIONS = [
    ("S1", "문제 · 필요성", ["고객 업무 설명", "문제 목록", "고객 숫자 3종(규모 · 인력 또는 원가 · 처리 시간) + 출처"]),
    ("S2", "해결 · 실행", ["구축 범위와 제외 범위", "데이터 수집 위치 · 유형", "연동 시스템", "단계", "산출물", "문제 ↔ 실행 짝"]),
    ("S4", "기술", ["문제 유형별 기술 · 모델 · 데이터"]),
    ("S3", "목표 · 지표", ["지표마다 이름 · 단위 · 기준값 · 목표값 · 측정 방법", "문제 → 실행 → 지표 짝"]),
    ("S8", "확산 · 효과", ["확산 대상", "수익 모델", "효과 산식과 값", "후속 계획"]),
    ("S6", "체계 · 역할", ["기관별 역할 · 인력", "실행 단계와 역할 짝", "고객에게 받을 것과 협업 방식"]),
    ("S7", "일정 · 위험", ["단계 × 기간 × 산출물", "이 현장의 위험과 대응"]),
    ("S5", "역량", ["인력", "실적", "특허", "인증", "같은 유형 성공 사례"]),
    ("S9", "사업비", ["비목별 단가 × 수량 × 기간"]),
]
PAGE_UNIT = "쪽"


def _page_limit(c: Criteria) -> float | None:
    limit = c.한도.분량한도
    if limit.값 is None or limit.단위.strip() != PAGE_UNIT:
        return None
    return limit.값


def build_toc(c: Criteria) -> Toc:
    scores = {i.코드: i.배점 for i in c.항목}
    layer1 = {i.코드: i.층1.strip() for i in c.항목}
    live = [r for r in c.요구 if not r.삭제]
    limit = _page_limit(c)
    sections = []
    for code, title, elements in DEFAULT_SECTIONS:
        score = scores.get(code)
        if not score:
            continue
        reqs = [r.번호 for r in live if r.담당 == code]
        required = list(elements)
        if layer1.get(code):
            required.append(f"①층: {layer1[code]}")
        required += [f"{r} 답 자리" for r in reqs]
        pages = round(score / TOTAL_SCORE * limit, 1) if limit else None
        sections.append(Section(번호=str(len(sections) + 1), 제목=title, 주S=code, 요구=reqs, 쪽수=pages, 필수요소=required))
    return Toc(공고ID=c.공고ID, 범위=c.범위, 기준표판=c.판, 섹션=sections)


def unassigned(toc: Toc, c: Criteria) -> list[str]:
    placed = {r for s in toc.섹션 for r in s.요구}
    return [r.번호 for r in c.요구 if not r.삭제 and r.번호 not in placed]


def toc_exit_failures(toc: Toc, c: Criteria) -> list[str]:
    failures = []
    scores = {i.코드: i.배점 or 0 for i in c.항목}
    linked = {s.주S for s in toc.섹션}
    total = sum(scores.get(code, 0) for code in linked)
    if abs(total - TOTAL_SCORE) > SCORE_TOLERANCE:
        failures.append(f"연결 S 배점 합계가 100이 아니다 ({total:g})")
    missing = unassigned(toc, c)
    if missing and not toc.자리없는요구봤음:
        failures.append("자리 없는 요구를 아직 보지 않았다: " + ", ".join(missing))
    limit = _page_limit(c)
    pages = sum(s.쪽수 or 0 for s in toc.섹션)
    if limit is not None and pages > limit + SCORE_TOLERANCE:
        failures.append(f"목표 분량 합계가 한도를 넘는다 ({pages:g} > {limit:g}쪽)")
    empty = [s.번호 for s in toc.섹션 if not s.필수요소]
    if empty:
        failures.append("필수 요소가 없는 섹션: " + ", ".join(empty))
    if toc.상태 != "확정":
        failures.append("목차를 확정하지 않았다")
    return failures
