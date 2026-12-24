import pytest

from notice_analyzer.writing.model import LedgerRow, Section, SectionDraft, Toc
from notice_analyzer.writing.repo import WritingRepo

P, S = "PBLN_1", "테마"


@pytest.fixture
def repo(tmp_path):
    return WritingRepo(tmp_path / "w.sqlite3")


def toc() -> Toc:
    return Toc(공고ID=P, 범위=S, 기준표판=1, 섹션=[Section(번호="1", 제목="문제", 주S="S1", 필수요소=["e"])])


def row(name="불량률", kind="현황", value="3") -> LedgerRow:
    return LedgerRow(종류=kind, 이름=name, 값=value, 출처="f")


def test_ids_continue_after_delete(repo):
    first = repo.add_rows(P, S, [row("a"), row("b"), row("c", kind="계획")])
    assert [r.id for r in first] == ["B-01", "B-02", "C-01"]
    repo.delete_row(P, S, "B-02")
    added = repo.add_rows(P, S, [row("d")])
    assert added[0].id == "B-03"
    assert [r.id for r in repo.rows(P, S)] == ["B-01", "C-01", "B-03"]
    with pytest.raises(LookupError):
        repo.delete_row(P, S, "B-02")


def test_add_rows_marks_conflicts(repo):
    repo.add_rows(P, S, [row("불량률", value="3")])
    added = repo.add_rows(P, S, [row("불량률", value="4")])
    assert added[0].상태 == "충돌"


def test_update_row(repo):
    repo.add_rows(P, S, [row()])
    updated = repo.update_row(P, S, "B-01", {"값": "5", "상태": "확인됨", "확인자": "담당"})
    assert (updated.값, updated.상태, updated.id) == ("5", "확인됨", "B-01")
    with pytest.raises(LookupError):
        repo.update_row(P, S, "B-09", {"값": "1"})


def test_saving_confirmed_toc_reopens_it_and_flags_drafts(repo):
    repo.save_toc(toc())
    repo.confirm_toc(P, S, "담당", "2026-12-24")
    assert repo.toc(P, S).상태 == "확정"
    repo.save_draft(P, S, SectionDraft(섹션="1", 본문="x"))
    repo.save_toc(toc())
    assert repo.toc(P, S).상태 == "초안" and repo.toc(P, S).확정자 == ""
    assert repo.draft(P, S, "1").다시확인


def test_ledger_change_flags_drafts(repo):
    repo.save_draft(P, S, SectionDraft(섹션="1", 본문="x"))
    repo.add_rows(P, S, [row()])
    assert repo.draft(P, S, "1").다시확인


def test_projects_do_not_mix(repo):
    repo.add_rows(P, S, [row()])
    repo.save_toc(toc())
    assert repo.rows(P, "다른 범위") == [] and repo.toc(P, "다른 범위") is None
    assert repo.add_rows(P, "다른 범위", [row()])[0].id == "B-01"
