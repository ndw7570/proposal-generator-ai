# 1단계 세부 기준표 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 공고 하나와 신청 범위 하나에 대해 세부 기준표 초안을 AI로 만들고, 사람이 고쳐 확정하는 백엔드 API와 화면을 만든다.

**Architecture:** 백엔드에 `notice_analyzer/criteria/` 패키지를 더한다. 이 패키지는 모델, md 읽기, SQLite 저장, AI 초안, 품질 측정, 라우트로 나뉜다. 기존 FastAPI 앱(`create_app`)에 라우트를 붙이고, 기존 공고 저장소와 채점표 분석 결과를 입력으로 쓴다. 프론트에는 기준표 화면 하나(`/plans/criteria`)를 더한다. 8단계 작업대 틀은 다음 계획에서 이 화면을 끼워 넣는다.

**Tech Stack:** Python 3.12, FastAPI, pydantic 2, sqlite3(표준 라이브러리), pytest / React 19, TypeScript, @interx/react-components 0.1.76(IxGrid)

**Spec:** P015 `plan/specs/002-writing-flow/steps/01-notice-criteria.md`, `concept.md`, `plan/v2/scoring-standard.md` 7장, 이 저장소 `docs/writing-flow.md`. P015 뿌리 = `C:\ai-cortex\agent\projects\P015-proposal-generator-ai\`

## Global Constraints

- 테스트 실행: `cd backend && ../.venv/Scripts/python -m pytest -q`. 주석을 쓰지 않는다. 조용히 실패하지 않는다(예상 밖이면 예외 또는 4xx 응답).
- 데이터 필드 이름은 기존 코드처럼 한글 키다(`rubric.py` 와 같은 방식).
- 항목은 `S1`~`S9`, 관문은 `G1`~`G5`, 요구 문장 번호는 `R01` 형식(두 자리, 100번부터 세 자리). 한 번 붙인 번호는 다시 매기지 않는다.
- 배점 합계 100 판정의 허용 오차는 ±0.05(한전 확정본이 26.7 + 23.3 + … 소수다).
- 공고용 AI 설정: `CRITERIA_LLM_BASE_URL` / `CRITERIA_LLM_MODEL` / `CRITERIA_LLM_API_KEY`. 비어 있으면 `LLM_*`(로컬)을 쓰고, 이때는 항목별 층 기준(1-7)을 AI가 쓰지 않는다(1-12). 키는 환경 변수와 `.env` 로만 받는다.
- SQLite 파일: `{DATA_DIR}/criteria.sqlite3`(`backend/data/` 아래, git 제외 확인).
- 화면은 INTERX 부품과 IXDE 토큰만 쓴다(`docs/frontend.md` 「지킬 것」).
- 커밋만 하고 push 하지 않는다.

## Review Focus

- AI 응답에 출처 없는 요구 문장이 섞여 오는 경우 → 버리지 않고 저장하되 `출처=""` 로 두어, 끝 기준 "출처 없음"에 걸리게 한다(Task 4 테스트).
- AI 응답의 담당 항목이 `S10`, `s2`, `S2(주)` 처럼 오는 경우 → `S2(주)` 는 `S2` 로 고치고, 그 밖은 `기타` 로 둔다(Task 4 테스트).
- 확정본을 고친 뒤 이전 확정본이 덮어써지는 경우 → 새 판을 만들고 이전 판은 그대로 남는다(Task 3 테스트).
- 지운 요구 문장 뒤에 새 문장을 더할 때 번호가 재사용되는 경우 → 지운 번호도 세어 그다음 번호를 준다(Task 3 테스트).
- 저장된 파일이 없는 공고로 초안을 요청하는 경우 → 409 와 "공고 파일을 먼저 가져오세요"를 돌려준다(Task 6 테스트).

---

### Task 1: 기준표 모델과 끝 기준 판정

**Files:**
- Create: `backend/src/notice_analyzer/criteria/__init__.py`, `backend/src/notice_analyzer/criteria/model.py`
- Test: `backend/tests/test_criteria_model.py`

**Interfaces:**
- Produces (`criteria/model.py`):
  - `ItemCode = Literal["S1",…,"S9"]`, `GateCode = Literal["G1",…,"G5","의무"]`
  - `Requirement(번호: str, 문장: str, 출처: str = "", 담당: ItemCode | Literal["기타"] = "기타", 관문: list[GateCode] = [], 삭제: bool = False)`
  - `Gate(코드: GateCode, 문장: str, 통과조건: str = "", 출처: str = "", 사람확인: Literal["", "예", "아니오"] = "")` (`사람확인` 은 이전 · 중복 수혜 같은 탈락 위험 문장을 사람이 확인한 값, 스펙 1-11. 끝 기준에는 넣지 않는다)
  - `Item(코드: ItemCode, 배점: float | None, 층1: str = "", 층2: str = "", 층3: str = "")` (배점 `None` = 참고)
  - `Limit(값: float | None, 단위: str, 원문: str = "", 출처: str = "", 공고에없음: bool = False)`
  - `Limits(분량한도: Limit, 지원한도: Limit, 부담비율: Limit, 사업기간: Limit, 필수표: list[RequiredTable] = [])`, `RequiredTable(이름: str, 최소개수: int, 출처: str = "")`
  - `Criteria(공고ID: str, 범위: str, 유형: Literal["실증형","고객향","R&D형",""] = "", 판: int = 1, 상태: Literal["초안","확정"] = "초안", 확정일: str = "", 확정자: str = "", 자료: list[SourceDoc] = [], 관문: list[Gate], 항목: list[Item], 요구: list[Requirement], 한도: Limits)`, `SourceDoc(종류: str, 있음: bool, 위치: str = "")`
  - `exit_failures(c: Criteria) -> list[str]`: 끝 기준 미충족 문장 목록. 빈 목록이면 확정 가능
  - `next_requirement_number(reqs: list[Requirement]) -> str`

- [ ] **Step 1: Write the failing tests**

```python
def test_exit_failures_lists_each_unmet_condition():
    c = sample_criteria(범위="", 항목합=90, 요구=[Requirement(번호="R01", 문장="a", 담당="기타")], 한도_비움=True)
    f = exit_failures(c)
    assert "신청 범위가 비어 있다" in f
    assert "배점 합계가 100이 아니다 (90)" in f
    assert "담당 항목이 없는 요구 문장: R01" in f
    assert "출처가 없는 요구 문장: R01" in f
    assert "값이 없는 한도: 분량한도, 지원한도, 부담비율, 사업기간" in f

