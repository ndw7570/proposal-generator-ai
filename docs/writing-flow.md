# 계획서 작성 흐름 (8단계) - 개발 쪽 인계

기획 원본은 이 저장소 밖 P015 `plan/` 에 있다. 이 문서는 그 기획을 코드로 옮길 때의 틀, 지킬 것, 읽는 순서만 적는다. 기획과 이 문서가 다르면 기획이 이긴다.

## 읽는 순서

1. P015 `plan/specs/002-writing-flow/concept.md` - 8단계, 용어, 불변 조건 8개, 사용자 결정(6절), 범위, 결과물 합격 기준(9절)
2. 만들 단계의 `plan/specs/002-writing-flow/steps/0N-*.md` - 입력 · 규칙 · 끝 기준(체크 목록 = 수용 기준)
3. P015 `plan/v2/scoring-standard.md` - 관문 G1 ~ G5, 항목 S1 ~ S9, 세 층, 세부 기준표 틀(7장), 채점 절차(8장)
4. 4단계라면 P015 `plan/v2/evidence-design.md` (근거 카드 원본: 실적·사례 카드와 제품 카드), 7단계라면 `plan/v2/precheck-design.md` (막음 / 경고 원본)
5. 정답 세트: P015 `plan/v2/criteria/*.md` 2건(확정본)
6. 화면: P015 `design/screens.md`, 기존 기획안 `deck/report/2026-11-23-legacy-review/all-in-one/proto/00-daesang.html`(모양만), 그리드 `design/interx/grid/ixgrid-features.md`
7. 이 저장소: `docs/frontend.md`, `backend/src/notice_analyzer/web.py`(지금 API)

