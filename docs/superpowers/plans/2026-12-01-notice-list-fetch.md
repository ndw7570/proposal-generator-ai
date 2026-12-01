# 공고 목록 → 가져오기 → 채점표 분석 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** 화면을 열면 기업마당 공고 목록이 뜨고, 공고를 클릭해 [가져오기]를 누르면 공고문·첨부가 자동 저장되며, [채점표 분석하기]를 누르면 저장된 파일을 분석해 보여 준다.

**Architecture:** `bizinfo.py`(API 목록 → `Notice` 모델), `store.py`(공고별 폴더에 파일·메타·분석결과 저장), `web.py` 에 목록/가져오기/분석 API 추가, `index.html` 을 목록+상세 2단 화면으로. 분석은 기존 `analyze_files` 재사용.

**Tech Stack:** 기존과 같음(FastAPI, httpx, pydantic).

**Spec:** `plan/specs/001-notice-analysis/spec.md` + 사용자 요구(2026-12-01): "목록 클릭 → 가져오기 누르면 알아서 저장 → 채점표 분석하기 누르면 파싱". 스펙의 "API 자동 수집은 범위 밖" 을 이 요구가 대체한다.

## Global Constraints

- 기업마당 API: `GET https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do?crtfcKey=&dataType=json&searchCnt=0`, 응답 `{"jsonArray":[...]}`, 키 오류는 200 + `{"reqErr": "..."}`(실측).
- 공고 파일: `printFileNm`/`printFlpthNm`(공고문 1개), `fileNm`/`flpthNm`(기타 첨부, `@` 구분).
- 키는 `.env` 의 `BIZINFO_API_KEY`. 화면 코드·응답에 키를 넣지 않는다. 오류 메시지에 URL(키 포함)을 싣지 않는다.
- 저장 위치 `DATA_DIR`(기본 `./data`, git 제외) 아래 `notices/<공고ID>/`. 공고ID 는 `^PBLN_\d+$` 만 허용(경로 조작 방지).
- 파일 하나 50MB 상한, 스트리밍으로 받는다. 내려받기 주소는 토큰이 만료될 수 있으므로 [가져오기] 때 목록을 새로 불러 최신 주소를 쓴다.
- 목록은 메모리에 10분 캐시. 기본 필터: 금융 제외, 최신(등록일) 순.
- 기존 업로드 분석(`/api/analyze`)은 "직접 올리기" 탭으로 유지.

## Review Focus

1. API 키 오류·네트워크 오류 → 목록 자리에 사유 표시, 500 아님. (Task 1, 3)
2. 첨부 이름이 비었거나 같은 이름이 둘 → 덮어쓰지 않고 둘 다 저장. (Task 2)
3. 내려받기 중 한 파일이 실패 → 나머지는 저장되고 실패 파일은 사유와 함께 표시. (Task 2)
4. 가져오기 전에 분석을 누름 / 없는 공고ID → 400/404 와 안내 문구. (Task 3)
5. `../` 같은 공고ID → 거부(400). (Task 2, 3)

---

### Task 1: 기업마당 목록 클라이언트

**Files:** Create `src/notice_analyzer/bizinfo.py`, Modify `src/notice_analyzer/config.py`(`bizinfo_api_key`, `data_dir`), Test `tests/test_bizinfo.py`

**Interfaces:**
- `RemoteFile(이름: str, 주소: str, 구분: Literal["공고문","첨부"])`
- `Notice(공고ID, 공고명, 대분류, 중분류, 대상, 소관기관, 수행기관, 신청기간, 등록일, 상세링크: str, 요약: str, 파일: list[RemoteFile])`
- `class BizinfoError(Exception)`
- `BizinfoClient(api_key: str, transport=None, timeout=60)`; `.fetch_all() -> list[Notice]`(등록일 내림차순)
- `filter_notices(items, q: str = "", field: str = "", exclude_finance: bool = True) -> list[Notice]`

- [ ] 실패 테스트: 필드 매핑, `@` 분리(이름·주소 개수 다르면 짧은 쪽), 공고문이 첫 파일, 요약 HTML 제거, `reqErr` → `BizinfoError("API 거부: …")`, HTTP 500 → `BizinfoError` 메시지에 키 없음, 정렬, 필터(q 는 공고명·기관, field 대분류, 금융 제외)
- [ ] 구현 → PASS → 커밋

### Task 2: 공고 저장소

**Files:** Create `src/notice_analyzer/store.py`, Test `tests/test_store.py`

**Interfaces:**
- `NoticeStore(root: Path, http: httpx.Client | None = None, max_file_bytes=50MB)`
- `.saved_ids() -> set[str]`, `.save(notice: Notice) -> SaveResult(저장: list[str], 실패: list[tuple[str,str]])`, `.files(notice_id) -> list[Path]`, `.meta(notice_id) -> dict | None`, `.save_result(notice_id, report: dict)`, `.load_result(notice_id) -> dict | None`
- `valid_id(notice_id) -> bool`, 잘못된 ID 는 `ValueError`

- [ ] 실패 테스트: MockTransport 로 2파일 저장 + meta.json, 같은 이름 둘 → `2_이름` 식으로 둘 다, 빈 이름 → `파일1` 등, 한 파일 404 → 나머지 저장·실패 목록, 50MB 상한(작게 주입) 초과 → 실패·부분파일 없음, `../x` → ValueError, 결과 저장/불러오기
- [ ] 구현 → PASS → 커밋

### Task 3: 웹 API

**Files:** Modify `src/notice_analyzer/web.py`, Test `tests/test_web_notices.py`

**Interfaces:** `create_app(client=None, tmp_root=None, max_bytes=…, bizinfo=None, store=None)`
- `GET /api/notices?q=&field=&exclude_finance=true&refresh=false` → `{"공고": [Notice + "저장됨": bool], "전체": n}` / 실패 시 502 + 사유
- `GET /api/notices/{id}` → `{"공고": Notice|None, "저장파일": [...], "결과": report|None}`
- `POST /api/notices/{id}/fetch` → 최신 목록에서 찾아 저장 → `SaveResult`; 목록에 없으면 404
- `POST /api/notices/{id}/analyze` → 저장 파일 분석 + 결과 저장 → report; 저장 안 됐으면 400
- 잘못된 ID → 400

- [ ] 실패 테스트(가짜 bizinfo·LLM·MockTransport) → 구현 → PASS → 커밋

### Task 4: 화면

**Files:** Modify `src/notice_analyzer/static/index.html`, `README.md`, `.env.example`, `.gitignore`(`data/`)

- [ ] 탭 [공고 목록 | 직접 올리기]. 목록: 검색창, 대분류 선택, 금융 제외 체크, 표(공고명·분야·기관·신청기간·저장됨). 클릭 → 오른쪽 상세(요약, 파일 목록, [가져오기], [채점표 분석하기], 결과 표). 저장된 결과가 있으면 바로 표시.
- [ ] `test_index_served` 에 "공고 목록", "가져오기", "채점표 분석하기" 문구 확인 추가 → PASS
- [ ] 실제 API·LLM 으로 공고 1건 목록→가져오기→분석 확인 → 커밋