def test_exit_failures_ignores_deleted_requirements_and_reference_items():
    c = sample_criteria(항목=[Item(코드="S1", 배점=None), Item(코드="S2", 배점=100)],
                        요구=[Requirement(번호="R01", 문장="a", 출처="공고 1장", 담당="S2"),
                              Requirement(번호="R02", 문장="b", 삭제=True)])
    assert exit_failures(c) == []

def test_sum_tolerance_accepts_rounded_scores():
    c = sample_criteria(항목=[Item(코드="S2", 배점=26.7), Item(코드="S3", 배점=73.33)])
    assert not any("배점 합계" in x for x in exit_failures(c))

def test_next_number_counts_deleted():
    reqs = [Requirement(번호="R01", 문장="a"), Requirement(번호="R02", 문장="b", 삭제=True)]
    assert next_requirement_number(reqs) == "R03"
    assert next_requirement_number([]) == "R01"
```

`sample_criteria(**바꿀것)` 은 테스트 파일 안 도우미다. 기본값은 끝 기준을 모두 채운 기준표다(범위 있음, S2 = 100, 요구 문장 1개에 출처·담당 있음, 한도 4개는 `공고에없음=True`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && ../.venv/Scripts/python -m pytest tests/test_criteria_model.py -q`
Expected: FAIL (ModuleNotFoundError: notice_analyzer.criteria)

