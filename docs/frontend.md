# 프론트엔드 (frontend/)

React 19 + Vite + TypeScript. 화면 부품은 INTERX 디자인 부품 `@interx/react-components` 0.1.76 (IXDE 기반)을 쓴다.
부품 목록·화면 규칙은 `node_modules/@interx/react-components/AGENTS.md`(원본) 와 P015 `design/interx/catalog.md` 에 있다.

## 실행

백엔드(8015)를 먼저 띄운다. 프론트 개발 서버가 `/api` 를 백엔드로 넘긴다(`vite.config.ts` proxy).

```bash
.venv/Scripts/python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
cd frontend
npm install
npm run dev
```

http://localhost:5173 에서 연다. `npm install` 은 사내 npm 저장소(`@interx` → `https://dist.interx.ai/npm/`) 인증이 사용자 `.npmrc` 에 있어야 한다.

`npm run build` 는 타입 검사 후 `frontend/dist/` 에 만든다.

### Docker 로 띄우기

`frontend/dist/` 를 먼저 빌드한 뒤 저장소 뿌리에서 `docker compose -p p015 up -d --build`. http://127.0.0.1:8090 (이 PC 에서만). 백엔드 컨테이너는 `backend/data/`(기밀 자료 포함)와 `backend/.env`(키)를 이미지에 넣지 않고 연결만 한다(`docker-compose.yml`, `.dockerignore`). 프론트는 nginx 가 `dist` 를 내고 `/api` 를 백엔드로 넘긴다(`docker/nginx.conf`). 사내 npm 인증이 이미지 빌드에 필요 없도록 프론트는 로컬 빌드 결과만 복사한다. 끄기: `docker compose -p p015 down`. 내부 네트워크는 `10.250.15.0/24` 로 고정했다. Docker 가 자동으로 `192.168.0.0/20` 을 잡으면 사내 모델 서버(192.168.0.x)와 겹쳐 백엔드가 모델을 못 부른다(ConnectError, No route to host).

## 목업 (예시 데이터 모드)

```bash
cd frontend
npm run build:mockup
```

`VITE_MOCK=1`(`.env.mock`)로 빌드해 백엔드 없이 예시 데이터로 돈다. CSS·글꼴·JS 를 모두 넣은 HTML 한 파일을 P015 `design/mockup/index.html` 에 쓴다(약 8MB). 목업은 주소창을 쓰지 않는 메모리 라우터라 `index.html#/notices` 처럼 `#` 뒤 경로로 첫 화면을 고른다.

## 구조

| 위치 | 내용 |
|---|---|
| `src/main.tsx` | IXDE CSS 한 줄 import, Provider(화면 모드·대화상자·토스트), 라우터 |
| `src/app/AppShell.tsx` | 앱 셸: `IxLayout` + `IxGnb` + `IxHeader` + 브레드크럼 |
| `src/app/menu.ts` | GNB 메뉴 데이터와 브레드크럼 계산. 새 화면은 여기와 `App.tsx` 라우트에 한 줄씩 |
| `src/app/useInternalLinks.ts` | GNB·브레드크럼이 그리는 `<a href>` 를 새로고침 없이 라우터 이동으로 바꾼다 |
| `src/api/` | 백엔드 호출(`notices.ts`, 타입 `types.ts`). 실패하면 `ApiError` 를 던진다. `VITE_MOCK=1` 이면 `mock/server.ts` 가 대신 답한다 |
| `src/api/planning.ts` | 백엔드가 아직 없는 기능(F6 · F7 ~ F14 · F19)의 예시 데이터 |
| `src/components/` | INTERX 부품을 조합한 앱 공용 부품(`RubricCard` · `FileStatusCard` · `AnalyzeControls` · `VerdictBadge` · `PreviewNotice`) |
| `src/pages/` | 화면 13개. 그리드 기능 모음: `GridLabPage`(예시 데이터 `src/api/gridSamples.ts`). 실제 API: `NoticesPage` · `NoticeDetailPage` · `UploadAnalysisPage` · `CriteriaPage`(세부 기준표, `/plans/criteria/:noticeId`, 메뉴 없이 공고 상세에서 들어감, API `src/api/criteria.ts`) · `EvidencePage`(4단계 자사 근거, `/plans/evidence/:noticeId/:scope`, 확정한 기준표 화면의 [4단계 자사 근거로]에서 들어감, API `src/api/evidence.ts`, 처음 카드는 `backend/scripts/import_evidence.py`) · `EvidenceCardsPage`(근거 카드 관리, `/evidence/cards`, 메뉴 「지식 › 근거 카드」: 대표 이름 · 연결 사례 · 확인 상태 · 실명 허락 한 행 편집, 다시 넣기 충돌 고르기(스펙 4-8)). `WritingListPage`(`/plans/write`, 기준표가 있는 사업 목록) · `WritingPage`(`/plans/write/:noticeId/:scope`, `src/pages/writing/`: 2 목차 · 3 빈칸 장부 · 4 자사 근거(EvidencePage 로 이동) · 5 초안 · 7 점검 단계와 [초안 미리보기], API `src/api/writing.ts`, 확정한 기준표 화면의 [2단계 목차로]에서도 들어감). 예시 데이터: `DashboardPage` · `PlanWriterPage`(`/plans/write/sample`, 목업 빌드에서는 `/plans/write`) · `PreScorePage` · `KnowledgePage`. 화면 설계서는 P015 `design/screens.md` |
| `src/styles/app.css` | 배치용 클래스만(IXDE 토큰 사용) |
| `scripts/copy-ix-mode-init.mjs` | `dev`·`build` 전에 패키지의 `ix-mode-init.js` 를 `public/` 으로 복사(화면 모드 깜빡임 방지, git 제외) |
| `scripts/inline-mockup.mjs` | 목업 빌드 결과를 HTML 한 파일로 합친다 |

## 지킬 것 (AGENTS.md 요약)

- 인라인 `style`·hex 색 금지, 색은 IXDE 토큰.
- 쪽 구성은 (옵션 바) → 카드. `IxPageHeader` 를 쓰지 않고 화면 제목은 브레드크럼이 맡는다.
- action group 마다 Primary 버튼은 하나. 옵션 바 컨트롤은 `xsmall`.
- `@interx/react-pdf` 는 GPL-2.0(글꼴 예외) 글꼴을 포함하므로 보안관리부서 승인 전에는 넣지 않는다.
