# 채점표 구조 확정 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 채점표 결과에 표준분류(보조)·분량비율·척도를 붙이고 화면에 "분류"·"분량" 열을 보인다.

**Architecture:** 분류 사전·이름 정리는 새 모듈 `taxonomy.py`. 분량비율·표준분류는 `structure.annotate()` 가 파이프라인 마지막(`add`)에서 규칙·LLM 결과 모두에 붙인다. 척도는 `tables.py` 규칙 파서가 표에서 읽는다.

**Tech Stack:** Python 3.12, pydantic 2, pytest. 화면은 기존 정적 `index.html`.

**Spec:** `docs/superpowers/specs/2026-12-02-rubric-structure-design.md`

## Global Constraints

- 기존 필드 이름·순서는 바꾸지 않는다. 새 필드: `Item.표준분류: str = ""`, `Item.분량비율: float | None = None`, `Detail.척도: str = ""`, `Detail.분량비율: float | None = None`.
- 표준분류 값 8종: `필요성`, `성과·파급효과`, `사업목적 부합`, `기술성`, `사업성`, `계획 충실성`, `수행역량`, `기타(사업 고유)`.
- 표준분류로 항목 순서·이름을 바꾸지 않는다. LLM 으로 분류하지 않는다.
- 분량비율: 0~1 소수, 소수 넷째 자리 반올림. 분모가 없거나 0 이면 None.
- 테스트: `.venv/Scripts/python -m pytest -q`. push 금지. 커밋 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. 예전에 저장된 `result.json`(새 필드 없음)을 화면이 불러와도 깨지지 않고 빈칸으로 보인다 → Task 4 테스트.
2. 총점·배점이 None/0 인 채점표(LLM 결과, C·D 유형 항목 없음)에서 annotate 가 예외 없이 None 을 넣는다 → Task 2 테스트.
3. 세부 배점이 일부만 있는 대항목: 있는 세부만 비율, 없는 세부는 None → Task 2 테스트.
4. 척도 칸이 없는 기존 표(인천·대구·스마트공장)에서 척도는 빈칸이고 기존 결과는 그대로 → Task 3 (기존 테스트 전체 통과).
5. 같은 채점표가 hwp·pdf 로 둘 다 와도 중복 제거 키가 새 필드에 흔들리지 않는다(키는 대항목·배점만) → Task 2 테스트.

---

### Task 1: taxonomy 모듈

**Files:**
- Create: `src/notice_analyzer/taxonomy.py`
- Modify: `scripts/rubric_names.py` (TAXONOMY·OTHER·norm_name·classify 정의를 지우고 `from notice_analyzer.taxonomy import classify, norm_name` 로 바꾼다)
- Test: `tests/test_taxonomy.py`

**Interfaces:**
- Produces: `CATEGORIES: list[str]` (위 8종, 기타 마지막), `norm_name(name: str) -> str`, `classify(name: str) -> str`

- [ ] **Step 1: 실패하는 테스트**

```python
from notice_analyzer.taxonomy import CATEGORIES, classify, norm_name

def test_categories_fixed():
    assert CATEGORIES == ["필요성", "성과·파급효과", "사업목적 부합", "기술성", "사업성",
                          "계획 충실성", "수행역량", "기타(사업 고유)"]

def test_norm_name_strips_bullets_numbers_and_scale():
    assert norm_name("◦ 사업 추진일정의 적정성 (매우우수10, 우수8, 보통6)") == "사업 추진일정의 적정성"
    assert norm_name("1. 수산업 경영에 대한 자세") == "수산업 경영에 대한 자세"
    assert norm_name("② 직무의 구체성") == "직무의 구체성"

def test_classify_priority_order():
    assert classify("스마트공장 구축 필요성") == "필요성"
    assert classify("사업성과 및 발전성") == "성과·파급효과"   # 사업성보다 성과가 먼저
    assert classify("기술 우수성 실현 가능성") == "기술성"     # 계획보다 기술성이 먼저
    assert classify("수산업 경영계획 구체성") == "계획 충실성" # 수행역량보다 계획이 먼저
    assert classify("재무안정성") == "수행역량"
    assert classify("선박 내빙등급") == "기타(사업 고유)"
    assert classify("1. 사업 적합성") == "사업목적 부합"      # 번호는 떼고 분류
```

