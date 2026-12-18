import pytest

from notice_analyzer.criteria.model import (
    Criteria, Gate, Item, Limit, Limits, Requirement,
)
from notice_analyzer.criteria.repo import ConfirmBlocked, CriteriaRepo, ScopeExists


def valid(공고ID, 범위):
    한도 = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True)
                    for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(
        공고ID=공고ID, 범위=범위, 유형="고객향", 관문=[Gate(코드="G1", 문장="g", 출처="공고 1장")],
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


def req(번호, 문장="a", 삭제=False):
    return Requirement(번호=번호, 문장=문장, 출처="공고 1장", 담당="S1", 삭제=삭제)


def with_reqs(c, *reqs):
    return c.model_copy(update={"요구": list(reqs)})


def seeded(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    base = valid("PBLN_1", "x")
    repo.save(with_reqs(base, req("R01"), req("R02"), req("R03")))
    return repo, base


def test_save_rejects_dropped_previous_number(tmp_path):
    repo, base = seeded(tmp_path)
    with pytest.raises(ValueError, match="R02"):
        repo.save(with_reqs(base, req("R01"), req("R03")))


def test_save_rejects_reordered_previous_numbers(tmp_path):
    repo, base = seeded(tmp_path)
    with pytest.raises(ValueError, match="순서"):
        repo.save(with_reqs(base, req("R02"), req("R01"), req("R03")))


def test_save_rejects_duplicate_numbers(tmp_path):
    repo, base = seeded(tmp_path)
    with pytest.raises(ValueError, match="겹친다"):
        repo.save(with_reqs(base, req("R01"), req("R02"), req("R03"), req("R03", "b")))


def test_save_renumbers_new_rows_above_highest(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    base = valid("PBLN_1", "x")
    repo.save(with_reqs(base, req("R01"), req("R03")))
    saved = repo.save(with_reqs(base, req("R01"), req("R02", "새"), req("R03")))
    assert [(r.번호, r.문장) for r in saved.요구] == [("R01", "a"), ("R04", "새"), ("R03", "a")]


def test_new_row_after_empty_overwritten_draft_gets_next_free_number(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    base = valid("PBLN_1", "x")
    repo.save(with_reqs(base, req("R01"), req("R02")))
    repo.save_draft(with_reqs(base), overwrite=True)
    saved = repo.save(with_reqs(base, req("R01", "새")))
    assert [(r.번호, r.문장) for r in saved.요구] == [("R03", "새")]


def test_save_rejects_malformed_number(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    for bad in ("R1", "X01", "R", "R001"):
        with pytest.raises(ValueError, match="형식"):
            repo.save(with_reqs(valid("PBLN_1", "x"), req(bad)))


def test_save_accepts_edits_deletes_and_appends(tmp_path):
    repo, base = seeded(tmp_path)
    saved = repo.save(with_reqs(base, req("R01", "고침"), req("R02", 삭제=True), req("R03"), req("R04")))
    assert [r.번호 for r in saved.요구] == ["R01", "R02", "R03", "R04"]


def test_save_draft_on_existing_scope_needs_overwrite(tmp_path):
    repo, base = seeded(tmp_path)
    with pytest.raises(ScopeExists):
        repo.save_draft(with_reqs(base, req("R01", "새")), overwrite=False)
    assert [r.문장 for r in repo.latest("PBLN_1", "x").요구] == ["a", "a", "a"]


def test_save_draft_new_scope_numbers_from_r01(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    saved = repo.save_draft(with_reqs(valid("PBLN_1", "y"), req("R07"), req("R09")), overwrite=False)
    assert [r.번호 for r in saved.요구] == ["R01", "R02"]


def test_overwrite_after_confirm_keeps_old_numbers_reserved(tmp_path):
    repo, base = seeded(tmp_path)
    repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")
    saved = repo.save_draft(with_reqs(base, req("R01", "새1"), req("R02", "새2")), overwrite=True)
    assert (saved.판, saved.상태) == (2, "초안")
    assert [r.번호 for r in saved.요구] == ["R04", "R05"]
    assert [r.번호 for r in repo.versions("PBLN_1", "x")[0].요구] == ["R01", "R02", "R03"]


def test_overwrite_draft_in_place_still_reserves_numbers(tmp_path):
    repo, base = seeded(tmp_path)
    emptied = repo.save_draft(with_reqs(base), overwrite=True)
    assert emptied.판 == 1 and emptied.요구 == []
    again = repo.save_draft(with_reqs(base, req("R01")), overwrite=True)
    assert [r.번호 for r in again.요구] == ["R04"]
    saved = repo.save(with_reqs(base, req("R04"), req("R02")))
    assert [r.번호 for r in saved.요구] == ["R04", "R05"]


def test_confirm_twice_is_blocked(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "x"))
    repo.confirm("PBLN_1", "x", "검토자A", "2026-12-17")
    with pytest.raises(ConfirmBlocked) as e:
        repo.confirm("PBLN_1", "x", "검토자A", "2026-12-18")
    assert e.value.failures == ["이미 확정된 판이다"]


def test_confirm_rejects_bad_date(tmp_path):
    repo = CriteriaRepo(tmp_path / "c.sqlite3")
    repo.save(valid("PBLN_1", "x"))
    for bad in ("2026/12/17", "2026-13-01", "", "2026-12-17T00:00"):
        with pytest.raises(ConfirmBlocked) as e:
            repo.confirm("PBLN_1", "x", "검토자A", bad)
        assert e.value.failures == ["확정일이 YYYY-MM-DD 날짜가 아니다"]
