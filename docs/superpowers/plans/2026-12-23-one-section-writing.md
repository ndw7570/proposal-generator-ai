# 한 장 쓰기 (2 목차 → 3 빈칸 장부 → 5 초안 → 7 최소 점검) 구현 계획

> For agentic workers: superpowers:executing-plans 또는 subagent-driven-development 로 실행. Steps 는 체크박스.

**Goal:** 확정한 세부 기준표에서 목차를 만들어 확정하고, 고객 자료 · 사업 구상으로 빈칸 장부를 채워 확인하고, 4단계 고정 근거와 함께 로컬 모델로 섹션 초안을 쓰고, 초안을 점검해 md 로 내보낸다. 화면 `/plans/write` 를 예시 데이터에서 이 API 로 바꾼다.

**Architecture:** `backend/src/notice_analyzer/writing/` 에 더한다(model · toc · ledger · local_model · draft · review · repo · routes). 저장은 `data/writing.sqlite3`(git 제외, 기밀 S). 사업은 (공고ID, 범위) 하나(4단계와 같은 키). 초안 · 장부 추출은 로컬 모델만(`LocalModel`, 사내 · 로컬 주소가 아니면 거부). 점검은 이미 있는 `writing/checks.py` 를 쓴다.

**Tech Stack:** FastAPI, pydantic v2, sqlite3, httpx, pytest / React + @interx/react-components 0.1.76.

**Spec:** P015 `plan/specs/002-writing-flow/concept.md`(불변 1 · 3 · 4 · 5 · 6), `steps/02-toc.md`, `steps/03-customer-data.md`, `steps/05-draft.md`, `steps/07-presubmit-check.md`(7-11 · 7-12 · 7-19 · 7-20 · 7-23 만, 사용자 결정 2026-12-24).

## Global Constraints

- 불변 1: 숫자 · 실행 항목을 지어내지 않는다. 근거 없는 숫자 문장은 생성 직후 코드 대조(`check_citations` → `mark_unsupported`)로 NEEDS DATA 를 단다.
- 불변 3: 단계는 차례로 열린다. 3단계는 목차 확정 뒤, 5단계는 장부 끝 기준 + 4단계 끝 기준(`evidence.repo.exit_failures`) 통과 뒤. 앞 단계를 고치면 뒤 결과에 "다시 확인" 표시만 붙이고 지우지 않는다.
- 불변 4: 목차 확정 · 장부 줄 확인은 사람 이름과 날짜를 남긴다.
- 불변 5: 사람이 고친 초안은 잠긴다. 잠긴 초안은 다시 생성하지 않는다(409).
- 불변 6 · 3-9: 고객 자료 · 사업 구상 · 초안은 기밀(S). 모델 호출은 `LLM_BASE_URL` 이 사내 · 로컬 주소(10. · 192.168. · 172.16~31. · localhost · 127.)일 때만. 아니면 503 + "고객 자료는 로컬 모델로만 보낸다". 근거 카드 문장은 `evidence.model.mask` 를 거쳐 넣는다. 테스트는 합성 데이터와 가짜 모델만.
- 장부 상태 문자열 그대로: `확인됨`, `AI 추출 · 미확인`, `NEEDS DATA`, `충돌`. 종류: `현황`, `계획`, `목표`. id 머리: 현황 `B-`, 계획 `C-`, 목표 `T-`, 두 자리 번호(`B-01`). 번호는 지워도 다시 쓰지 않는다.
- 계획 줄 구분: `실행`, `산출물`, `인프라`, `제외`. 현황 줄 구분: `값`, `문제`.
- 내보내기 화면 문구: "밖으로 내기 전에 기밀 · 개인정보가 들어 있는지 확인하세요".
- 주석 금지, 조용한 실패 금지(base.coding R2 · R4).

## 내 판단으로 정한 것 (검토 부탁)