- [ ] **Step 3: Implement `criteria/model.py`**

끝 기준 문장은 위 테스트의 문장 그대로 쓴다. 확정일·확정자 확인은 여기서 하지 않는다(확정 동작이 채운다, Task 3). 한도는 `값 is None and not 공고에없음` 이면 "값이 없는 한도"에 넣는다.

- [ ] **Step 4: Run tests to verify they pass** (같은 명령, Expected: PASS)

- [ ] **Step 5: Commit** `git commit -m "feat(criteria): 세부 기준표 모델과 끝 기준 판정"`

---

### Task 2: 확정본 md 읽기 (정답 세트)

**Files:**
- Create: `backend/src/notice_analyzer/criteria/markdown.py`
- Create: `backend/tests/fixtures/criteria/daesang.md`, `backend/tests/fixtures/criteria/kepco.md` (P015 `plan/v2/criteria/` 두 파일을 그대로 복사)
- Test: `backend/tests/test_criteria_markdown.py`

**Interfaces:**
- Consumes: Task 1 모델
- Produces: `load_criteria_md(text: str, 공고ID: str) -> Criteria` (상태 `확정`, 확정일은 머리의 `확정:` 줄 날짜)

읽는 범위: 머리(`- 범위:`, `- 확정:`), `## 1. 관문` 표(`#` · `관문` · `이 공고의 문장` · `통과 조건` · `출처`), `## 2. 배점` 안에서 머리가 `| 항목 | 구분 |` 로 시작하는 표의 셋째 칸(앞의 수를 배점으로, 수가 없으면 `None`), `## 3. 요구 문장` 표(`번호` · `요구 문장` · `출처` · `담당 항목` · `관문`, 담당은 앞의 `S\d`), `## 5. 항목별 층 기준` 표. 관문 표의 `점검 추가` 줄은 코드 `의무` 로 읽는다. 한도는 md 에 없으므로 4개 모두 `값=None, 공고에없음=False`.

- [ ] **Step 1: Write the failing tests**

```python
def test_daesang_gold():
    c = load_criteria_md(read("daesang.md"), "PBLN_TEST1")
    assert len([r for r in c.요구 if not r.삭제]) == 36
    assert {i.코드: i.배점 for i in c.항목} == {"S1": 20, "S2": 20, "S3": 15, "S4": 0, "S5": 25, "S6": 5, "S7": 10, "S8": 5, "S9": 0}
    assert c.요구[0].번호 == "R01" and c.요구[0].담당 == "S8"
    assert c.상태 == "확정" and c.확정일 == "2026-12-17"
    assert [g.코드 for g in c.관문][:5] == ["G1", "G2", "G3", "G4", "G5"]

def test_kepco_gold_reference_items_and_annotated_owner():
    c = load_criteria_md(read("kepco.md"), "PBLN_TEST2")
    scores = {i.코드: i.배점 for i in c.항목}
    assert scores["S1"] is None and scores["S9"] is None
    assert abs(sum(v for v in scores.values() if v) - 100) <= 0.05
    assert len(c.요구) == 30
    assert next(r for r in c.요구 if r.번호 == "R08").담당 == "S6"

def test_missing_section_raises():
    with pytest.raises(ValueError, match="## 3. 요구 문장"):
        load_criteria_md("# 세부 기준표: x\n", "PBLN_X")
```

- [ ] **Step 2: Run to verify fail**: `../.venv/Scripts/python -m pytest tests/test_criteria_markdown.py -q` → FAIL
- [ ] **Step 3: Implement `load_criteria_md`** (줄 단위로 `## ` 절을 나누고 `|` 표를 칸으로 자른다. 정규식 `^S\d` 로 담당 추출)
- [ ] **Step 4: Run to verify pass** (Expected: PASS. 대상 S1 배점이 다르게 나오면 fixture 를 고치지 말고 파서를 고친다)
- [ ] **Step 5: Commit** `git commit -m "feat(criteria): 확정본 md 읽기와 정답 세트 2건"`

