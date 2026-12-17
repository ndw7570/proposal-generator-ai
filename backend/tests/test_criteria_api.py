import io
import json
import zipfile

import httpx
from fastapi.testclient import TestClient

from notice_analyzer.bizinfo import Notice, RemoteFile
from notice_analyzer.criteria.repo import CriteriaRepo
from notice_analyzer.store import NoticeStore
from notice_analyzer.web import create_app

PID = "PBLN_000000000128191"
LIMIT = {"값": None, "단위": "쪽", "공고에없음": True}
REPLY = {
    "유형": "고객향",
    "관문": [{"코드": "G1", "문장": "자격", "통과조건": "충족", "출처": "공고 1장"}],
    "항목": [{"코드": "S1", "배점": 60}, {"코드": "S2", "배점": 40}],
    "요구": [{"문장": "현장 문제를 보여 달라", "출처": "공고 2장", "담당": "기타", "관문": ["G1"]}],
    "한도": {"분량한도": LIMIT, "지원한도": LIMIT, "부담비율": LIMIT, "사업기간": LIMIT},
}


class FakeClient:
    def __init__(self, reply: str | None = None, error: Exception | None = None):
        self.reply = reply if reply is not None else json.dumps(REPLY, ensure_ascii=False)
        self.error = error

    def complete(self, system, user):
        if self.error:
            raise self.error
        return self.reply


def hwpx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec><hp:p><hp:t>{text}</hp:t></hp:p></hs:sec>")
    return buf.getvalue()


def make(tmp_path, with_file=True, reply=None, error=None):
    def handler(request):
        return httpx.Response(200, content=hwpx("평가항목 배점 수행계획 60 창의성 40"))

    store = NoticeStore(tmp_path / "data", http=httpx.Client(transport=httpx.MockTransport(handler)))
    if with_file:
        store.save(Notice(공고ID=PID, 공고명="AX", 대분류="기술", 소관기관="중기부",
                          파일=[RemoteFile(이름="공고문.hwpx", 주소="https://f/p", 구분="공고문")]))
    app = create_app(client=FakeClient(), tmp_root=tmp_path, store=store,
                     criteria_repo=CriteriaRepo(tmp_path / "criteria.sqlite3"),
                     criteria_client=FakeClient(reply, error), criteria_writes_layers=False)
    return TestClient(app)


def draft(client, scope="본사업", overwrite=None):
    body = {"공고ID": PID, "범위": scope}
    if overwrite is not None:
        body["overwrite"] = overwrite
    return client.post("/api/criteria/draft", json=body)


def fixed(body: dict) -> dict:
    body["요구"][0]["담당"] = "S1"
    return body


def test_draft_without_saved_files_is_409(tmp_path):
    r = draft(make(tmp_path, with_file=False))
    assert r.status_code == 409
    assert r.json() == {"detail": "공고 파일을 먼저 가져오세요"}


def test_draft_empty_or_slash_scope_is_422(tmp_path):
    client = make(tmp_path)
    assert draft(client, "  ").status_code == 422
    assert draft(client, "a/b").status_code == 422


def test_draft_bad_reply_is_502(tmp_path):
    r = draft(make(tmp_path, reply="not json"))
    assert r.status_code == 502
    assert r.json()["detail"]


def test_draft_save_confirm_flow(tmp_path):
    client = make(tmp_path)
    r = draft(client)
    assert r.status_code == 200
    body = r.json()
    assert (body["판"], body["상태"]) == (1, "초안")
    assert client.get(f"/api/criteria/{PID}").json() == {"범위들": ["본사업"]}
    assert client.get(f"/api/criteria/{PID}/본사업").json()["요구"][0]["번호"] == "R01"

    exit_r = client.get(f"/api/criteria/{PID}/본사업/exit").json()
    assert exit_r == {"failures": ["담당 항목이 없는 요구 문장: R01"]}

    assert client.put(f"/api/criteria/{PID}/본사업", json=fixed(body)).status_code == 200
    assert client.get(f"/api/criteria/{PID}/본사업/exit").json() == {"failures": []}
    done = client.post(f"/api/criteria/{PID}/본사업/confirm", json={"확정자": "검토자A", "확정일": "2026-12-17"})
    assert done.status_code == 200
    assert (done.json()["상태"], done.json()["확정자"]) == ("확정", "검토자A")


def test_confirm_blocked_returns_failures(tmp_path):
    client = make(tmp_path)
    draft(client)
    r = client.post(f"/api/criteria/{PID}/본사업/confirm", json={"확정자": "검토자A", "확정일": "2026-12-17"})
    assert r.status_code == 422
    assert "담당 항목이 없는 요구 문장: R01" in r.json()["detail"]["failures"]


def test_confirm_nothing_saved_is_404(tmp_path):
    r = make(tmp_path).post(f"/api/criteria/{PID}/없음/confirm", json={"확정자": "검토자A", "확정일": "2026-12-17"})
    assert r.status_code == 404