1. 양식 장 · 절 목록을 읽는 기능은 없다. 목차 초안은 2-1 의 기본 순서로 만들고 사람이 제목 · 순서 · 섹션을 고친다. 기본 섹션은 배점 > 0 인 S 마다 하나: S1 문제 · 필요성, S2 해결 · 실행, S4 기술, S3 목표 · 지표, S8 확산 · 효과, S6 체계 · 역할, S7 일정 · 위험, S5 역량, S9 사업비.
2. 요구 문장 배정: 담당 S 가 주된 S 인 첫 섹션. 그런 섹션이 없으면 "자리 없는 요구".
3. 분량: 분량 한도 단위가 "쪽"일 때만 2-3 식, 소수 첫째 자리. 한 S 를 여러 섹션이 나누면 똑같이 나눈다(사람이 고침).
4. 빈칸은 필수 요소를 펼치지 않고, 자료 추출과 사람 입력으로 생긴다. 줄의 담당 섹션 기본값: 현황 → 주된 S1 섹션, 계획 → S2, 목표 → S3. 사람이 바꾼다.
5. 사업 구상은 직접 입력 표(사람 입력 = 출처 "담당자 입력(이름)", 상태 `확인됨`)와 문서 올리기(AI 추출 = `AI 추출 · 미확인`) 둘 다. 목표는 사람 입력만(AI 후보는 다음 범위).
6. 잠금은 섹션 단위다(문단 단위는 다음 범위). 사람이 본문을 저장하면 잠기고, [잠금 풀기]로 풀어야 다시 생성한다.
7. 7단계는 점검 결과 보기와 md 내보내기만. 사람 판정 기록, docx, 막음 항목(7-1 ~ 7-4)은 7단계 전체 때.
8. 초안 생성은 요청 하나가 끝날 때까지 기다린다(수 분). nginx 는 이미 1800초. 작업 대기열은 만들지 않는다.
9. 기존 예시 화면 `PlanWriterPage` 는 `/plans/write/sample` 로 옮겨 둔다(목업 빌드용). `/plans/write` 는 확정한 기준표 목록에서 사업을 고르는 화면.

## Review Focus

- 고객 자료 파일이 암호 · 너무 큼 · 텍스트 없음일 때: 422 + 파일 이름과 이유(`ExtractResult.status`), 장부는 그대로.
- 모델이 JSON 이 아닌 답을 두 번 줄 때: 502 + 이유, 장부 · 초안 그대로.
- 목차를 확정한 뒤 기준표가 새 판으로 바뀌었을 때: 목차에 "다시 확인" 표시(기준표 판 번호 비교), 막지 않음.
- 잠긴 초안에 다시 생성 요청: 409.
- 근거 카드 고객 실명이 초안 · 내보내기에 들어가는 것(실명 허락이 "예"가 아니면 가림).

---

### Task 1: 목차 모델 · 만들기 · 끝 기준

Files: `writing/model.py`, `writing/toc.py`, `tests/test_writing_toc.py`
Produces:
- `Section(번호: str, 제목: str, 주S: ItemCode, 부S: list[ItemCode] = [], 요구: list[str] = [], 쪽수: float | None = None, 필수요소: list[str] = [])`
- `Toc(공고ID, 범위, 기준표판: int, 섹션: list[Section], 자리없는요구봤음: bool = False, 상태: Literal["초안","확정"] = "초안", 확정자: str = "", 확정일: str = "")`
- `build_toc(c: Criteria) -> Toc` (결정 1 · 2 · 3, 필수 요소 = 2-5 표의 기본 요소 + `①층: <S 층1>`(있을 때) + 배정 R 마다 `<R번호> 답 자리`)
- `unassigned(toc, c) -> list[str]`, `toc_exit_failures(toc, c) -> list[str]`(2단계 끝 기준 다섯 줄, 자리 없는 요구는 `자리없는요구봤음` 이 거짓일 때만 실패)

- [ ] 테스트: 배점 S1 30 · S2 40 · S3 30, 분량 한도 10쪽 → 섹션 3개, 쪽수 3.0 · 4.0 · 3.0, R(담당 S2)는 S2 섹션에. 담당 S5 인 R 은 `unassigned` 에. 분량 한도 `공고에없음` → 쪽수 None. 섹션 필수 요소 0개 · 쪽수 합 > 한도 · 미확정이면 각각 실패 문구.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 2단계 목차 만들기와 끝 기준`

### Task 2: 빈칸 장부 모델 · 상태 · 끝 기준

Files: `writing/model.py`, `writing/ledger.py`, `tests/test_writing_ledger.py`
Produces:
- `LedgerRow(id: str, 종류, 구분: str, 이름: str, 값: str = "", 단위: str = "", 뜻: str = "", 수행기관: str = "", 연차: str = "", 섹션: str = "", 출처: str = "", 원문: str = "", 상태, 확인자: str = "", 확인일: str = "")`
- `next_id(rows, 종류) -> str`(지운 번호 재사용 안 함: 저장소의 최대 번호를 받는다), `add_extracted(rows, new) -> list[LedgerRow]`(같은 종류 · 같은 이름(공백 · 기호 무시)인데 값이 다르면 새 줄 상태 `충돌`, 3-7), `confirm(row, 확인자, 오늘) -> LedgerRow`(출처가 비면 ValueError)
- `ledger_exit_failures(rows) -> list[str]`: 미확인 · 충돌 0건, 확인됨인데 출처 없음 0건, 계획 줄(실행)이 1개 이상.

- [ ] 테스트: 충돌 표시, 출처 없는 확인 거부, 끝 기준 각 실패 문구, NEEDS DATA 만 남아도 통과.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 3단계 빈칸 장부 상태와 끝 기준`