- [ ] **Step 2:** `pytest tests/test_taxonomy.py -q` → FAIL (모듈 없음)
- [ ] **Step 3:** `taxonomy.py` 구현. 사전·정규식은 `scripts/rubric_names.py` 의 현재 TAXONOMY·norm_name 을 그대로 옮긴다. `classify` 는 `norm_name` 을 먼저 적용한다.
- [ ] **Step 4:** 전체 테스트 PASS, `PYTHONPATH=src .venv/Scripts/python scripts/rubric_names.py data/samples/20261202 data/samples/20261203` 출력이 옮기기 전과 같은 분류 수(계획 충실성 46 등).
- [ ] **Step 5:** 커밋 `feat: 표준분류 모듈(taxonomy)`

### Task 2: 새 필드 + annotate + 파이프라인 연결

**Files:**
- Modify: `src/notice_analyzer/rubric.py` (Item·Detail 새 필드)
- Create: `src/notice_analyzer/structure.py`
- Modify: `src/notice_analyzer/pipeline.py` (`add()` 안에서 `rubric = annotate(rubric)` 를 중복 키 계산 뒤, 결과에 넣기 전에)
- Test: `tests/test_structure.py`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `classify(name) -> str` (Task 1)
- Produces: `annotate(r: Rubric) -> Rubric` (새 객체 반환, 입력 불변)

- [ ] **Step 1: 실패하는 테스트**

```python
from notice_analyzer.rubric import Detail, Item, Rubric, Source
from notice_analyzer.structure import annotate

def _r(items, total=100):
    return Rubric(유형="A", 총점=total, 항목=items, 출처=Source(파일="a.pdf"))

def test_ratios_and_category():
    r = annotate(_r([Item(대항목="지원 필요성", 배점=40, 세부=[Detail(내용="a", 배점=30), Detail(내용="b", 배점=10)]),
                     Item(대항목="기대효과", 배점=60)]))
    assert [(i.표준분류, i.분량비율) for i in r.항목] == [("필요성", 0.4), ("성과·파급효과", 0.6)]
    assert [d.분량비율 for d in r.항목[0].세부] == [0.75, 0.25]

def test_missing_points_give_none():
    r = annotate(_r([Item(대항목="기술성", 배점=None, 세부=[Detail(내용="a", 배점=5)])], total=None))
    assert r.항목[0].분량비율 is None and r.항목[0].세부[0].분량비율 is None
    assert annotate(_r([], total=0)).항목 == []

def test_partial_detail_points():
    r = annotate(_r([Item(대항목="계획", 배점=30, 세부=[Detail(내용="a", 배점=20), Detail(내용="b")])]))
    assert [d.분량비율 for d in r.항목[0].세부] == [0.6667, None]

def test_annotate_keeps_names_and_order():
    src = _r([Item(대항목="B 항목", 배점=50), Item(대항목="A 항목", 배점=50)])
    assert [i.대항목 for i in annotate(src).항목] == ["B 항목", "A 항목"]
    assert src.항목[0].표준분류 == ""  # 입력은 그대로
```

`tests/test_pipeline.py` 에 추가: 규칙 결과(`RULE_ROWS` 표)의 첫 대항목 `표준분류` 가 비어 있지 않고 `분량비율` 합이 1.0, 같은 표 hwpx 두 개를 올리면 결과 1개(중복 제거 유지).

- [ ] **Step 2:** 테스트 실행 → FAIL
- [ ] **Step 3:** 구현. 대항목 비율 = 배점/총점, 세부 비율 = 세부 배점/대항목 배점, `round(x, 4)`. `model_copy(deep=True)` 로 새 객체.
- [ ] **Step 4:** 전체 테스트 PASS
- [ ] **Step 5:** 커밋 `feat: 분량비율·표준분류를 채점표에 붙임`

### Task 3: 척도 읽기 (tables.py)

**Files:**
- Modify: `src/notice_analyzer/tables.py` (`_parse_named_points`, `parse_rubric_table`)
- Test: `tests/test_tables.py` (기존 FISH_1·FISH_2·북구 픽스처 재사용)

