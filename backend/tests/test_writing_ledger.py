import pytest

from notice_analyzer.writing.ledger import add_extracted, confirm, ledger_exit_failures, next_id
from notice_analyzer.writing.model import LedgerRow


def row(**kw) -> LedgerRow:
    base = {"id": "B-01", "종류": "현황", "구분": "값", "이름": "연간 처리 건수", "값": "120", "단위": "건", "출처": "자료.pdf"}
    return LedgerRow(**{**base, **kw})


def test_next_id_uses_stored_highest():
    assert next_id("현황", 0) == "B-01"
    assert next_id("계획", 7) == "C-08"
    assert next_id("목표", 12) == "T-13"


def test_same_name_different_value_is_conflict():
    rows = [row()]
    merged = add_extracted(rows, [row(id="B-02", 이름="연간 처리-건수 ", 값="150")])
    assert merged[-1].상태 == "충돌"
    same = add_extracted(rows, [row(id="B-03", 값="120")])
    assert same[-1].상태 == "AI 추출 · 미확인"


def test_confirm_needs_source():
    done = confirm(row(), "담당", "2026-12-24")
    assert (done.상태, done.확인자, done.확인일) == ("확인됨", "담당", "2026-12-24")
    with pytest.raises(ValueError):
        confirm(row(출처=" "), "담당", "2026-12-24")


def test_exit_failures():
    plan = row(id="C-01", 종류="계획", 구분="실행", 이름="수집 서버 구축", 상태="확인됨")
    assert ledger_exit_failures([plan, row(상태="확인됨")]) == []
    failures = ledger_exit_failures([row(), row(id="B-02", 상태="충돌"), row(id="B-03", 상태="확인됨", 출처="")])
    assert "미확인 줄: B-01" in failures
    assert "충돌 줄: B-02" in failures
    assert "출처 없는 확인 줄: B-03" in failures
    assert "사업 구상(계획 · 실행) 줄이 없다" in failures


def test_needs_data_rows_do_not_block():
    plan = row(id="C-01", 종류="계획", 구분="실행", 이름="수집 서버 구축", 상태="확인됨")
    assert ledger_exit_failures([plan, row(상태="NEEDS DATA", 값="", 출처="")]) == []
