from datetime import date

import pytest
from fastapi.testclient import TestClient

from notice_analyzer.criteria.model import Criteria, Gate, Item, Limit, Limits, Requirement
from notice_analyzer.criteria.repo import CriteriaRepo
from notice_analyzer.evidence.model import CaseCard, LinkedCase, ProductCard
from notice_analyzer.evidence.repo import EvidenceRepo
from notice_analyzer.store import NoticeStore
from notice_analyzer.web import create_app

PID = "PBLN_000000000128191"
SCOPE = "테마"
BASE = f"/api/evidence/{PID}/{SCOPE}"


class NoLLM:
    def complete(self, system, user):
        raise AssertionError("4단계는 모델을 부르지 않는다")


def criteria() -> Criteria:
    limits = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True) for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(
        공고ID=PID, 범위=SCOPE, 유형="고객향", 관문=[Gate(코드="G1", 문장="g", 출처="공고 1장")],
        항목=[Item(코드="S2", 배점=50), Item(코드="S5", 배점=50)],
        요구=[Requirement(번호="R01", 문장="구축", 출처="공고", 담당="S2"),
              Requirement(번호="R02", 문장="역량", 출처="공고", 담당="S5")],
        한도=limits,
    )


@pytest.fixture
def setup(tmp_path):
    crit = CriteriaRepo(tmp_path / "c.sqlite3")
    evidence = EvidenceRepo(tmp_path / "e.sqlite3")
    evidence.upsert_cards(
        [CaseCard(id="AA-01", 종류="사례", 주장="가나공업 라인 개선", 출처="L1", 고객="가나공업", 산업="사출",
                  문제유형=["예측"], 효과수치="3% → 1%", 연도=date.today().year, 상태="완료")],
        [ProductCard(id="P-01", 대표이름="Alpha.AI", 한줄설명="추천", 출처="L2", 문제유형=["예측"],
                     연결사례=[LinkedCase(id="AA-01", 추정=True)])],
    )
    app = create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n"), criteria_repo=crit,
                     criteria_client=NoLLM(), evidence_repo=evidence, kanana_client=None)
    return TestClient(app), crit


def confirm(crit: CriteriaRepo):
    crit.save(criteria())
    crit.confirm(PID, SCOPE, "검토자", "2026-12-23")


def test_requires_confirmed_criteria(setup):
    client, crit = setup
    assert client.get(f"{BASE}/requirements").status_code == 409
    crit.save(criteria())
    assert client.get(f"{BASE}/exit").status_code == 409


def test_cards_show_check_reasons_and_masked_sentence(setup):
    client, _ = setup
    body = client.get("/api/evidence/cards").json()
    case = body["cases"][0]
    assert case["확인사유"] == ["수치 증빙 없음"]
    assert case["초안문장"] == "사출 A사 라인 개선"
    assert case["초안효과"] == "3% → 1%"
    assert body["products"][0]["구분명"] == "판매·개발 중"


def test_flow_candidates_pin_none_exit(setup):
    client, crit = setup
    confirm(crit)
    client.put(f"{BASE}/project", json={"고객": "가나공업", "산업": "사출", "공정": []})
    client.put(f"{BASE}/requirements/R02", json={"근거없음": False, "문제유형": ["예측"]})
    found = client.get(f"{BASE}/candidates", params={"R": "R02"}).json()
    assert [(c["id"], c["score"]) for c in found["추천"]] == [("AA-01", 7), ("P-01", 1)]
    assert len(found["전체"]) == 2
    assert client.get(f"{BASE}/exit").json() == [
        "R01(S2): 제품 카드를 고정하거나 「근거 없음」으로 표시하세요",
        "R02(S5): 근거를 고정하거나 「근거 없음」으로 표시하세요",
    ]
    pins = client.post(f"{BASE}/pins", json={"R": "R02", "card_id": "AA-01"}).json()
    assert pins == [{"R": "R02", "card_id": "AA-01", "가리기": True}]
    assert client.put(f"{BASE}/requirements/R02", json={"근거없음": True, "문제유형": []}).status_code == 409
    assert client.put(f"{BASE}/requirements/R01", json={"근거없음": True, "문제유형": []}).status_code == 200
    assert client.get(f"{BASE}/exit").json() == []
    assert client.delete(f"{BASE}/pins", params={"R": "R02", "card_id": "AA-01"}).json() == []
    assert client.delete(f"{BASE}/pins", params={"R": "R02", "card_id": "AA-01"}).status_code == 404


def test_pin_errors(setup):
    client, crit = setup
    confirm(crit)
    assert client.post(f"{BASE}/pins", json={"R": "R02", "card_id": "ZZ-9"}).status_code == 404
    assert client.post(f"{BASE}/pins", json={"R": "R99", "card_id": "AA-01"}).status_code == 404


def test_linked_cases(setup):
    client, _ = setup
    assert client.get("/api/evidence/products/P-01/linked").json()[0]["추정"] is True
    assert client.get("/api/evidence/products/P-99/linked").status_code == 404


def test_edit_card_and_resolve_conflict(setup):
    client, _ = setup
    assert client.patch("/api/evidence/cards/P-01", json={"대표이름": "Alpha AI"}).json()["고친칸"] == ["대표이름"]
    assert client.patch("/api/evidence/cards/P-01", json={"한줄설명": "x"}).status_code == 422
    assert client.patch("/api/evidence/cards/ZZ-9", json={"확인상태": "확인됨"}).status_code == 404
    assert client.get("/api/evidence/cards").json()["products"][0]["편집"]["고친칸"] == ["대표이름"]
    assert client.post("/api/evidence/cards/P-01/conflicts/대표이름", json={"take_new": True}).status_code == 404