**Interfaces:**
- Produces: 규칙 결과의 `Detail.척도` (조각을 "/" 로 이은 문자열, 없으면 "")

- [ ] **Step 1: 실패하는 테스트**

```python
def test_scale_from_named_points_table(tmp_path, monkeypatch):
    import notice_analyzer.tables as tb
    p = tmp_path / "a.pdf"
    p.write_bytes(b"x")
    monkeypatch.setattr(tb, "extract_tables", lambda path: [("21쪽", FISH_1), ("22쪽", FISH_2)])
    r = tb.rule_rubrics(p)[0]
    assert r.항목[0].세부[0].척도 == "10/8/6"
    assert r.항목[1].세부[1].척도 == "양호(5)/불량(1)"
    assert r.항목[2].세부[0].척도 == "100시간 이상 (10)/70~99 (8)"
    assert r.항목[2].세부[1].척도 == "상 (5)/중 (3)"   # 문항 칸("11. …")은 척도가 아니다

def test_scale_rows_below_detail_in_points_table():
    r = parse_rubric_table(BUKGU_ROWS, "a.hwp", "1쪽")   # test_subtotal_word_in_any_column_skipped 의 rows 를 모듈 상수 BUKGU_ROWS 로 꺼낸다
    assert r.항목[0].세부[0].척도 == "우수 20/보통 15"
    assert r.항목[0].세부[1].척도 == "우수 15"
    assert r.항목[1].세부[1].척도 == "우수 20"

def test_tables_without_scale_have_empty_scale():
    assert all(d.척도 == "" for it in parse_rubric_table(INCHEON, "m.pdf", "6쪽").항목 for d in it.세부)
```

- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현 규칙
  - 이름 괄호형: 셋째 칸 뒤(인덱스 3~)에서 공백 정리 후 20자 이하, 숫자 포함, `□` 아님, `^\d+\.` 로 시작하지 않는 칸을 척도 조각으로 모은다. 세부를 추가하는 줄에서만 읽는다.
  - 배점 열형: 세부 열과 배점 열 사이에서 **머리 칸이 빈** 열이 척도 열. 한 줄의 척도 칸들을 공백으로 이어 조각 하나("우수 20"). 세부 글자가 있는 줄에서 새로 시작하고, 세부 글자 없는 다음 줄들의 조각은 같은 세부에 이어 붙인다.
- [ ] **Step 4:** 전체 테스트 PASS(기존 표 결과 불변)
- [ ] **Step 5:** 커밋 `feat: 세부 척도 읽기`

### Task 4: 화면 열 + 문서 + 실측

**Files:**
- Modify: `src/notice_analyzer/static/index.html` (`renderReport`: 머리 `평가항목 | 분류 | 배점 | 분량`, 대항목 줄에 표준분류·분량 %, 세부 줄에 분량 %와 척도를 내용 뒤 작은 글씨 `<span class="tag">`)
- Modify: `README.md` (무엇을 하나에 한 줄), `scripts/sample_rubrics.py` (대항목 시트에 `표준분류`·`분량비율` 열)
- Test: `tests/test_web.py`

- [ ] **Step 1: 실패하는 테스트** - `/` 응답 본문에 `"분량"` 과 `"표준분류"` 가 있고, 분량 표시 함수가 값이 없을 때 `-` 를 쓰도록 `pct(` 함수가 정의돼 있다(`"function pct(" in r.text`).
- [ ] **Step 2:** 실행 → FAIL
- [ ] **Step 3:** 구현. `pct(v)` = `v == null ? "-" : Math.round(v * 100) + "%"`. 값은 모두 `esc()` 를 거친다. 새 필드가 없는 예전 결과는 `it["표준분류"] || ""`, `pct(undefined)` 로 빈칸/`-`.
- [ ] **Step 4:** 전체 테스트 PASS. 표본 다시 돌려 `rubrics.xlsx` 대항목 시트에 분류·분량이 채워졌는지 확인(`sample_rubrics.py 50`).
- [ ] **Step 5:** 커밋 `feat: 화면에 분류·분량 열`, P015 `STATUS.md` 오늘 줄에 덧붙임, TOC 에 이 계획 한 줄.
