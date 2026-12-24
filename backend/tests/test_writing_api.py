import pytest
from fastapi.testclient import TestClient

from notice_analyzer.criteria.model import Criteria, Gate, Item, Limit, Limits, Requirement
from notice_analyzer.criteria.repo import CriteriaRepo
from notice_analyzer.evidence.model import CaseCard, ProductCard
from notice_analyzer.evidence.repo import EvidenceRepo
from notice_analyzer.store import NoticeStore
from notice_analyzer.web import create_app
from notice_analyzer.writing.local_model import LocalModel
from notice_analyzer.writing.model import LedgerRow
from notice_analyzer.writing.repo import WritingRepo

PID = "PBLN_000000000128191"
SCOPE = "테마"
BASE = f"/api/writing/{PID}/{SCOPE}"


class NoLLM:
    def complete(self, system, user):
        raise AssertionError("쓰지 않는다")


class FakeModel:
    def ask_json(self, system, user):
        if "사업 구상이다" in user:
            return {"items": [{"type": "실행", "text": "수집 서버 구축", "org": "가나테크", "year": "1년차", "quote": "q"}]}
        if "고객 자료다" in user:
            return {"values": [{"name": "불량률", "value": "3.2", "unit": "%", "meaning": "기준값", "quote": "q"}], "problems": []}
        return {"R01": {"ids": ["C-01"], "reason": ""}}

    def ask(self, system, user):
        return "◦ 데이터 수집\n- 수집 서버 구축 (가나테크) [근거 C-01] (R01)\n- 불량률 3.2% [근거 B-01]"


def criteria() -> Criteria:
    limits = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True) for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(공고ID=PID, 범위=SCOPE, 유형="고객향", 관문=[Gate(코드="G1", 문장="g", 출처="공고")],
                    항목=[Item(코드="S1", 배점=40), Item(코드="S2", 배점=60)],
                    요구=[Requirement(번호="R01", 문장="수집 체계", 출처="공고", 담당="S2")], 한도=limits)


@pytest.fixture
def setup(tmp_path):
    crit = CriteriaRepo(tmp_path / "c.sqlite3")
    evidence = EvidenceRepo(tmp_path / "e.sqlite3")
    evidence.upsert_cards([CaseCard(id="AA-01", 종류="사례", 주장="가나공업 불량 감소", 출처="L1", 고객="가나공업", 산업="사출")],
                          [ProductCard(id="P-01", 대표이름="Alpha.AI", 한줄설명="추천", 출처="L2")])
    app = create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n"), criteria_repo=crit, criteria_client=NoLLM(),
                     evidence_repo=evidence, kanana_client=None, writing_repo=WritingRepo(tmp_path / "w.sqlite3"),
                     writing_model=FakeModel, tmp_root=tmp_path)
    return TestClient(app), crit, evidence


def test_whole_one_section_flow(setup):
    client, crit, evidence = setup
    assert client.get(f"{BASE}/toc").status_code == 409
    crit.save(criteria())
    crit.confirm(PID, SCOPE, "검토자", "2026-12-24")
    assert client.get("/api/writing/projects").json()[0]["목차상태"] == "없음"

    toc = client.get(f"{BASE}/toc").json()
    assert toc["저장됨"] is False and [s["주S"] for s in toc["목차"]["섹션"]] == ["S1", "S2"]
    assert client.get(f"{BASE}/ledger").status_code == 409
    assert client.post(f"{BASE}/toc/confirm", json={"이름": " "}).status_code == 422
    confirmed = client.post(f"{BASE}/toc/confirm", json={"이름": "담당"}).json()
    assert confirmed["목차"]["상태"] == "확정"

    files = [("files", ("구상.txt", "수집 서버 구축은 가나테크가 1년차에".encode(), "text/plain"))]
    ledger = client.post(f"{BASE}/ledger/files", params={"종류": "계획"}, files=files).json()
    assert ledger["줄"][0]["id"] == "C-01" and ledger["줄"][0]["섹션"] == "2"
    files = [("files", ("고객.txt", "불량률 3.2%".encode(), "text/plain"))]
    ledger = client.post(f"{BASE}/ledger/files", params={"종류": "현황"}, files=files).json()
    assert "미확인 줄: C-01, B-01" in ledger["실패"]
    for row_id in ("C-01", "B-01"):
        ledger = client.post(f"{BASE}/ledger/rows/{row_id}/confirm", json={"이름": "담당"}).json()
    added = client.post(f"{BASE}/ledger/rows", json={"종류": "목표", "이름": "불량률 목표", "값": "1", "단위": "%", "입력자": "담당"}).json()
    assert added["줄"][-1]["출처"] == "담당자 입력(담당)" and added["실패"] == []

    assert client.post(f"{BASE}/drafts/2/generate").status_code == 409
    evidence.pin(PID, SCOPE, "R01", "P-01")
    draft = client.post(f"{BASE}/drafts/2/generate").json()
    assert draft["본문"].startswith("◦ 구축 범위") and "NEEDS DATA" not in draft["본문"]
    saved = client.put(f"{BASE}/drafts/2", json={"본문": draft["본문"] + "\n- 고침", "고친사람": "담당"}).json()
    assert saved["잠금"] is True
    assert client.post(f"{BASE}/drafts/2/generate").status_code == 409
    assert client.post(f"{BASE}/drafts/2/unlock").json()["잠금"] is False

    items = client.get(f"{BASE}/review").json()
    assert {"섹션": "1", "code": "7-11", "line": 0, "message": "초안 없음"} in items
    exported = client.get(f"{BASE}/export.md")
    assert exported.status_code == 200 and "[근거" not in exported.text.split("## 근거 목록")[0]


