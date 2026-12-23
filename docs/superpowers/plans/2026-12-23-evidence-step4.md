# 4단계 자사 근거 붙이기 구현 계획

> For agentic workers: superpowers:executing-plans 로 실행. Steps 는 체크박스.

**Goal:** 회사 근거 카드(실적·사례 · 제품)를 저장하고, 요구 문장마다 후보 3개를 점수순으로 추천하고, 사람이 고정 · "근거 없음"을 정하고, 끝 기준을 서버가 판정한다.

**Architecture:** `backend/src/notice_analyzer/evidence/` 새 패키지(model · markdown · score · repo · routes). 카드는 회사 단위 SQLite(`data/evidence.sqlite3`, git 제외), 고정은 사업 단위. 화면 `/plans/evidence/:noticeId/:scope` 하나(IxGrid).

**Tech Stack:** FastAPI, pydantic v2, sqlite3, pytest / React + @interx/react-components.

**Spec:** P015 `plan/specs/002-writing-flow/steps/04-evidence.md`(4-1 ~ 4-7, 끝 기준), `plan/v2/evidence-design.md`(3 ~ 6장 원본), concept 불변 4 · 6.

## Global Constraints

- 카드 칸은 evidence-design 3-1 · 3-2 그대로. 실명 허락 기본값 "모름". AI가 만든 카드는 확인 상태 "확인 필요"로 시작.
- 점수(evidence-design 4): 같은 고객 +3, 같은 문제 유형이면서 같은 공정 +2, 같은 문제 유형만 +1, 같은 산업 +1, 효과 수치 있음 +2(적용 사례만). 제품 카드: 같은 문제 유형 +1, 같은 공정 +2. 거르지 않는다(0점도 목록에 남음). 후보는 3개까지.
- 확인 필요 표시(evidence-design 5): 날짜가 3년 넘음, 수치 증빙 없음, 상태 진행 중 중 하나라도. 표시만, 쓰기는 막지 않음.
- 가리기(4-4): 실명 허락이 "예"가 아니면 초안에 들어갈 때 고객 이름을 "<업종> A사"로. 고정 행의 가리기는 그 조건이면 켜져 있어야 한다.
- 고객 자료 · 카드는 기밀(S). 테스트는 합성 데이터만 쓴다. 이 단계에는 모델 호출이 없다(추천은 점수 계산).
- 결정(내 판단): 섹션(2단계)이 아직 없으므로 고정 단위는 (사업, 요구 문장 R). 끝 기준의 "S2 · S4 차별성 자리"는 담당 S2 · S4 요구 문장, "S5 섹션"은 담당 S5 요구 문장으로 본다. 사업은 (공고ID, 범위) 하나로 본다(1인 로컬 도구).

## Review Focus

- 고객 이름이 다른 카드 문장 안에 여러 번 나오거나 "㈜" 가 붙은 경우의 가리기.
- 같은 카드를 같은 요구 문장에 두 번 고정.
- 확정 기준표가 없을 때 끝 기준 요청(422).
- 제품 카드의 연결 사례가 없는 id 를 가리킬 때(무시하지 말고 목록에 "없는 카드"로).
- md 표의 열 순서가 표마다 다를 때(제품 카드 표 4종).

### Task 1: 모델 · 확인 표시 · 가리기

Files: `evidence/model.py`, `tests/test_evidence_model.py`
Produces: `CaseCard`, `ProductCard`(pydantic), `check_reasons(card, today: date) -> list[str]`, `mask(text: str, card: CaseCard) -> str`.

### Task 2: md 읽기 (처음 데이터)

Files: `evidence/markdown.py`, `tests/test_evidence_markdown.py`(합성 md)
Produces: `load_case_cards(md: str) -> list[CaseCard]`, `load_product_cards(md: str) -> list[ProductCard]` — 표 머리의 열 이름으로 칸을 찾는다. 스크립트 `scripts/import_evidence.py <cards md> <products md>` 가 저장소에 넣는다.

### Task 3: 점수 · 추천 · 같은 제품 후보

Files: `evidence/score.py`, `tests/test_evidence_score.py`
Produces: `Context(고객, 산업, 공정: list, 문제유형: list)`, `score_case`, `score_product`, `recommend(cases, products, ctx, k=3) -> list[Candidate]`, `linked_cases(product, cases) -> list[Candidate]`(추정 표시, 없는 id 는 missing), `same_product_candidates(name, products) -> list[str]`.

### Task 4: 저장소 · 고정 · 끝 기준

Files: `evidence/repo.py`, `tests/test_evidence_repo.py`
Produces: `EvidenceRepo(path)`: `upsert_cards`, `cases()`, `products()`, `set_project(공고ID, 범위, 고객, 업종, 산업, 공정)`, `pin(공고ID, 범위, R, card_id)`, `unpin`, `mark_none(R)`, `pins(...)`, `set_problem_types(R, list)`; `exit_failures(pins, requirements, cards) -> list[str]`.

### Task 5: API

Files: `evidence/routes.py`, `web.py`, `tests/test_evidence_api.py`
`GET /api/evidence/cards`, `GET/PUT /api/evidence/{id}/{범위}/project`, `GET /api/evidence/{id}/{범위}/candidates?R=R16`, `POST/DELETE /api/evidence/{id}/{범위}/pins`, `GET /api/evidence/{id}/{범위}/exit`(확정 기준표의 요구 문장 사용).

### Task 6: 화면

Files: `frontend/src/api/evidence.ts`, `frontend/src/pages/EvidencePage.tsx`, 라우트 · 메뉴. 왼쪽 요구 문장 그리드(담당 S, 고정 수, 근거 없음), 오른쪽 후보 카드(점수 · 확인 필요 · 가리기) 「고정」 · 「근거 없음」, 위 사업 정보(고객 · 업종 · 산업 · 공정)와 끝 기준 카드.
