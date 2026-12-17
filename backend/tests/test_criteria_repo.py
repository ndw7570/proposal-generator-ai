import pytest

from notice_analyzer.criteria.model import (
    Criteria, Gate, Item, Limit, Limits, Requirement,
)
from notice_analyzer.criteria.repo import ConfirmBlocked, CriteriaRepo


def valid(공고ID, 범위):
    한도 = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True)
                    for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(
        공고ID=공고ID, 범위=범위, 관문=[Gate(코드="G1", 문장="g")],
        항목=[Item(코드="S1", 배점=100)],
        요구=[Requirement(번호="R01", 문장="a", 출처="공고 1장", 담당="S1")],
        한도=한도,
    )


def test_edit_after_confirm_creates_new_draft_version(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "테마 Ⅱ-3"))
    repo.confirm("PBLN_1", "테마 Ⅱ-3", "검토자A", "2026-12-17")
    edited = repo.latest("PBLN_1", "테마 Ⅱ-3").model_copy(update={"범위": "테마 Ⅱ-3"})
    saved = repo.save(edited)
    assert (saved.판, saved.상태) == (2, "초안")
    assert (saved.확정자, saved.확정일) == ("", "")
    assert [(v.판, v.상태) for v in repo.versions("PBLN_1", "테마 Ⅱ-3")] == [(1, "확정"), (2, "초안")]
    assert repo.versions("PBLN_1", "테마 Ⅱ-3")[0].확정자 == "검토자A"


def test_confirm_blocked_lists_failures(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "x").model_copy(update={"요구": [Requirement(번호="R01", 문장="a")]}))
    with pytest.raises(ConfirmBlocked) as e:
        repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")
    assert "담당 항목이 없는 요구 문장: R01" in e.value.failures


def test_confirm_requires_name(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "x"))
    with pytest.raises(ConfirmBlocked) as e:
        repo.confirm("PBLN_1", "x", "", "2026-12-17")
    assert e.value.failures == ["확정한 사람이 비어 있다"]


def test_scopes_share_one_criteria_per_scope(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "b"))
    repo.save(valid("PBLN_1", "a"))
    again = repo.save(valid("PBLN_1", "a"))
    assert repo.scopes("PBLN_1") == ["a", "b"]
    assert again.판 == 1
    assert len(repo.versions("PBLN_1", "a")) == 1


def test_confirm_without_saved_criteria_raises_lookup_error(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    with pytest.raises(LookupError):
        repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")


def test_confirm_sets_fields_in_place_and_creates_parent_dir(tmp_path):
    repo = CriteriaRepo(tmp_path / "sub" / "c.sqlite3")
    repo.save(valid("PBLN_1", "x"))
    done = repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")
    assert (done.판, done.상태, done.확정자, done.확정일) == (1, "확정", "검토자A", "2026-12-17")
    assert len(repo.versions("PBLN_1", "x")) == 1
    assert repo.latest("PBLN_1", "x").상태 == "확정"
    assert repo.latest("PBLN_1", "none") is None