def test_bad_file_and_public_model(setup, tmp_path):
    client, crit, evidence = setup
    crit.save(criteria())
    crit.confirm(PID, SCOPE, "검토자", "2026-12-24")
    client.post(f"{BASE}/toc/confirm", json={"이름": "담당"})
    bad = client.post(f"{BASE}/ledger/files", params={"종류": "현황"}, files=[("files", ("x.docx", b"zz", "application/octet-stream"))])
    assert bad.status_code == 422 and "x.docx" in bad.json()["detail"]

    public = create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n2"), criteria_repo=crit, criteria_client=NoLLM(),
                        evidence_repo=evidence, kanana_client=None, writing_repo=WritingRepo(tmp_path / "w.sqlite3"),
                        writing_model=lambda: LocalModel("https://api.example.com/v1", "m"), tmp_root=tmp_path)
    files = [("files", ("구상.txt", "내용".encode(), "text/plain"))]
    assert TestClient(public).post(f"{BASE}/ledger/files", params={"종류": "계획"}, files=files).status_code == 503


class EmptyPlanModel(FakeModel):
    def ask(self, system, user):
        return "- 불량률 3.2% [근거 B-01]"


def test_preview_runs_without_confirmation_and_changes_nothing(tmp_path):
    crit = CriteriaRepo(tmp_path / "c.sqlite3")
    evidence = EvidenceRepo(tmp_path / "e.sqlite3")
    evidence.upsert_cards([], [ProductCard(id="P-01", 대표이름="Alpha.AI", 한줄설명="추천", 출처="L2")])
    writing = WritingRepo(tmp_path / "w.sqlite3")
    app = create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n"), criteria_repo=crit, criteria_client=NoLLM(),
                     evidence_repo=evidence, kanana_client=None, writing_repo=writing, writing_model=EmptyPlanModel,
                     tmp_root=tmp_path, writing_start=lambda job: job())
    client = TestClient(app)
    assert client.post(f"{BASE}/preview").status_code == 404
    crit.save(criteria())
    writing.add_rows(PID, SCOPE, [LedgerRow(종류="현황", 이름="불량률", 값="3.2", 단위="%", 출처="f")])
    started = client.post(f"{BASE}/preview").json()
    assert started["상태"] == "진행 중" and started["표시"] == "미확인 초안"
    done = client.get(f"{BASE}/preview").json()
    assert done["상태"] == "완료" and [s["섹션"] for s in done["섹션"]] == ["1", "2"]
    s2 = done["섹션"][1]
    assert "NEEDS DATA(사업 구상 없음)" in s2["본문"]
    assert s2["미확인값"] == 1 and s2["AI기본값"] == 3
    assert writing.rows(PID, SCOPE)[0].상태 == "AI 추출 · 미확인"
    assert writing.drafts(PID, SCOPE) == [] and writing.toc(PID, SCOPE) is None
    assert evidence.pins(PID, SCOPE) == []


def test_preview_failure_is_recorded(tmp_path):
    class Broken(FakeModel):
        def ask(self, system, user):
            raise RuntimeError("모델 꺼짐")

    crit = CriteriaRepo(tmp_path / "c.sqlite3")
    crit.save(criteria())
    writing = WritingRepo(tmp_path / "w.sqlite3")
    app = create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n"), criteria_repo=crit, criteria_client=NoLLM(),
                     evidence_repo=EvidenceRepo(tmp_path / "e.sqlite3"), kanana_client=None, writing_repo=writing,
                     writing_model=Broken, tmp_root=tmp_path, writing_start=lambda job: job())
    client = TestClient(app)
    client.post(f"{BASE}/preview")
    failed = client.get(f"{BASE}/preview").json()
    assert failed["상태"] == "실패" and "모델 꺼짐" in failed["오류"]
