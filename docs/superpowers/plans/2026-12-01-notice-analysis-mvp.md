# 공고 분석 MVP (채점 기준 추출) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 업로드한 공고문·첨부(pdf/hwpx/hwp/zip)에서 채점 기준(평가항목·배점)을 찾아 로컬 LLM 으로 구조화하고 로컬 웹페이지에 보여 준다.

**Architecture:** 파일 → 압축 해제 → 글자 추출 → 키워드 후보 구간 → LLM 판정·구조화 → 배점 합 검증, 의 직선 파이프라인. 각 단계는 순수 함수 모듈이고 LLM 만 `LLMClient` 프로토콜 뒤에 둔다(테스트는 가짜 클라이언트). FastAPI 가 파이프라인을 감싼다.

**Tech Stack:** Python 3.12, FastAPI + uvicorn + python-multipart, PyMuPDF(`pymupdf`), olefile, httpx, pydantic v2, pytest.

**Spec:** `C:\ai-cortex\agent\projects\P015-proposal-generator-ai\plan\specs\001-notice-analysis\spec.md`

## Global Constraints

- 저장소 루트: `C:\ai-cortex\agent\projects\P015-proposal-generator-ai\development\source\proposal-generator-ai` (이하 `./`). 패키지 `src/notice_analyzer/`, src 레이아웃.
- 가상환경 `./.venv`. 명령은 `.venv/Scripts/python -m pytest` 형태(Windows Git Bash).
- LLM 은 OpenAI 호환 `POST {LLM_BASE_URL}/chat/completions` 만. 설정은 `.env`: `LLM_BASE_URL`(예 `http://localhost:11434/v1`), `LLM_MODEL`, `LLM_API_KEY`(선택), `LLM_TIMEOUT`(초, 기본 120). 외부 클라우드 LLM 기본값 금지.
- 웹 포트 고정 **8015**, `127.0.0.1` 에만 바인딩.
- 유형 코드: `A` 사업계획서 평가표, `B` 정량 배점표, `C` 융자 신용평가표, `D` 언급만, `E` 없음. 화면 표기도 이 이름 그대로.
- 출력 JSON 키는 스펙의 한글 키(`유형`, `평가단계`, `총점`, `항목`, `대항목`, `배점`, `방식`, `세부`, `내용`, `척도`, `정량기준`, `가점`, `감점`, `출처`, `파일`, `근거`).
- 테스트 픽스처에 실명·전화·이메일을 넣지 않는다(원문에서 따올 때 `○○○`, `000-0000-0000` 으로 가린다).
- 커밋만, `git push` 금지. 커밋 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **zip 안 한글 파일명이 CP949** 로 들어 있어 `â€¦` 식으로 깨짐 → 원래 한글 이름으로 풀려야 한다. (Task 1 테스트)
2. **배포용(암호화) hwp / 글자 없는 이미지 pdf** → 예외로 죽지 않고 파일 상태에 사유(`암호화 문서`, `글자 없음`)가 찍혀야 한다. (Task 2 테스트)
3. **LLM 이 JSON 이 아닌 답, ```json 펜스, 잘린 JSON** 을 줌 → 펜스는 벗겨 읽고, 못 읽으면 그 구간만 `판정실패` 로 두고 나머지는 계속. (Task 4 테스트)
4. **26쪽 이상 긴 문서에 키워드가 수십 번** 나옴 → 후보는 겹치면 합치고 파일당 최대 `MAX_CANDIDATES=4`, 구간당 최대 `WINDOW_CHARS=3500` 자로 잘라 작은 로컬 모델 컨텍스트를 넘지 않는다. (Task 3 테스트)
5. **같은 평가표가 hwp 와 pdf 로 둘 다 첨부**(표본 126831) → 결과에 같은 표가 두 번 나오지 않는다(대항목 이름·배점 목록이 같으면 하나로). (Task 5 테스트)

---

### Task 1: 프로젝트 뼈대 + 압축 해제

**Files:**
- Create: `pyproject.toml`, `.gitignore`(`.venv/`, `.env`, `__pycache__/`, `tests/fixtures/real/`, `uploads/`), `.env.example`, `src/notice_analyzer/__init__.py`, `src/notice_analyzer/unpack.py`
- Test: `tests/test_unpack.py`

**Interfaces:**
- Produces: `unpack_uploads(paths: list[Path], workdir: Path) -> list[Path]` - zip 은 `workdir/<zip이름>/` 에 풀어 안의 파일 경로를, 나머지는 그대로 돌려준다. 중첩 zip 은 한 단계만(안쪽 zip 은 파일로 남김). zip 이 아닌 파일 순서는 입력 순서 유지.

- [ ] **Step 1: 뼈대** - `pyproject.toml` 에 의존성(fastapi, uvicorn, python-multipart, pymupdf, olefile, httpx, pydantic>=2) 과 dev(pytest), `[tool.pytest.ini_options] pythonpath=["src"]`. `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`.
- [ ] **Step 2: 실패 테스트**

```python
def test_plain_file_passthrough(tmp_path): ...  # a.pdf → [a.pdf]
def test_zip_extracts_cp949_korean_name(tmp_path):
    # zipfile 로 flag_bits 의 UTF-8 비트(0x800) 없이 "공고문.hwp".encode("cp949") 이름을 써 넣는다
    out = unpack_uploads([z], tmp_path / "w")
    assert [p.name for p in out] == ["공고문.hwp"]