### Task 3: 로컬 모델 클라이언트와 장부 추출

Files: `writing/local_model.py`(스파이크의 `LocalModel` · `PRIVATE_HOST` 를 옮김, `scripts/spike_local_draft.py` 는 여기서 import), `writing/ledger.py`, `tests/test_writing_extract.py`
Produces:
- `class NotLocal(Exception)`, `LocalModel(base_url: str, model: str, transport: httpx.BaseTransport | None = None)`: 주소 검사(아니면 `NotLocal`), Ollama `/api/chat`, `think: False`, `num_ctx 32768`, `ask(system, user) -> str`, `ask_json(system, user) -> dict`(두 번 실패면 RuntimeError)
- `class JsonModel(Protocol): def ask_json(self, system: str, user: str) -> dict`
- `extract_current(model, text, source_name) -> list[LedgerRow]`, `extract_plan(model, text, source_name) -> list[LedgerRow]`: 스파이크 프롬프트 그대로, 8000자 조각, 출처 = 파일 이름, 상태 `AI 추출 · 미확인`. id 는 호출하는 쪽이 붙인다.

- [ ] 테스트: 공인 주소(예: `https://api.example.com/v1`)면 `NotLocal`. 가짜 모델 답으로 현황 · 문제 · 계획 줄이 구분 · 출처와 함께 나온다. 빈 답 / JSON 아님 두 번이면 RuntimeError(`httpx.MockTransport`).
- [ ] 구현 → 통과, 스파이크 스크립트는 `python -m py_compile scripts/spike_local_draft.py` 통과 → 커밋 `feat(writing): 로컬 모델과 장부 추출`

### Task 4: 섹션 초안 생성

Files: `writing/draft.py`, `tests/test_writing_draft.py`
Consumes: `Section`, `LedgerRow`, `JsonModel` + `ask`, `scope_paragraph`, `checks.*`, `evidence.model.mask`
Produces:
- `SectionDraft(섹션: str, 본문: str, 잠금: bool = False, 고친사람: str = "", 생성시각: str = "", 제외: dict[str, str] = {}, 다시확인: bool = False)`
- `classify(model, reqs: dict[str,str], ledger) -> dict[str,str]`(스파이크 `classify_requirements` 를 LedgerRow 로)
- `card_sources(cases, products) -> dict[str, str]`(가린 주장 · 효과 수치 · 출처 · 대표 이름 · 한 줄 설명)
- `write_section(model, section, criteria, ledger, cards: dict[str,str]) -> SectionDraft`: 주S 가 S2 면 `scope_paragraph` 를 앞에, 아니면 제외된 요구가 있을 때 `- 제외` 블록. 프롬프트 = 스파이크 `DRAFT_RULES`(7-21 줄 뺌) + 섹션 제목 · 필수 요소 · 배정 요구 · 주S 층 기준(층1~3) · 그 섹션 장부 줄 · 고정 근거 카드. 생성 뒤 `check_citations` → `mark_unsupported`.

