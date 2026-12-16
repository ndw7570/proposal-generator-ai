import io
import json
import zipfile

from fastapi.testclient import TestClient

from notice_analyzer.web import create_app

TABLE = "평가항목 배점 구축 필요성 30 지원 적정성 70 총점 100"
ANSWER = json.dumps({"유형": "A", "총점": 100,
                     "항목": [{"대항목": "구축 필요성", "배점": 30}, {"대항목": "지원 적정성", "배점": 70}]},
                    ensure_ascii=False)


class FakeClient:
    def complete(self, system, user):
        return ANSWER


def _hwpx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec><hp:p><hp:t>{text}</hp:t></hp:p></hs:sec>")
    return buf.getvalue()


def _client(tmp_path, **kw):
    return TestClient(create_app(client=FakeClient(), tmp_root=tmp_path, **kw))


def test_index_served(tmp_path):
    r = _client(tmp_path).get("/")
    assert r.status_code == 200
    assert "공고 분석" in r.text


def test_analyze_endpoint(tmp_path):
    files = [("files", ("공고문.hwpx", _hwpx_bytes(TABLE), "application/octet-stream"))]
    r = _client(tmp_path).post("/api/analyze?mode=llm", files=files)
    assert r.status_code == 200
    body = r.json()
    assert body["결과"][0]["채점표"]["유형"] == "A"
    assert body["파일들"][0]["파일"] == "공고문.hwpx"


def test_upload_saved_under_temp_and_cleaned(tmp_path):
    files = [("files", ("a.hwpx", _hwpx_bytes(TABLE), "application/octet-stream"))]
    _client(tmp_path).post("/api/analyze", files=files)
    assert list(tmp_path.iterdir()) == []


def test_path_in_filename_stripped(tmp_path):
    files = [("files", ("../../evil.hwpx", _hwpx_bytes(TABLE), "application/octet-stream"))]
    r = _client(tmp_path).post("/api/analyze?mode=llm", files=files)
    assert r.json()["파일들"][0]["파일"] == "evil.hwpx"
    assert not (tmp_path.parent / "evil.hwpx").exists()


def test_rejects_over_limit(tmp_path):
    files = [("files", ("big.pdf", b"0" * 2048, "application/pdf"))]
    r = _client(tmp_path, max_bytes=1024).post("/api/analyze", files=files)
    assert r.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_health_reports_model(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test/v1")
    monkeypatch.setenv("LLM_MODEL", "m1")
    r = TestClient(create_app(tmp_root=tmp_path)).get("/api/health")
    assert r.json() == {"llm": "http://llm.test/v1", "model": "m1"}


def test_same_name_uploads_both_analyzed(tmp_path):
    files = [("files", ("same.hwpx", _hwpx_bytes(TABLE), "application/octet-stream")),
             ("files", ("same.hwpx", _hwpx_bytes("선착순 모집"), "application/octet-stream"))]
    body = _client(tmp_path).post("/api/analyze?mode=llm", files=files).json()
    assert sorted(f["상태"] for f in body["파일들"]) == ["ok · 판정 A", "ok · 후보 없음"]


def test_limited_copy_stops_reading_early(tmp_path):
    import pytest

    from notice_analyzer.web import _copy_limited

    class Stream:
        reads = 0

        def read(self, n):
            Stream.reads += 1
            return b"x" * n

    with pytest.raises(OverflowError):
        _copy_limited(Stream(), tmp_path / "o.bin", limit=10, chunk=4)
    assert Stream.reads <= 4


def test_index_has_notice_flow(tmp_path):
    text = _client(tmp_path).get("/").text
    for label in ("공고 목록", "가져오기", "채점표 분석하기", "직접 올리기"):
        assert label in text, label


def test_index_shows_category_and_share_columns(tmp_path):
    r = _client(tmp_path).get("/")
    assert "분량" in r.text and "표준분류" in r.text
    assert "function pct(" in r.text  # 예전 결과(분량비율 없음)는 "-" 로 보인다


def test_index_has_review_button(tmp_path):
    r = _client(tmp_path).get("/")
    assert "LLM 검토" in r.text and "/api/review-models" in r.text


def test_index_has_llm_button(tmp_path):
    r = _client(tmp_path).get("/")
    assert "LLM 분석" in r.text and "mode=llm" in r.text


def test_index_has_quick_check(tmp_path):
    r = _client(tmp_path).get("/")
    # 세 버튼은 카나나 연결과 상관없이 늘 같은 줄에 있다
    for bid in ('id="b-analyze"', 'id="b-check"', 'id="b-llm"', 'id="run"', 'id="run-check"', 'id="run-llm"'):
        assert bid in r.text, bid


def test_upload_llm_analyze_model_must_be_in_llm_list(tmp_path):
    picked = []

    def factory(model):
        picked.append(model)
        return FakeClient()
    c = _client(tmp_path, review_client=factory, review_models=["m-a"])
    files = [("files", ("a.hwpx", _hwpx_bytes(TABLE), "application/octet-stream"))]
    assert c.post("/api/analyze?mode=llm&model=nope", files=files).status_code == 400
    assert c.post("/api/analyze?mode=llm&model=m-a", files=files).status_code == 200 and picked == ["m-a"]


def test_index_separates_llm_and_decision_model(tmp_path):
    r = _client(tmp_path).get("/")
    assert "llmmodel" in r.text and "결정모델" in r.text


class FakeKananaAll:
    def __init__(self):
        self.states = []

    def decide(self, state, questions):
        self.states.append(state)
        return {k: {"type": "noul", "noul": 0.9} for k in questions}


def test_upload_check_reads_uploaded_source(tmp_path):
    from test_tables import _hwpx_with_table
    f = tmp_path / "src.hwpx"
    _hwpx_with_table(f, [(0, 0, "평가항목", 1), (0, 1, "배점", 1),
                         (1, 0, "기술성", 1), (1, 1, "60", 1), (2, 0, "사업성", 1), (2, 1, "40", 1)])
    k = FakeKananaAll()
    c = _client(tmp_path, kanana_client=k)
    files = [("files", ("공고문.hwpx", f.read_bytes(), "application/octet-stream"))]
    rep = c.post("/api/analyze", files=files).json()  # 규칙
    assert len(rep["결과"]) == 1
    r = c.post("/api/check", files=files, data={"report": json.dumps(rep, ensure_ascii=False)})
    assert r.status_code == 200 and r.json()["검토"][0]["판정"] == "확인"
    assert "기술성 | 60" in k.states[0]


def test_upload_check_without_kanana_is_400(tmp_path):
    c = _client(tmp_path, kanana_client=None)
    files = [("files", ("a.hwpx", _hwpx_bytes(TABLE), "application/octet-stream"))]
    r = c.post("/api/check", files=files, data={"report": json.dumps({"파일들": [], "결과": []})})
    assert r.status_code == 400