def test_zip_utf8_name_kept(tmp_path): ...       # UTF-8 비트 있는 이름은 그대로
def test_zip_slip_blocked(tmp_path):
    # 항목 이름 "../evil.txt" → 결과에 없고 workdir 밖에 파일이 생기지 않는다
def test_nested_zip_one_level(tmp_path): ...     # outer.zip 안 inner.zip 은 풀지 않고 파일로 반환
```

- [ ] **Step 3: 실행 → FAIL** `.venv/Scripts/python -m pytest tests/test_unpack.py -v`
- [ ] **Step 4: 구현** - UTF-8 비트가 없으면 `info.filename.encode("cp437").decode("cp949", "replace")`. 대상 경로를 `resolve()` 해서 `workdir` 하위가 아니면 건너뜀. 디렉터리 항목 무시.
- [ ] **Step 5: 실행 → PASS**
- [ ] **Step 6: 커밋** `git add -A && git commit -m "feat: project skeleton and zip unpack with cp949 names"`

### Task 2: 글자 추출 (pdf / hwpx / hwp)

**Files:**
- Create: `src/notice_analyzer/extract.py`
- Test: `tests/test_extract.py`, 선택 실데이터 `tests/fixtures/real/`(git 제외)

**Interfaces:**
- Produces: `@dataclass ExtractResult: text: str | None; status: str` - status 는 `ok` / `건너뜀(.확장자)` / `암호화 문서` / `글자 없음` / `오류: <예외이름>`.
- Produces: `extract_text(path: Path) -> ExtractResult` (예외를 밖으로 던지지 않는다).
- 이식 원본: `C:\tmp\bz_scripts\sample_download.py` 의 `text_pdf`, `text_hwpx`, `text_hwp`, `_hwp_para_text`(서로게이트 쌍 수정판). 20건 표본에서 실패 0건 확인된 코드.

- [ ] **Step 1: 실패 테스트**

```python
def test_pdf_text(tmp_path):        # pymupdf 로 "평가항목 배점" 한 쪽 PDF 생성 → "평가항목" in text, status "ok"
def test_pdf_without_text(tmp_path):# 빈 페이지 PDF → status "글자 없음", text None
def test_hwpx_text(tmp_path):       # zip 에 Contents/section0.xml(<hp:p><hp:t>배점</hp:t></hp:p>) → "배점" in text
def test_hwp_para_text_controls():
    # 바이트: "가" + 확장컨트롤(0x0002 + 7 wchar) + "나" + 0x000D + 서로게이트쌍 U+1F600
    assert _hwp_para_text(buf) == "가나\n😀"
def test_hwp_encrypted_flag(tmp_path, monkeypatch):
    # olefile.OleFileIO 를 가짜로 바꿔 FileHeader 36바이트째 flags=0x04 → status "암호화 문서"