---

### Task 3: SQLite 저장 · 판 · 확정

**Files:**
- Create: `backend/src/notice_analyzer/criteria/repo.py`
- Test: `backend/tests/test_criteria_repo.py`

**Interfaces:**
- Consumes: Task 1
- Produces: `class CriteriaRepo(db_path: Path)`
  - `save(c: Criteria) -> Criteria`: 같은 (공고ID, 범위)의 최신 판이 `확정` 이면 `판+1`, `상태="초안"` 으로 새 줄을 넣는다. 최신 판이 `초안` 이면 그 줄을 덮는다. 처음이면 판 1
  - `latest(공고ID: str, 범위: str) -> Criteria | None`, `versions(공고ID: str, 범위: str) -> list[Criteria]`(판 오름차순), `scopes(공고ID: str) -> list[str]`
  - `confirm(공고ID: str, 범위: str, 확정자: str, 확정일: str) -> Criteria`: `exit_failures` 가 있으면 `ConfirmBlocked(failures: list[str])` 예외. 확정자가 빈 글자면 `ConfirmBlocked(["확정한 사람이 비어 있다"])`

표 하나 `criteria(공고ID, 범위, 판, 상태, 본문 JSON, 저장시각, PRIMARY KEY(공고ID, 범위, 판))`. 본문은 `Criteria.model_dump_json()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_edit_after_confirm_creates_new_draft_version(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "테마 Ⅱ-3"))
    repo.confirm("PBLN_1", "테마 Ⅱ-3", "검토자A", "2026-12-17")
    edited = repo.latest("PBLN_1", "테마 Ⅱ-3").model_copy(update={"범위": "테마 Ⅱ-3"})
    saved = repo.save(edited)
    assert (saved.판, saved.상태) == (2, "초안")
    assert [(v.판, v.상태) for v in repo.versions("PBLN_1", "테마 Ⅱ-3")] == [(1, "확정"), (2, "초안")]

def test_confirm_blocked_lists_failures(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "x").model_copy(update={"요구": [Requirement(번호="R01", 문장="a")]}))
    with pytest.raises(ConfirmBlocked) as e:
        repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")
    assert "담당 항목이 없는 요구 문장: R01" in e.value.failures

def test_confirm_requires_name(tmp_path): ...  # 확정자 "" → ConfirmBlocked(["확정한 사람이 비어 있다"])

def test_scopes_share_one_criteria_per_scope(tmp_path): ...  # 범위 둘 저장 → scopes == ["a", "b"], 같은 범위 재저장은 판 1 유지
```

- [ ] **Step 2: Run to verify fail** → FAIL
- [ ] **Step 3: Implement `CriteriaRepo`, `ConfirmBlocked`** (sqlite3, 연결은 호출마다 열고 닫는다)
- [ ] **Step 4: Run to verify pass**
- [ ] **Step 5: Commit** `git commit -m "feat(criteria): SQLite 저장, 판 관리, 확정"`

---

### Task 4: AI 초안 만들기

**Files:**
- Create: `backend/src/notice_analyzer/criteria/draft.py`
- Modify: `backend/src/notice_analyzer/config.py` (`Settings` 에 `criteria_llm_base_url: str = ""`, `criteria_llm_model: str = ""`, `criteria_llm_api_key: str | None = None`, `load()` 에서 `CRITERIA_LLM_*` 읽기)
- Test: `backend/tests/test_criteria_draft.py`

**Interfaces:**
- Consumes: Task 1, 기존 `llm.LLMClient.complete(system, user) -> str`, `llm.parse_json_reply(reply) -> dict`, `rubric.Rubric`
- Produces: `draft_criteria(client: LLMClient, notice_text: str, rubrics: list[Rubric], 공고ID: str, 범위: str, write_layers: bool) -> Criteria`

