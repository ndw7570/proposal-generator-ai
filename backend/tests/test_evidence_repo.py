import pytest

from notice_analyzer.criteria.model import Requirement
from notice_analyzer.evidence.model import CaseCard, ProductCard
from notice_analyzer.evidence.repo import EvidenceRepo, Project, exit_failures

CASES = [
    CaseCard(id="AA-01", 종류="사례", 주장="가나공업 라인 개선", 출처="L1", 고객="가나공업㈜"),
    CaseCard(id="AA-02", 종류="실적", 주장="납품", 출처="L2", 고객="다라전자", 실명허락="예"),
]
PRODUCTS = [ProductCard(id="P-01", 대표이름="Alpha.AI", 한줄설명="추천", 출처="L3")]
REQS = [
    Requirement(번호="R10", 문장="시스템 구축", 담당="S2"),
    Requirement(번호="R16", 문장="역량", 담당="S5"),
    Requirement(번호="R20", 문장="문제", 담당="S1"),
    Requirement(번호="R21", 문장="지운 것", 담당="S4", 삭제=True),
]


@pytest.fixture
def repo(tmp_path):
    r = EvidenceRepo(tmp_path / "e.sqlite3")
    r.upsert_cards(CASES, PRODUCTS)
    return r


def test_cards_round_trip_and_upsert_replaces(repo):
    assert [c.id for c in repo.cases()] == ["AA-01", "AA-02"]
    repo.upsert_cards([CASES[0].model_copy(update={"주장": "고침"})], [])
    assert repo.case("AA-01").주장 == "고침"
    assert [p.id for p in repo.products()] == ["P-01"]


def test_project_defaults_and_save(repo):
    assert repo.project("PB-1", "범위") == Project()
    saved = Project(고객="가나공업㈜", 산업="사출", 공정=["사출 성형"])
    repo.set_project("PB-1", "범위", saved)
    assert repo.project("PB-1", "범위") == saved


def test_pin_is_idempotent_and_masks_unless_allowed(repo):
    repo.pin("PB-1", "범위", "R16", "AA-01")
    repo.pin("PB-1", "범위", "R16", "AA-01")
    repo.pin("PB-1", "범위", "R16", "AA-02")
    pins = repo.pins("PB-1", "범위")
    assert [(p.R, p.card_id, p.가리기) for p in pins] == [("R16", "AA-01", True), ("R16", "AA-02", False)]
    repo.unpin("PB-1", "범위", "R16", "AA-02")
    assert [p.card_id for p in repo.pins("PB-1", "범위")] == ["AA-01"]


def test_pin_unknown_card_fails(repo):
    with pytest.raises(LookupError):
        repo.pin("PB-1", "범위", "R16", "ZZ-99")


def test_none_mark_conflicts_with_pins(repo):
    repo.pin("PB-1", "범위", "R16", "AA-01")
    with pytest.raises(ValueError):
        repo.set_requirement("PB-1", "범위", "R16", 근거없음=True, 문제유형=[])
    repo.set_requirement("PB-1", "범위", "R10", 근거없음=True, 문제유형=["예측"])
    setting = repo.requirement("PB-1", "범위", "R10")
    assert setting.근거없음 is True and setting.문제유형 == ["예측"]
    with pytest.raises(ValueError):
        repo.pin("PB-1", "범위", "R10", "P-01")


def test_exit_failures(repo):
    failures = exit_failures(repo, "PB-1", "범위", REQS)
    assert failures == [
        "R10(S2): 제품 카드를 고정하거나 「근거 없음」으로 표시하세요",
        "R16(S5): 근거를 고정하거나 「근거 없음」으로 표시하세요",
    ]
    repo.pin("PB-1", "범위", "R10", "AA-01")
    assert exit_failures(repo, "PB-1", "범위", REQS)[0].startswith("R10(S2)")
    repo.pin("PB-1", "범위", "R10", "P-01")
    repo.set_requirement("PB-1", "범위", "R16", 근거없음=True, 문제유형=[])
    assert exit_failures(repo, "PB-1", "범위", REQS) == []


def test_unpin_missing_pin_fails(repo):
    with pytest.raises(LookupError):
        repo.unpin("PB-1", "범위", "R16", "AA-01")


def test_masking_follows_current_permission(repo):
    repo.pin("PB-1", "범위", "R16", "AA-02")
    repo.upsert_cards([CASES[1].model_copy(update={"실명허락": "모름"})], [])
    assert repo.pins("PB-1", "범위")[0].가리기 is True