def test_unknown_ext(tmp_path):     # a.png → status "건너뜀(.png)"
def test_broken_file_no_raise(tmp_path): # 깨진 .pdf → status startswith "오류:"
@pytest.mark.skipif(not REAL.exists(), reason="실데이터 없음")
def test_real_samples():            # tests/fixtures/real/*.hwp|hwpx|pdf 모두 status "ok" 이고 100자 이상
```

- [ ] **Step 2: 실행 → FAIL** `.venv/Scripts/python -m pytest tests/test_extract.py -v`
- [ ] **Step 3: 구현** - 확장자 분기. pdf 는 전 페이지 텍스트가 공백뿐이면 `글자 없음`. hwp 는 FileHeader flags 비트 0x04 면 `암호화 문서`, 0x01 이면 `zlib.decompress(data, -15)`, 레코드 tag 67 만 모은다.
- [ ] **Step 4: 실행 → PASS** (실데이터 테스트는 skip 이어도 됨)
- [ ] **Step 5: 실데이터 확인** - `C:\tmp\bz_sample\files\PBLN_000000000127380\*.hwp`, `...126831\붙임1*.pdf`, `...125582\*.hwpx` 를 `tests/fixtures/real/` 에 복사 후 `pytest -k real` PASS
- [ ] **Step 6: 커밋** `git commit -m "feat: text extraction for pdf/hwpx/hwp"`

### Task 3: 채점표 후보 구간 찾기

**Files:**
- Create: `src/notice_analyzer/detect.py`, `tests/fixtures/text/smartfactory_127380.txt`, `techup_126831.txt`, `overseas_125582.txt`
- Test: `tests/test_detect.py`

**Interfaces:**
- Produces: `@dataclass Candidate: file: str; start: int; text: str; score: int`
- Produces: `find_candidates(file: str, text: str) -> list[Candidate]` - 점수 내림차순, 최대 `MAX_CANDIDATES = 4`, 각 `len(text) <= WINDOW_CHARS = 3500`.
- 키워드 `KEYWORDS = ["평가항목","평가지표","평가기준","심사항목","심사기준","선정기준","배점","평가표"]`, 각 글자 사이 `\s*` 허용.
- 픽스처: `C:\tmp\bz_sample\files\<ID>\*.txt` 에서 키워드 앞 2000자~뒤 4000자를 잘라 이름·전화·이메일을 가려 저장.

- [ ] **Step 1: 실패 테스트**

```python
def test_spaced_keyword_found():   # "평 가 항 목 배 점" 포함 텍스트 → 후보 1개 이상
def test_smartfactory_window_has_table():
    c = find_candidates("a.hwp", load("smartfactory_127380.txt"))[0]
    assert "스마트공장 구축 필요성" in c.text and "총 점" in c.text