규칙: 모델에게 JSON 하나(`유형`, `자료`, `관문`, `항목`(배점, `write_layers` 일 때만 층1~3), `요구`(문장·출처·담당·관문), `한도`)를 받는다. 번호는 코드가 응답 순서대로 `R01…` 을 붙인다(모델이 준 번호는 버린다). 배점은 `rubrics` 에 배점이 있으면 프롬프트에 그대로 넣고 "공고 항목 하나는 주된 S 하나에만"을 지시한다(scoring-standard 4장 머리). 시스템 프롬프트에는 scoring-standard 1-3 요구 문장 정의와 S1~S9 정의 한 줄씩을 넣는다. 공고 글자는 `notice_text` 앞 60,000자로 자른다. 프롬프트에 스펙 1-11 을 넣는다: 이전 수혜 · 중복 수혜 제한은 G1 문장으로, SW/HW 비중 · 하드웨어 위주 제한은 G4 문장으로 뽑고, 001 채점표의 `감점` 은 관문 또는 `의무`, `가점` 은 버린다(참고 칸 없음 - 이번 범위에서 화면에 보이지 않으므로).

- [ ] **Step 1: Write the failing tests** (FakeClient 가 정해진 JSON 을 돌려준다)

```python
def test_numbers_assigned_by_code_and_owner_normalized():
    c = draft_criteria(Fake({"요구": [{"번호": "R9", "문장": "a", "출처": "공고 1장", "담당": "S2(주)"},
                                     {"문장": "b", "출처": "", "담당": "S10"},
                                     {"문장": "c", "출처": "평가표", "담당": "s3"}], …}),
                       "공고 글", [], "PBLN_1", "x", write_layers=True)
    assert [(r.번호, r.담당, r.출처) for r in c.요구] == [("R01", "S2", "공고 1장"), ("R02", "기타", ""), ("R03", "S3", "평가표")]

def test_layers_dropped_when_local_model():
    c = draft_criteria(Fake({... "항목": [{"코드": "S1", "배점": 20, "층1": "x"}] ...}), "글", [], "P", "x", write_layers=False)
    assert c.항목[0].층1 == ""

def test_rubric_scores_go_into_prompt():
    fake = Fake({...}); draft_criteria(fake, "글", [rubric_with_item("기술성", 30)], "P", "x", write_layers=True)
    assert "기술성" in fake.last_user and "30" in fake.last_user

def test_unparseable_reply_raises():
    with pytest.raises(ValueError):
        draft_criteria(FakeText("모르겠습니다"), "글", [], "P", "x", write_layers=True)
```

- [ ] **Step 2: Run to verify fail** → FAIL
- [ ] **Step 3: Implement `draft_criteria` and Settings 칸** (`담당` 정규화: 대문자로 바꾸고 `^S[1-9]` 앞부분만, 아니면 `기타`)
- [ ] **Step 4: Run to verify pass** (그리고 전체 `pytest -q` 로 config 변경이 기존 테스트를 깨지 않는지 확인)
- [ ] **Step 5: Commit** `git commit -m "feat(criteria): AI 초안(번호 고정, 담당 정규화, 로컬이면 층 기준 생략)"`

---

### Task 5: 품질 측정 (정답 세트 비교)

**Files:**
- Create: `backend/src/notice_analyzer/criteria/quality.py`, `backend/scripts/eval_criteria.py`
- Test: `backend/tests/test_criteria_quality.py`

**Interfaces:**
- Consumes: Task 1, 2, 4
- Produces: `score_draft(draft: Criteria, gold: Criteria) -> QualityScore(뽑은비율: float, 담당일치비율: float, 짝: list[tuple[str, str]])`. 짝 = (정답 번호, 초안 번호). `PASS_RECALL = 0.8`, `PASS_OWNER = 0.7`

