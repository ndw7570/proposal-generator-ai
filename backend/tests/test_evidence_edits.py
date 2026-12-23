import pytest

from notice_analyzer.evidence.model import CaseCard, LinkedCase, ProductCard
from notice_analyzer.evidence.repo import EvidenceRepo

CASE = CaseCard(id="AA-01", 종류="사례", 주장="원래 주장", 출처="L1", 고객="가나공업")
PRODUCT = ProductCard(id="P-01", 대표이름="Alpha AI", 한줄설명="추천", 출처="L2",
                      연결사례=[LinkedCase(id="AA-01", 추정=True)])


@pytest.fixture
def repo(tmp_path):
    r = EvidenceRepo(tmp_path / "e.sqlite3")
    r.upsert_cards([CASE], [PRODUCT])
    return r


def test_edit_protected_fields_marks_them(repo):
    repo.edit_card("AA-01", {"실명허락": "예", "확인상태": "확인됨"})
    assert repo.case("AA-01").실명허락 == "예"
    assert repo.card_state("AA-01").고친칸 == ["실명허락", "확인상태"]


def test_edit_rejects_unknown_or_unprotected_field(repo):
    with pytest.raises(ValueError):
        repo.edit_card("AA-01", {"주장": "바꿈"})
    with pytest.raises(ValueError):
        repo.edit_card("P-01", {"실명허락": "예"})
    with pytest.raises(LookupError):
        repo.edit_card("ZZ-9", {"확인상태": "확인됨"})
    with pytest.raises(ValueError):
        repo.edit_card("AA-01", {"실명허락": "아마"})


def test_reimport_keeps_human_edits_and_records_conflict(repo):
    repo.edit_card("P-01", {"대표이름": "Alpha.AI", "연결사례": [{"id": "AA-01", "추정": False}]})
    repo.upsert_cards([CASE.model_copy(update={"주장": "새 주장"})],
                      [PRODUCT.model_copy(update={"대표이름": "알파", "한줄설명": "새 설명"})])
    product = repo.products()[0]
    assert (product.대표이름, product.한줄설명) == ("Alpha.AI", "새 설명")
    assert product.연결사례 == [LinkedCase(id="AA-01", 추정=False)]
    state = repo.card_state("P-01")
    assert state.충돌 == {"대표이름": "알파", "연결사례": [{"id": "AA-01", "추정": True}]}
    assert repo.case("AA-01").주장 == "새 주장"


def test_reimport_with_same_value_leaves_no_conflict(repo):
    repo.edit_card("P-01", {"대표이름": "Alpha.AI"})
    repo.upsert_cards([], [PRODUCT.model_copy(update={"대표이름": "Alpha.AI"})])
    assert repo.card_state("P-01").충돌 == {}


def test_resolve_conflict(repo):
    repo.edit_card("P-01", {"대표이름": "Alpha.AI"})
    repo.upsert_cards([], [PRODUCT.model_copy(update={"대표이름": "알파"})])
    repo.resolve_conflict("P-01", "대표이름", take_new=True)
    assert repo.products()[0].대표이름 == "알파"
    assert repo.card_state("P-01").충돌 == {}
    assert repo.card_state("P-01").고친칸 == ["대표이름"]
    with pytest.raises(LookupError):
        repo.resolve_conflict("P-01", "대표이름", take_new=False)