def test_techup_window():          # 첫 후보에 "과제 수행 역량" 과 "파급효과" 포함
def test_no_keyword_returns_empty():  # load("overseas_125582.txt") → []
def test_many_hits_capped():       # 키워드 50번 흩뿌린 6만자 → len <= 4, 모두 len(text) <= 3500
def test_overlapping_windows_merged(): # 200자 간격 키워드 3개 → 후보 1개
```

- [ ] **Step 2: 실행 → FAIL**
- [ ] **Step 3: 구현** - 매치 위치마다 `[pos-500, pos+3000)` 창, 겹치면 합친 뒤 3500자로 자름. score = 창 안 키워드 매치 수 + 2자리 이하 숫자 토큰 수//5. 표가 문서 뒤 "붙임" 에 몰리는 표본 특성상 뒤쪽 동점은 뒤를 우선.
- [ ] **Step 4: 실행 → PASS**
- [ ] **Step 5: 커밋** `git commit -m "feat: rubric candidate detection with spaced keywords"`

### Task 4: 채점표 모델 + 검증 + LLM 구조화

**Files:**
- Create: `src/notice_analyzer/rubric.py`, `src/notice_analyzer/llm.py`, `src/notice_analyzer/config.py`
- Test: `tests/test_rubric.py`, `tests/test_llm.py`

**Interfaces:**
- Consumes: `Candidate` (Task 3) - `file`, `text` 를 프롬프트와 `출처.파일` 에 쓴다.
- Produces (`rubric.py`, pydantic, 필드 alias = 스펙 한글 키, `populate_by_name=True`):
  `Detail(내용: str, 배점: float | None)`, `Item(대항목: str, 배점: float | None, 방식: str = "", 세부: list[Detail] = [])`,
  `Rubric(유형: Literal["A","B","C","D","E","판정실패"], 평가단계: str = "", 총점: float | None = None, 항목: list[Item] = [], 척도: str = "", 정량기준: list[str] = [], 가점: list[str] = [], 감점: list[str] = [], 출처: Source)`, `Source(파일: str, 근거: str = "")`.
- Produces: `validate_rubric(r: Rubric) -> list[str]` - 경고 문구 목록. A·B 만 검사.
- Produces (`llm.py`): `class LLMClient(Protocol): def complete(self, system: str, user: str) -> str`; `OpenAICompatClient(base_url: str, model: str, api_key: str | None = None, timeout: float = 120)`; `parse_json_reply(reply: str) -> dict` (실패 시 `ValueError`); `analyze_candidate(client: LLMClient, cand: Candidate) -> Rubric`.
- Produces (`config.py`): `Settings` (`llm_base_url`, `llm_model`, `llm_api_key`, `llm_timeout`) - `.env` 를 표준 라이브러리로 읽음(키=값), 환경변수가 이김.

- [ ] **Step 1: 실패 테스트 (rubric)**

```python
def test_valid_smartfactory_no_warning():  # 항목 30/35/15/20, 세부 합 일치, 총점 100 → []
def test_detail_sum_mismatch():  # 대항목 30, 세부 15+10 → ["'…' 세부 합 25 ≠ 배점 30"]
def test_item_sum_mismatch_default_100():  # 총점 None, 항목 합 90 → ["대항목 합 90 ≠ 총점 100"]
def test_type_d_e_not_validated(): # 유형 "E", 항목 없음 → []
def test_korean_keys_roundtrip():  # Rubric.model_validate(스펙 예시 JSON).model_dump(by_alias=True) 의 키가 한글
```

- [ ] **Step 2: 실패 테스트 (llm)**

```python
def test_parse_plain_json(): ...
def test_parse_fenced_json():   # "설명...\n```json\n{...}\n```" → dict
def test_parse_garbage_raises():# "모르겠습니다" → ValueError
def test_analyze_with_fake_client():
    # FakeClient.complete 가 스마트공장 정답 JSON 문자열을 반환 → Rubric.유형 == "A", 대항목 4개, 출처.파일 == cand.file
def test_analyze_bad_reply_marks_failed():  # FakeClient 가 "죄송" → 유형 "판정실패", 출처.근거 에 원 답 앞 200자
def test_openai_compat_request_shape(httpx_mock 대신 httpx.MockTransport):
    # POST {base}/chat/completions, body.model == 설정값, messages[0].role == "system", temperature == 0
```

- [ ] **Step 3: 실행 → FAIL** `.venv/Scripts/python -m pytest tests/test_rubric.py tests/test_llm.py -v`
- [ ] **Step 4: 구현** - 프롬프트(`llm.py` 상수 `SYSTEM_PROMPT`)에 들어갈 것: 유형 A~E 정의(스펙 그대로), 출력은 JSON 한 개만, 스펙의 출력 예시, "원문에 없는 배점을 지어내지 말고 모르면 null", 근거(원문 인용 300자 이내). `response_format` 은 보내지 않는다(로컬 서버마다 지원이 달라서). `parse_json_reply` 는 펜스 제거 → 첫 `{` 부터 짝 맞는 `}` 까지.
- [ ] **Step 5: 실행 → PASS**
- [ ] **Step 6: 커밋** `git commit -m "feat: rubric model, validation and local LLM structuring"`

### Task 5: 파이프라인

**Files:**
- Create: `src/notice_analyzer/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `unpack_uploads`, `extract_text`, `find_candidates`, `analyze_candidate`, `validate_rubric`.
- Produces: `FileStatus(파일: str, 상태: str, 후보수: int)`, `RubricResult(채점표: Rubric, 경고: list[str])`, `AnalysisReport(파일들: list[FileStatus], 결과: list[RubricResult])` (pydantic, 한글 alias).
- Produces: `analyze_files(paths: list[Path], client: LLMClient, workdir: Path) -> AnalysisReport` - 결과는 A, B 먼저, 그다음 C, D. E·판정실패는 결과에서 빼고 파일 상태에만 남긴다(`상태` 예: `ok · 판정 E`). 같은 표 중복 제거 키 = (유형, 대항목·배점 튜플).