- [ ] 테스트(가짜 모델): 장부에 없는 숫자를 단 문장에 `NEEDS DATA(근거에 없음: …)`. 실명 허락 "아니오" 카드의 고객 이름이 프롬프트에 없다(가짜 모델이 받은 user 문자열 검사). S2 섹션 본문이 `◦ 구축 범위` 로 시작. 답이 없는 요구는 `제외` 에 이유와 함께.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 5단계 섹션 초안 생성`

### Task 5: 최소 점검과 md 내보내기

Files: `writing/review.py`, `tests/test_writing_review.py`
Produces:
- `review(drafts, toc, ledger, cards: dict[str,str], unconfirmed_cards: list[str]) -> list[Finding]`: 섹션마다 7-12(`check_citations`, 줄 번호는 섹션 안 줄), 7-19 · 7-20(`check_plan_lines`), 7-11(NEEDS DATA 줄), 내보낸 글에 7-23. 고정 근거 중 "확인 필요" 카드 수는 7-12 한 줄. 모든 Finding 에 섹션 번호(`Finding` 에 칸을 더하지 말고 `ReviewItem(섹션, code, line, message)` 를 새로).
- `export_markdown(drafts, toc, cards_used: list[CaseCard | ProductCard], 사업이름: str, 내보낸시각: str) -> str`: 목차 순서, `strip_internal_marks`, 아래에 근거 목록(번호 · 주장(가림) · 출처 · 확인 상태).

- [ ] 테스트: NEEDS DATA 줄 하나 → 7-11 하나. 장부에 없는 C- 를 가리키는 실행 줄 → 7-12. 내보낸 글에 `[근거` · `(R0` 없음. 가린 고객 이름. 섹션 순서 = 목차 순서. 초안 없는 섹션은 `NEEDS DATA(초안 없음)` 한 줄.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 7단계 최소 점검과 md 내보내기`

### Task 6: 저장소

Files: `writing/repo.py`, `tests/test_writing_repo.py`
Produces: `WritingRepo(path)`; 표 `tocs(공고ID, 범위, body)`, `ledger_rows(공고ID, 범위, id, body)`, `ledger_counters(공고ID, 범위, 종류, 최대)`, `drafts(공고ID, 범위, 섹션, body)`, `sources(공고ID, 범위, 이름, 종류, text)`. 메서드 `toc/save_toc/confirm_toc`, `rows/add_rows/update_row/delete_row`(번호 재사용 없음), `draft/drafts/save_draft`, `add_source`. 목차가 바뀌면(저장) 그 사업의 초안에 `다시확인=True`, 장부 줄이 바뀌면 그 섹션 초안에 `다시확인=True`.

- [ ] 테스트: 줄 지우고 추가해도 번호가 이어짐. 확정한 목차를 저장하면 상태가 초안으로 돌아가고 초안에 다시 확인. 사업 둘이 섞이지 않음.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 저장소`

### Task 7: API

Files: `writing/routes.py`, `web.py`(라우터 · `writing_repo` · `local_model` 인자), `tests/test_writing_api.py`
경로(접두 `/api/writing`, 기준표 미확정이면 409 `1단계 세부 기준표를 먼저 확정하세요`):

| 메서드 · 경로 | 동작 |
|---|---|
| GET `/projects` | 확정 기준표가 있는 (공고ID, 범위) 목록과 단계별 열림 여부 |
| GET/POST `/{nid}/{scope}/toc` | 없으면 `build_toc` 로 만들어 돌려줌 / POST 는 덮어쓰기 저장 |
| POST `/{nid}/{scope}/toc/confirm` | `{확정자}`, 끝 기준 실패면 422 + 목록 |
| GET `/{nid}/{scope}/ledger` | 줄 · 끝 기준 실패 목록. 목차 미확정이면 409 |
| POST `/{nid}/{scope}/ledger/files?종류=현황|계획` | 파일 올려 추출(`extract_text`, 실패 422) |
| POST `/{nid}/{scope}/ledger/rows` · PATCH `…/rows/{id}` · DELETE `…/rows/{id}` · POST `…/rows/{id}/confirm` | 사람 입력 · 고치기 · 지우기 · 확인 |
| GET `/{nid}/{scope}/drafts` | 섹션별 초안 · 열림 실패 목록(장부 · 4단계) |
| POST `/{nid}/{scope}/drafts/{섹션}/generate` | 잠금이면 409, 로컬 아님 503, 모델 실패 502 |
| PUT `/{nid}/{scope}/drafts/{섹션}` · POST `…/unlock` | 사람 저장(잠금) · 잠금 풀기 |
| GET `/{nid}/{scope}/review` · GET `…/export.md` | 점검 목록 · 내보내기 파일 |

- [ ] 테스트(TestClient, 가짜 모델, 합성 기준표 · 카드): 목차 → 확정 → 장부 사람 입력 · 확인 → 4단계 고정 → 생성 → 저장(잠금) → 다시 생성 409 → 점검 → 내보내기까지 한 줄기. 공인 주소 설정이면 생성 503.
- [ ] 구현 → 백엔드 전체 테스트 통과 → 커밋 `feat(writing): 2·3·5·7 API`

### Task 8: 화면

Files: `frontend/src/api/writing.ts`, `frontend/src/pages/writing/WritingListPage.tsx`(`/plans/write`), `frontend/src/pages/writing/WritingPage.tsx`(`/plans/write/:noticeId/:scope`, `IxStepIndicator` 다섯 칸: 2 목차 · 3 빈칸 장부 · 4 자사 근거 · 5 초안 · 7 점검), `TocStep.tsx`, `LedgerStep.tsx`, `DraftStep.tsx`, `CheckStep.tsx`, `App.tsx` · `menu.ts`(브레드크럼), `PlanWriterPage` 경로를 `/plans/write/sample` 로, `CriteriaPage` 확정 뒤 버튼 `2단계 목차로`.
- 목차: `IxGrid` 편집(번호 · 제목 · 주S · 쪽수 · 필수 요소 수), 자리 없는 요구 목록과 [봤음], [확정](확정자 입력). 끝 기준 실패는 목록으로.
- 장부: 파일 올리기(현황 · 계획), 사람 입력 행 더하기, 종류 · 상태 필터, 줄마다 [확인] · [지우기], 남은 미확인 · NEEDS DATA 수.
- 4 자사 근거: 기존 `EvidencePage` 로 가는 버튼과 끝 기준 결과만.
- 초안: 섹션 목록 + `IxTextArea` 본문, [생성](처리 중 표시, 수 분 걸린다는 안내), [저장](잠금), [잠금 풀기], 다시 확인 · 잠금 배지.
- 점검: 섹션 · 코드 · 줄 · 내용 표, 내보내기 버튼 옆에 기밀 확인 문구.
- `IxTag` 는 반드시 `IxTagGroup` 안. 인라인 style · hex 금지, 묶음마다 Primary 하나.

- [ ] `npm run build` 통과, Docker 다시 띄워 Edge 로 2 → 7 한 바퀴(합성 사업) 눌러 보기 → 커밋 `feat(frontend): 계획서 작성 2·3·5·7 화면을 API 에 잇기`

### Task 9: 초안 미리보기 (사용자 결정 2026-12-24, concept 「초안 미리보기」 · 불변 3 예외 · 6장 4)

Task 1 ~ 8 의 한 섹션 흐름을 모든 섹션에 돌린다. 끝 기준을 건너뛰지만 아무것도 확인된 값으로 저장하지 않는다.
Files: `writing/preview.py`, `writing/routes.py`, `writing/repo.py`(표 `previews(공고ID, 범위, body)` 하나, 장부 · 목차 · 초안 · 고정 근거 표는 건드리지 않음), `tests/test_writing_preview.py`, `frontend/src/pages/writing/PreviewStep.tsx`
Produces:
- `PreviewSection(섹션: str, 제목: str, 본문: str, NEEDS_DATA: int, 미확인값: int, AI기본값: int)`, `Preview(만든시각, 섹션: list[PreviewSection], 표시: Literal["미확인 초안"])`
- `build_preview(model, criteria, toc, ledger, recommend_for: Callable[[str], list[str]], cards) -> Preview`: 기준표는 최신 판(초안이어도), 목차는 저장된 것이 없으면 `build_toc`, 장부는 상태와 관계없이 `충돌` 을 뺀 전부, 근거는 R 마다 고정이 없으면 추천 1순위(`evidence.score.recommend`). 섹션마다 `write_section`. 개수: NEEDS DATA 문자열 수, 인용한 장부 줄 중 `확인됨` 이 아닌 것, 사람 대신 AI 기본값을 쓴 자리(저장 안 된 목차 섹션 · 추천으로 넣은 근거 · 미확인 기준표).
- API: POST `/{nid}/{scope}/preview`(로컬 아님 503 · 모델 실패 502) · GET `…/preview`. 기준표 미확정이어도 409 를 내지 않는다(예외는 이 경로뿐).

- [ ] 테스트(가짜 모델): 장부 비어 있으면 계획 부분이 NEEDS DATA. 미리보기 뒤 장부 상태 · 고정 근거 · 초안 표가 그대로. `export.md` 와 합격 판정에 미리보기 본문이 안 들어간다. 섹션 순서 = 목차 순서.
- [ ] 화면: 단계 표시 위에 [초안 미리보기] 버튼, 문서 전체를 섹션 순서로, 섹션마다 개수 배지 셋, 맨 위 "미확인 초안" 배지, 내보내기 버튼 없음.
- [ ] 구현 → 통과 → 커밋 `feat(writing): 초안 미리보기`

### Task 10: 문서

Files: `docs/frontend.md`(화면 목록), `docs/writing-flow.md`(구현된 단계 · 내 판단 1 ~ 9), P015 `STATUS.md` 한 줄, 기획 세션에 알림 + `sessions.md`.
- [ ] 다시 열어 읽기 → 커밋 `docs: 한 장 쓰기 흐름`