P015 경로의 뿌리는 `C:\ai-cortex\agent\projects\P015-proposal-generator-ai\`.

## 틀 (사용자 결정 2026-12-17, P015-003)

| 자리 | 정한 것 |
|---|---|
| 쓰는 사람 | 1인 로컬 도구. 로그인 없음. 확정 · 확인한 사람 이름은 입력 칸 |
| 저장 | SQLite 파일 하나(`backend/data/` 아래, git 제외). 지금의 공고 폴더 저장(`store.py`, `notices/<공고ID>/`)은 공고 원본 파일 자리로 그대로 둔다 |
| 백엔드 | 지금 FastAPI 앱(`notice_analyzer.web:create_app`)에 라우트를 더한다. 1단계는 기존 `POST /api/notices/{id}/analyze` 결과(채점표)를 입력으로 쓴다 |
| AI 모델 | 공고(공개 자료) 처리는 회사 승인 클라우드 모델 허용, 고객 자료(3단계)와 실명이 든 근거 카드는 로컬 모델만. 설정은 환경 변수로 나눈다(공고용 · 고객 자료용 따로). 키를 코드나 저장소에 넣지 않는다. 승인 도구 목록은 개발 전에 보안관리부서로 확인 |
| 프론트 | 작업대 한 화면(왼쪽 8단계 + 잠금 / 가운데 단계 작업 / 오른쪽 탭 「자사 자료 검색 · 심사기준 · 점검」 / 아래 이전 · 진행 n/8 · 다음). 지금 `PlanWriterPage`(5단계 예시)를 이 틀로 바꾼다. 표는 IxGrid(예: `/lab/grid`) |

## 지킬 것

- 단계 열림은 서버가 판정한다. steps 의 「끝 기준」 체크 목록이 곧 판정 함수이고 수용 테스트다.
- 숫자를 지어내지 않는다(불변 1). AI 출력에 출처가 없는 값은 NEEDS DATA 로 저장한다.
- 요구 문장 번호(R01 …)와 근거 id(DS-01, P-01, X-01, Q-01, B-01)는 고정 키다. 다시 매기지 않는다.
- 고객 자료는 기밀(S) 등급이다. 클라우드 모델 · 외부 서비스로 보내는 코드 경로가 없어야 한다(테스트로 막는다).
- 화면은 INTERX 부품과 IXDE 토큰만(`docs/frontend.md` 「지킬 것」).
- 7단계에서 내보내기를 막는 것은 형식 위반(분량, 양식 장·절과 필수 표, 필수 서류)뿐이다. 나머지는 경고이고 사람 판정이 있어야 내보낸다.
- 완성 판정은 concept 9절: 대상 · 한전 두 사업을 다시 써서 원본(66 · 41.2점) 이상 + 사람 판정 "못함" 0장.
- 만든 코드는 사람이 검토 · 시험한 뒤에만 쓴다.

## 만들 순서 (기획의 우선순위)

1단계 세부 기준표 → 4단계 자사 근거 → 7단계 제출 전 점검 → 나머지. 단계마다 `docs/superpowers/plans/` 에 구현 계획을 따로 쓴다.

순서 변경(사용자 결정 2026-12-23 · 24): 4단계 뒤에 「한 장 쓰기」(2 목차 → 3 빈칸 장부 → 5 섹션 초안 → 7 최소 점검)와 「초안 미리보기」를 먼저 만들었다. 7단계 나머지와 6 · 8단계는 그 뒤다. 계획: [2026-12-23-one-section-writing.md](superpowers/plans/2026-12-23-one-section-writing.md).

## 구현된 것 (2026-12-24)

| 단계 | 코드 | API (`/api/writing/{공고ID}/{범위}/…`) |
|---|---|---|
| 2 목차 | `writing/toc.py` | `toc` · `toc/confirm` |
| 3 빈칸 장부 | `writing/ledger.py` · `writing/local_model.py` | `ledger` · `ledger/files?종류=현황|계획` · `ledger/rows` · `ledger/rows/{id}/confirm` |
| 5 섹션 초안 | `writing/draft.py`(범위 문단 `scope.py`, 생성 직후 `checks.py` 대조) | `drafts` · `drafts/{섹션}/generate` · `drafts/{섹션}`(PUT = 사람 저장 · 잠금) · `drafts/{섹션}/unlock` |
| 7 최소 점검 | `writing/review.py`(7-11 · 7-12 · 7-19 · 7-20 · 7-23) | `review` · `export.md` |
| 초안 미리보기 | `writing/preview.py` | `preview`(POST 시작, 뒤에서 섹션마다 저장 · GET 진행) |

저장은 `data/writing.sqlite3`(git 제외, 기밀 S). 사업은 (공고ID, 범위). 모델은 `LLM_BASE_URL` 이 사내 · 로컬 주소일 때만 부르고(`LocalModel`, 아니면 503), Ollama `/api/chat` 에 `num_ctx 32768` 로 보낸다.

정한 것(계획 「내 판단」 1 ~ 9 를 따름, 기획 검토 2026-12-24 통과)
- 목차 초안은 배점 > 0 인 S 마다 섹션 하나, 2-1 기본 순서. 양식 장 · 절은 사람이 고친다.
- 빈칸은 자료 추출과 사람 입력으로 생긴다. 사람이 넣은 줄은 출처 "담당자 입력(이름)" · 확인됨.
- 섹션 초안 프롬프트에는 충돌 줄을 뺀 장부 전부를 넣는다(5-4 연결에 다른 섹션의 문제 · 실행이 필요). 그래서 장부가 바뀌면 모든 초안에 「다시 확인」.
- 사업 구상(계획 · 실행)이 없으면 배정 요구는 모델을 부르지 않고 모두 제외, 범위 문단 「포함」은 `NEEDS DATA(사업 구상 없음)`.
- 잠금은 섹션 단위.
- 자료 파일은 pdf · hwp · hwpx · txt · md. docx · xlsx 는 아직 못 읽는다(422).
- 미리보기: 최신 기준표(초안이어도), 저장된 목차가 없으면 기본 목차, 장부는 충돌만 빼고 상태와 관계없이, 근거는 고정이 없으면 추천 1순위. 결과는 `previews` 표에만 남고 장부 · 고정 근거 · 초안 · 내보내기는 건드리지 않는다. 개수: NEEDS DATA 문자열 수, 인용한 장부 줄 중 확인됨이 아닌 것, AI 기본값(저장 안 된 목차 1 + 미확정 기준표 1 + 추천으로 넣은 근거 수).