- [ ] **Step 1: 실패 테스트**

```python
def test_one_bad_file_does_not_stop_others(tmp_path):  # 깨진 pdf + 정상 hwpx(키워드 있음) → 파일 2개 상태, 결과 1개
def test_duplicate_table_hwp_and_pdf_merged(tmp_path): # 같은 답을 주는 FakeClient, 파일 2개 → 결과 1개
def test_no_candidates_skips_llm(tmp_path):            # 키워드 없는 hwpx → FakeClient 호출 0회, 상태 "ok · 후보 없음"
def test_order_a_before_c(tmp_path): ...
```

- [ ] **Step 2: 실행 → FAIL** / **Step 3: 구현** / **Step 4: 실행 → PASS**
- [ ] **Step 5: 커밋** `git commit -m "feat: analysis pipeline across uploaded files"`

### Task 6: 웹 API + 화면

**Files:**
- Create: `src/notice_analyzer/web.py`, `src/notice_analyzer/static/index.html`, `README.md`
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: `analyze_files`, `Settings`, `OpenAICompatClient`.
- Produces: `create_app(client: LLMClient | None = None) -> FastAPI` (None 이면 Settings 로 `OpenAICompatClient` 생성). 라우트 `GET /` → index.html, `POST /api/analyze` (multipart `files`) → `AnalysisReport.model_dump(by_alias=True)`, `GET /api/health` → `{"llm": base_url, "model": model}`.
- 실행: `.venv/Scripts/python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015` (`app = create_app()` 은 모듈 끝에서 지연 생성해 테스트가 설정 없이 import 되게).

- [ ] **Step 1: 실패 테스트** (FastAPI `TestClient`, FakeClient 주입)

```python
def test_index_served():           # GET / → 200, "공고 분석" in text
def test_analyze_endpoint():       # hwpx 하나 업로드 → 200, json["결과"][0]["채점표"]["유형"] == "A"
def test_upload_saved_under_temp_and_cleaned(): # 요청 후 임시 작업 폴더가 지워진다
def test_rejects_over_50mb():      # 합계 50MB 초과 → 413
```

- [ ] **Step 2: 실행 → FAIL**
- [ ] **Step 3: 구현** - 업로드는 `tempfile.TemporaryDirectory()` 안에서만 처리(서버에 남기지 않음). 파일명은 `Path(name).name` 만 사용. 화면: 끌어놓기 영역, 처리 중 표시, 파일별 상태 표, 채점표마다 표(대항목·배점·세부·배점) + 경고 노란 줄 + 근거 접기, "JSON 내려받기" 버튼(Blob). 외부 CDN 없이 순수 HTML/JS.
- [ ] **Step 4: 실행 → PASS**
- [ ] **Step 5: README** - 설치, `.env` 설정(Ollama 예: `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=<모델명>`), 실행, 한계(OCR 없음, 암호화 hwp 미지원).
- [ ] **Step 6: 커밋** `git commit -m "feat: local web page for notice analysis"`

### Task 7: 실데이터 수용 확인 (로컬 LLM 필요)

**Files:**
- Create: `scripts/acceptance.py`, `docs/acceptance-2026-12.md`

**Interfaces:**
- Consumes: `analyze_files`, `Settings`.

- [ ] **Step 1:** `scripts/acceptance.py <폴더...>` - 폴더별 `analyze_files` 실행, 유형·대항목·배점·경고를 표로 출력.
- [ ] **Step 2:** 로컬 LLM 이 떠 있으면 표본 127380, 126831, 128120, 125582 폴더(`C:\tmp\bz_sample\files\PBLN_…`)로 실행. 기대: 127380 → A, 대항목 [구축 필요성 30, 지원 적정성 35, 공급기업 역량 15, 도입기업 역량 20]; 126831 → A, [기업 현황 10, 거래 관계 15, 과제 수행 역량 65, 파급효과 10]; 128120 → A(소계 40 사업성 평가 포함); 125582 → 결과 없음.
- [ ] **Step 3:** 결과를 `docs/acceptance-2026-12.md` 에 기록(모델명, 일치/불일치). 로컬 LLM 이 없으면 "미실행" 으로 적고 멈춘다.
- [ ] **Step 4: 커밋** `git commit -m "docs: acceptance run on sample notices"`
