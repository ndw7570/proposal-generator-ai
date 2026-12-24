import pytest
from fastapi.testclient import TestClient

from notice_analyzer.criteria.repo import CriteriaRepo
from notice_analyzer.evidence.model import CaseCard
from notice_analyzer.evidence.repo import EvidenceRepo
from notice_analyzer.store import NoticeStore
from notice_analyzer.web import create_app
from notice_analyzer.writing.draft import card_sources
from notice_analyzer.writing.local_model import LocalModel, NotLocal
from notice_analyzer.writing.model import LedgerRow, Preview, Section, SectionDraft, Toc
from notice_analyzer.writing.repo import WritingRepo
from notice_analyzer.writing.review import export_markdown

from test_writing_api import BASE, PID, SCOPE, FakeModel, NoLLM, criteria

SECRET = CaseCard(id="AA-01", 종류="사례", 주장="대한정밀 라인 개선", 출처="대한정밀 납품확인서", 규모="대한정밀 3개 라인",
                  고객="대한정밀", 산업="금속", 실명허락="아니오")


def test_every_card_field_is_masked():
    assert "대한정밀" not in card_sources([SECRET], [])["AA-01"]
    toc = Toc(공고ID="P", 범위="s", 기준표판=1, 섹션=[Section(번호="1", 제목="역량", 주S="S5", 필수요소=["e"])])
    text = export_markdown([SectionDraft(섹션="1", 본문="사례 [근거 AA-01]")], toc, [], [SECRET], "사업", "t")
    assert "대한정밀" not in text and "금속 A사" in text


@pytest.mark.parametrize("url", ["http://10.evil.com/v1", "http://localhost.attacker.io/v1", "https://api.example.com/x//127.0.0.1/v1"])
def test_lookalike_hosts_are_refused(url):
    with pytest.raises(NotLocal):
        LocalModel(url, "m")


@pytest.mark.parametrize("url", ["http://192.168.0.111:11434/v1", "http://localhost:11434/v1", "http://[::1]:11434/v1",
                                 "http://host.docker.internal:11434/v1", "http://172.20.1.2/v1"])
def test_private_hosts_are_allowed(url):
    LocalModel(url, "m")


@pytest.fixture
def app(tmp_path):
    crit = CriteriaRepo(tmp_path / "c.sqlite3")
    writing = WritingRepo(tmp_path / "w.sqlite3")
    client = TestClient(create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n"), criteria_repo=crit, criteria_client=NoLLM(),
                                   evidence_repo=EvidenceRepo(tmp_path / "e.sqlite3"), kanana_client=None, writing_repo=writing,
                                   writing_model=FakeModel, tmp_root=tmp_path, writing_start=lambda job: None))
    crit.save(criteria())
    crit.confirm(PID, SCOPE, "검토자", "2026-12-24")
    return client, crit, writing


def test_new_criteria_version_does_not_block_and_flags_toc(app):
    client, crit, writing = app
    client.post(f"{BASE}/toc/confirm", json={"이름": "담당"})
    next_version = crit.latest(PID, SCOPE).model_copy(update={"상태": "초안", "판": 2})
    crit.save(next_version)
    assert client.get(f"{BASE}/ledger").status_code == 200
    assert client.get(f"{BASE}/toc").json()["다시확인"] is False
    crit.confirm(PID, SCOPE, "검토자", "2026-12-25")
    assert client.get(f"{BASE}/toc").json()["다시확인"] is True


def test_failed_second_file_leaves_ledger_unchanged(tmp_path, app):
    client, crit, writing = app
    client.post(f"{BASE}/toc/confirm", json={"이름": "담당"})
    files = [("files", ("a.txt", "가".encode(), "text/plain")), ("files", ("b.txt", "나".encode("cp949"), "text/plain"))]
    bad = client.post(f"{BASE}/ledger/files", params={"종류": "계획"}, files=files)
    assert bad.status_code == 422 and "b.txt" in bad.json()["detail"]
    assert writing.rows(PID, SCOPE) == []

    class SecondFails(FakeModel):
        calls = 0

        def ask_json(self, system, user):
            SecondFails.calls += 1
            if SecondFails.calls == 2:
                raise RuntimeError("JSON 답을 두 번 못 받았다")
            return super().ask_json(system, user)

    failing = TestClient(create_app(client=NoLLM(), store=NoticeStore(tmp_path / "n3"), criteria_repo=crit, criteria_client=NoLLM(),
                                    evidence_repo=EvidenceRepo(tmp_path / "e.sqlite3"), kanana_client=None, writing_repo=writing,
                                    writing_model=SecondFails, tmp_root=tmp_path))
    files = [("files", ("a.txt", "가".encode(), "text/plain")), ("files", ("c.txt", "다".encode(), "text/plain"))]
    assert failing.post(f"{BASE}/ledger/files", params={"종류": "계획"}, files=files).status_code == 502
    assert writing.rows(PID, SCOPE) == []


def test_stale_running_preview_is_reported_as_stopped(app):
    client, crit, writing = app
    writing.save_preview(PID, SCOPE, Preview(만든시각="t", 전체섹션=3))
    got = client.get(f"{BASE}/preview").json()
    assert got["상태"] == "실패" and "중단" in got["오류"]


def test_conflict_row_needs_the_other_value_removed(app):
    client, crit, writing = app
    client.post(f"{BASE}/toc/confirm", json={"이름": "담당"})
    writing.add_rows(PID, SCOPE, [LedgerRow(종류="현황", 이름="불량률", 값="3", 출처="a")])
    writing.add_rows(PID, SCOPE, [LedgerRow(종류="현황", 이름="불량률", 값="4", 출처="b")])
    assert client.post(f"{BASE}/ledger/rows/B-02/confirm", json={"이름": "담당"}).status_code == 409
    client.delete(f"{BASE}/ledger/rows/B-01")
    assert client.post(f"{BASE}/ledger/rows/B-02/confirm", json={"이름": "담당"}).status_code == 200