짝짓기: 정답 문장마다 초안 문장 중 `difflib.SequenceMatcher` 비율이 가장 높은 것을 고르고 0.5 이상이면 짝으로 본다(한 초안 문장은 한 번만). 뽑은비율 = 짝 수 ÷ 정답 수, 담당일치비율 = 담당이 같은 짝 ÷ 짝 수.
스크립트: `python scripts/eval_criteria.py <공고 폴더> <정답 md> <범위>` → 공고 파일 글자를 뽑아 실제 모델로 초안을 만들고 두 비율과 통과 여부를 출력한다(사람이 실행하는 측정용. 자동 테스트에 넣지 않는다).

- [ ] **Step 1: Write the failing tests**

```python
def test_identical_draft_scores_one():
    gold = load_criteria_md(read("kepco.md"), "P")
    s = score_draft(gold, gold)
    assert (s.뽑은비율, s.담당일치비율) == (1.0, 1.0)

def test_half_extracted_wrong_owner():
    gold = crit([("R01", "현장 문제를 기반으로 기술을 매칭한다", "S1"), ("R02", "실증 뒤 첫 구매로 잇는다", "S8")])
    draft = crit([("R01", "현장 문제를 기반으로 기술을 매칭한다", "S2")])
    s = score_draft(draft, gold)
    assert s.뽑은비율 == 0.5 and s.담당일치비율 == 0.0
```

- [ ] **Step 2: Run to verify fail** → FAIL
- [ ] **Step 3: Implement `score_draft` and script**
- [ ] **Step 4: Run to verify pass**
- [ ] **Step 5: Commit** `git commit -m "feat(criteria): 정답 세트 비교 품질 측정"`

---

### Task 6: API 라우트

**Files:**
- Create: `backend/src/notice_analyzer/criteria/routes.py`
- Modify: `backend/src/notice_analyzer/web.py` (`create_app` 에 `criteria_repo: CriteriaRepo | None = None`, `criteria_client: LLMClient | None = None`, `criteria_writes_layers: bool | None = None` 인자를 더하고 라우터를 붙인다. 기본값은 Settings 로 만든다: `CRITERIA_LLM_MODEL` 이 있으면 그 클라이언트 + 층 작성, 없으면 기존 `client` + 층 생략)
- Test: `backend/tests/test_criteria_api.py`

**Interfaces:**
- Consumes: Task 1, 3, 4, 기존 `NoticeStore`(저장 파일 목록), `extract.extract_text(path) -> ExtractResult`, 저장된 분석 결과(`result.json` 의 채점표)
- Produces (프론트가 쓴다):
  - `POST /api/criteria/draft` body `{공고ID, 범위}` → 200 `Criteria`. 저장 파일이 없으면 409 `{"detail": "공고 파일을 먼저 가져오세요"}`. 범위가 비면 422
  - `GET /api/criteria/{공고ID}` → `{"범위들": [...]}`; `GET /api/criteria/{공고ID}/{범위}` → 최신 `Criteria`, 없으면 404; `.../versions` → 목록
  - `PUT /api/criteria/{공고ID}/{범위}` body `Criteria` → 저장 결과(확정본이었으면 새 판). 경로와 본문의 공고ID·범위가 다르면 422
  - `POST /api/criteria/{공고ID}/{범위}/confirm` body `{확정자, 확정일}` → 200 `Criteria`, 막히면 422 `{"detail": {"failures": [...]}}`
  - `GET /api/criteria/{공고ID}/{범위}/exit` → `{"failures": [...]}`

- [ ] **Step 1: Write the failing tests** (기존 `test_web.py` 의 `_client` 방식, FakeClient 와 tmp SQLite)

