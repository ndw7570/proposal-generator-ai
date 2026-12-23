# 초안 검사 함수 구현 계획 (5단계 생성 직후 · 7단계 공용)

> For agentic workers: superpowers:executing-plans 로 실행(작업 셋, 서로 이어짐). Steps 는 체크박스.

**Goal:** 로컬 모델 초안의 거짓 인용 · 지어낸 실행 항목 · 빈 칸 채우기 · 체크표 밖 기술 · 내부 표시를 코드로 잡는다. 5단계 생성 직후와 7단계 점검이 같은 함수를 쓴다.

**Architecture:** `backend/src/notice_analyzer/writing/checks.py` 에 순수 함수(입력: 초안 텍스트 + 장부 줄 + 체크표, 출력: `Finding` 목록). 범위 문단은 `writing/scope.py` 가 계획 빈칸과 배정 요구로 만든다. 저장 · API · 화면은 이번 범위 밖(4 · 7단계 구현에서 붙인다).

**Tech Stack:** Python 3.12, pytest. 외부 호출 없음.

**Spec:** P015 `plan/specs/002-writing-flow/steps/05-draft.md` 5-1 · 5-1a · 5-2 · 5-4, `steps/07-presubmit-check.md` 7-12 · 7-19 ~ 7-23, `plan/v2/precheck-design.md` W8 ~ W12. 근거: `docs/spike-local-draft-2026-12-23.md` 2차.

## Global Constraints

- 모든 검사 결과는 경고다(7단계 막음은 형식 위반 7-1 ~ 7-4 뿐). `Finding(code, line, message)`.
- 근거 번호 형식은 `[근거 ID]` 와 `[ID]`, 여러 개는 쉼표. ID 는 `B-01` · `C-01` · `T-01` · `DS-01` · `P-01` · `X-01` · `Q-01`.
- 대조 실패 문장은 지우지 않고 문장 끝에 `NEEDS DATA(근거에 없음: …)` 를 붙인다(불변 1, 사람이 봄).
- 빈 수행기관 · 연차는 채우지 않고 NEEDS DATA(5-1a).
- 내보낼 때 빼는 내부 표시: `(R01)`, `(R01, R02)`, `[근거 …]`, `[C-01]` 꼴, `(문제3)`, `(C-01, C-02)` 꼴.

## Review Focus

- 대소문자 · 띄어쓰기만 다른 이름(OPC-UA / OPC UA)은 같은 이름으로 본다.
- 숫자는 쉼표 · 공백을 떼고 견준다(1,000 = 1000).
- 근거 번호가 장부에 없는 ID 면 대조 대신 "없는 근거 번호"로 낸다.
- 연차 머리(`- 1년차: …`) 아래 줄은 그 연차로 본다.

### Task 1: 근거 문장 대조 + 내부 표시 (5-2 / 7-12, 7-23)

**Files:** Create `backend/src/notice_analyzer/writing/__init__.py`, `writing/checks.py`; Test `backend/tests/test_writing_checks.py`

**Interfaces (Produces):**
- `Finding(code: str, line: int, message: str)` (frozen dataclass)
- `check_citations(text: str, sources: dict[str, str]) -> list[Finding]` (code "5-2")
- `mark_unsupported(text: str, findings: list[Finding]) -> str`
- `strip_internal_marks(text: str) -> str`, `check_internal_marks(text: str) -> list[Finding]` (code "7-23")

- [ ] 실패 테스트: 근거 줄에 없는 MES · OPC UA 를 잡고, 있는 ERP 는 통과 / 숫자 1,000 과 1000 같음 / 없는 ID / mark 뒤 NEEDS DATA / strip 뒤 내부 표시 0
- [ ] 구현 → 통과 → 커밋

### Task 2: 사업 구상 밖 실행 · 기관 연차 · 체크표 (7-19, 5-1a / 7-20, 7-21)

**Interfaces (Produces):**
- `PlanRow(id: str, type: str, text: str, org: str, year: str)`
- `check_plan_lines(text: str, plan: list[PlanRow]) -> list[Finding]` (code "7-19" 계획 근거 없는 실행 줄, "7-20" 기관 · 연차 불일치 또는 빈 값을 채움)
- `parse_check_table(table: str) -> dict[str, bool]`, `check_tech_table(text: str, table: dict[str, bool]) -> list[Finding]` (code "7-21")

- [ ] 실패 테스트: C 근거 없는 "구축" 줄 / 장부 기관 빈데 "(인터엑스)" / 1년차 줄인데 장부 2년차 / 체크 안 된 강화학습 언급
- [ ] 구현 → 통과 → 커밋

### Task 3: 범위 문단 (5-1 구현 방식)

**Interfaces (Produces):** `scope_paragraph(plan: list[PlanRow], excluded: dict[str, str]) -> str` — 포함 = 계획 빈칸 실행 줄 원문(+ 기관), 제외 = 배정 요구 중 계획에 답이 없는 것과 그 이유(모델이 쓴 이유 문장). 계획 빈칸 type "제외" 줄도 제외에 넣는다.

- [ ] 실패 테스트: 포함에 계획 밖 이름이 없음 / 제외에 R 번호와 이유 / 계획 "제외" 줄 포함
- [ ] 구현 → 통과 → 커밋, 스파이크 스크립트가 이 셋을 쓰게 바꾸고 3차 실행