def test_get_missing_is_404(tmp_path):
    client = make(tmp_path)
    assert client.get(f"/api/criteria/{PID}/없음").status_code == 404
    assert client.get(f"/api/criteria/{PID}/없음/exit").status_code == 404


def test_invalid_id_is_400(tmp_path):
    assert make(tmp_path).get("/api/criteria/bad id").status_code == 400


def test_put_after_confirm_makes_version_2(tmp_path):
    client = make(tmp_path)
    body = fixed(draft(client).json())
    client.put(f"/api/criteria/{PID}/본사업", json=body)
    client.post(f"/api/criteria/{PID}/본사업/confirm", json={"확정자": "검토자A", "확정일": "2026-12-17"})
    r = client.put(f"/api/criteria/{PID}/본사업", json=body)
    assert (r.json()["판"], r.json()["상태"]) == (2, "초안")
    versions = client.get(f"/api/criteria/{PID}/본사업/versions").json()
    assert [(v["판"], v["상태"]) for v in versions] == [(1, "확정"), (2, "초안")]


def test_put_mismatched_path_is_422(tmp_path):
    client = make(tmp_path)
    body = draft(client).json()
    assert client.put(f"/api/criteria/{PID}/다른범위", json=body).status_code == 422
    assert client.put("/api/criteria/PBLN_2/본사업", json=body).status_code == 422


def test_put_slash_scope_in_body_is_422(tmp_path):
    client = make(tmp_path)
    body = draft(client).json() | {"범위": "a/b"}
    assert client.put(f"/api/criteria/{PID}/본사업", json=body).status_code == 422


def confirm(client, 확정일="2026-12-17"):
    return client.post(f"/api/criteria/{PID}/본사업/confirm", json={"확정자": "검토자A", "확정일": 확정일})


def test_draft_on_existing_scope_is_409_without_overwrite(tmp_path):
    client = make(tmp_path)
    body = fixed(draft(client).json())
    client.put(f"/api/criteria/{PID}/본사업", json=body | {"요구": body["요구"] + [
        {"번호": "R02", "문장": "사람이 더함", "출처": "공고 3장", "담당": "S2", "관문": [], "삭제": False}]})
    r = draft(client)
    assert r.status_code == 409
    assert r.json() == {"detail": "이미 기준표가 있습니다. 덮어쓰려면 overwrite=true"}
    assert len(client.get(f"/api/criteria/{PID}/본사업").json()["요구"]) == 2


def test_draft_overwrite_after_confirm_numbers_after_highest(tmp_path):
    client = make(tmp_path)
    client.put(f"/api/criteria/{PID}/본사업", json=fixed(draft(client).json()))
    assert confirm(client).status_code == 200
    r = draft(client, overwrite=True)
    assert r.status_code == 200
    assert (r.json()["판"], r.json()["상태"]) == (2, "초안")
    assert [q["번호"] for q in r.json()["요구"]] == ["R02"]


def test_put_dropping_number_is_422(tmp_path):
    client = make(tmp_path)
    body = draft(client).json()
    r = client.put(f"/api/criteria/{PID}/본사업", json=body | {"요구": []})
    assert r.status_code == 422
    assert "R01" in r.json()["detail"]


def test_put_duplicate_gate_ids_is_422(tmp_path):
    client = make(tmp_path)
    body = draft(client).json()
    gate = body["관문"][0]
    assert gate["id"] == "G1-1"
    assert client.put(f"/api/criteria/{PID}/본사업", json=body | {"관문": [gate, gate]}).status_code == 422


def test_confirm_twice_is_422(tmp_path):
    client = make(tmp_path)
    client.put(f"/api/criteria/{PID}/본사업", json=fixed(draft(client).json()))
    confirm(client)
    r = confirm(client)
    assert r.status_code == 422
    assert r.json()["detail"]["failures"] == ["이미 확정된 판이다"]


def test_confirm_bad_date_is_422(tmp_path):
    client = make(tmp_path)
    client.put(f"/api/criteria/{PID}/본사업", json=fixed(draft(client).json()))
    r = confirm(client, "12/17/2026")
    assert r.status_code == 422
    assert r.json()["detail"]["failures"] == ["확정일이 YYYY-MM-DD 날짜가 아니다"]


def test_scope_dot_names_rejected_and_whitespace_stripped(tmp_path):
    client = make(tmp_path)
    for bad in (".", "..", " .. "):
        assert draft(client, bad).status_code == 422
    r = draft(client, "  본사업  ")
    assert r.status_code == 200 and r.json()["범위"] == "본사업"
    body = r.json() | {"범위": " 본사업"}
    assert client.put(f"/api/criteria/{PID}/%20본사업", json=body).status_code == 422


def test_draft_llm_network_error_is_502(tmp_path):
    r = draft(make(tmp_path, error=httpx.ConnectTimeout("시간 초과")))
    assert r.status_code == 502
    assert "시간 초과" in r.json()["detail"]