```python
def test_draft_without_saved_files_is_409(tmp_path): ...
def test_draft_save_confirm_flow(tmp_path):
    # 저장 파일 하나 있는 공고 → draft 200 → PUT 로 담당·출처 채움 → confirm 200 → 상태 "확정"
def test_confirm_blocked_returns_failures(tmp_path):
    # 담당 "기타" 남긴 채 confirm → 422, detail.failures 에 "담당 항목이 없는 요구 문장: R01"
def test_put_after_confirm_makes_version_2(tmp_path): ...
def test_put_mismatched_path_is_422(tmp_path): ...
```

- [ ] **Step 2: Run to verify fail** → FAIL
- [ ] **Step 3: Implement routes and wire into `create_app`** (범위는 URL 경로에 들어가므로 프론트는 `encodeURIComponent` 로 보낸다)
- [ ] **Step 4: Run full suite**: `../.venv/Scripts/python -m pytest -q` → 기존 194개 + 새 테스트 모두 PASS
- [ ] **Step 5: Commit** `git commit -m "feat(criteria): 세부 기준표 API (초안, 저장, 판, 확정)"`

---

### Task 7: 기준표 화면

**Files:**
- Create: `frontend/src/api/criteria.ts`, `frontend/src/pages/CriteriaPage.tsx`
- Modify: `frontend/src/api/types.ts` (Criteria 계열 타입, 백엔드 한글 키 그대로), `frontend/src/api/mock/server.ts`·`fixtures.ts` (목업 응답: 대상 정답 세트에서 요구 문장 6개만 잘라 쓴 가짜 공고), `frontend/src/app/App.tsx`(`/plans/criteria/:noticeId` 라우트), `frontend/src/pages/NoticeDetailPage.tsx`(카드 머리에 「세부 기준표」 단추 → 그 화면), `docs/frontend.md`(화면 목록), P015 `design/screens.md`(화면 P00 한 줄)

**Interfaces:**
- Consumes: Task 6 API 전부
- Produces: `fetchScopes(id)`, `draftCriteria(id, 범위)`, `fetchCriteria(id, 범위)`, `saveCriteria(c)`, `confirmCriteria(id, 범위, 확정자, 확정일)`, `fetchExit(id, 범위)` (`api/criteria.ts`)

화면 구성(스펙 「화면」):
- 위 카드: 범위 고르기(IxSelect, 새 범위는 입력) · 「AI 초안 만들기」(Primary) · 판 · 상태 배지 · 요약 숫자(요구 문장 수, 관문 수, 배점 합)
- 끝 기준 카드: `fetchExit` 결과를 IxAlert 목록으로, 0건이면 확정자 입력 + 「확정」
- 요구 문장 IxGrid: `editMode="batch"` · `enableCellNavigation` · 담당 열 select(S1~S9, 기타) · 관문 열 · 출처 열 `required` · 삭제는 `삭제` 표시로 바꾸는 `onBatchSave`(행 제거 대신) · 「기타」 행은 `rowError`
- 배점 IxGrid(S1~S9, 배점 number, 합계 줄) · 관문 IxGrid · 한도 IxGrid(값 · 단위 · 공고에 없음 checkbox)
- 확정본 상태에서 고치면 저장 전 IxDialog 확인 "확정본을 고치면 새 판(초안)이 생깁니다"

- [ ] **Step 1: 타입과 API 함수 작성 후 `cd frontend && npx tsc -b`** → 오류 0
- [ ] **Step 2: 화면 작성 후 `npx tsc -b && npm run build:mockup`** → 성공, 목업 `index.html#/plans/criteria/PBLN_MOCK` 스크린샷에서 그리드 4개와 끝 기준 카드가 보인다(headless Edge, `docs/frontend.md` 목업 절)
- [ ] **Step 3: 실제 백엔드로 확인**: 백엔드 실행 → 저장 파일 있는 공고 상세 → 「세부 기준표」 → 초안 → 담당 고침 → 저장 → 확정. 응답과 화면이 맞는지 본다(사용자에게 서버 실행 여부를 먼저 묻는다)
- [ ] **Step 4: Commit** `git commit -m "feat(frontend): 세부 기준표 화면"`
