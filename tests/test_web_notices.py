import io
import json
import zipfile

import httpx
from fastapi.testclient import TestClient

from notice_analyzer.bizinfo import BizinfoError, Notice, RemoteFile
from notice_analyzer.store import NoticeStore
from notice_analyzer.web import create_app

PID = "PBLN_000000000128191"
ANSWER = json.dumps({"유형": "A", "총점": 100,
                     "항목": [{"대항목": "수행계획", "배점": 60}, {"대항목": "창의성", "배점": 40}]},
                    ensure_ascii=False)


def hwpx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec><hp:p><hp:t>{text}</hp:t></hp:p></hs:sec>")
    return buf.getvalue()


class FakeLLM:
    calls = 0

    def complete(self, system, user):
        FakeLLM.calls += 1
        return ANSWER


class FakeBizinfo:
    def __init__(self, notices=None, error=None):
        self.notices, self.error, self.calls = notices or [], error, 0

    def fetch_all(self):
        self.calls += 1
        if self.error:
            raise BizinfoError(self.error)
        return self.notices


def make(tmp_path, notices=None, error=None, files=None, **app_kw):
    files = files if files is not None else {"https://f/p": hwpx("평가항목 배점 수행계획 60 창의성 40")}

    def handler(request):
        body = files.get(str(request.url))
        return httpx.Response(200, content=body) if body is not None else httpx.Response(404)

    biz = FakeBizinfo(notices if notices is not None else [
        Notice(공고ID=PID, 공고명="AX 기술개발", 대분류="기술", 소관기관="중기부",
               파일=[RemoteFile(이름="공고문.hwpx", 주소="https://f/p", 구분="공고문")]),
        Notice(공고ID="PBLN_2", 공고명="정책자금 융자", 대분류="금융"),
    ], error)
    store = NoticeStore(tmp_path / "data", http=httpx.Client(transport=httpx.MockTransport(handler)))
    app = create_app(client=FakeLLM(), tmp_root=tmp_path, bizinfo=biz, store=store, **app_kw)
    return TestClient(app), biz, store


def test_list_default_excludes_finance(tmp_path):
    c, _, _ = make(tmp_path)
    body = c.get("/api/notices").json()
    assert [n["공고ID"] for n in body["공고"]] == [PID]
    assert body["전체"] == 2
    assert body["공고"][0]["저장됨"] is False


def test_list_cached_and_refresh(tmp_path):
    c, biz, _ = make(tmp_path)
    c.get("/api/notices")
    c.get("/api/notices?q=AX")
    assert biz.calls == 1
    c.get("/api/notices?refresh=true")
    assert biz.calls == 2


def test_list_error_is_502_with_reason(tmp_path):
    c, _, _ = make(tmp_path, error="API 거부: 존재하지 않는 인증키 입니다.")
    r = c.get("/api/notices")
    assert r.status_code == 502
    assert "존재하지 않는 인증키" in r.json()["detail"]


def test_fetch_saves_files_with_fresh_list(tmp_path):
    c, biz, store = make(tmp_path)
    c.get("/api/notices")
    r = c.post(f"/api/notices/{PID}/fetch")
    assert r.status_code == 200
    assert r.json() == {"저장": ["공고문.hwpx"], "실패": []}
    assert biz.calls == 2  # 내려받기 주소 만료 대비: 가져오기 때 새로 불러온다
    assert c.get("/api/notices").json()["공고"][0]["저장됨"] is True


def test_fetch_unknown_notice_404(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.post("/api/notices/PBLN_999/fetch").status_code == 404


def test_bad_id_400(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.post("/api/notices/..%2Fetc/fetch").status_code in (400, 404)
    assert c.post("/api/notices/abc/analyze").status_code == 400
    assert c.get("/api/notices/abc").status_code == 400


def test_analyze_before_fetch_400(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post(f"/api/notices/{PID}/analyze")
    assert r.status_code == 400
    assert "가져오기" in r.json()["detail"]


def test_analyze_after_fetch_and_cached_result(tmp_path):
    c, _, _ = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    body = c.post(f"/api/notices/{PID}/analyze", params={"mode": "llm"}).json()
    assert body["결과"][0]["채점표"]["유형"] == "A"
    detail = c.get(f"/api/notices/{PID}").json()
    assert detail["공고"]["공고명"] == "AX 기술개발"
    assert detail["저장파일"] == ["공고문.hwpx"]
    assert detail["결과"]["결과"][0]["채점표"]["유형"] == "A"


def test_detail_unsaved(tmp_path):
    c, _, _ = make(tmp_path)
    c.get("/api/notices")
    d = c.get(f"/api/notices/{PID}").json()
    assert d["공고"]["공고ID"] == PID and d["저장파일"] == [] and d["결과"] is None


def test_busy_notice_returns_409(tmp_path):
    c, _, store = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    with store.lock(PID):
        assert c.post(f"/api/notices/{PID}/fetch").status_code == 409
        r = c.post(f"/api/notices/{PID}/analyze")
        assert r.status_code == 409
        assert "처리 중" in r.json()["detail"]


def test_saved_file_open_and_download(tmp_path):
    c, _, _ = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    r = c.get(f"/api/notices/{PID}/files/공고문.hwpx")
    assert r.status_code == 200
    assert r.content[:2] == b"PK"
    assert "inline" in r.headers["content-disposition"]
    d = c.get(f"/api/notices/{PID}/files/공고문.hwpx?download=true")
    assert "attachment" in d.headers["content-disposition"]


def test_pdf_served_inline_as_pdf(tmp_path):
    files = {"https://f/p": b"%PDF-1.4 test"}
    notices = [Notice(공고ID=PID, 공고명="x", 대분류="기술",
                      파일=[RemoteFile(이름="공고문.pdf", 주소="https://f/p", 구분="공고문")])]
    c, _, _ = make(tmp_path, notices=notices, files=files)
    c.post(f"/api/notices/{PID}/fetch")
    r = c.get(f"/api/notices/{PID}/files/공고문.pdf")
    assert r.headers["content-type"] == "application/pdf"


def test_file_route_rejects_unknown_and_traversal(tmp_path):
    c, _, _ = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    assert c.get(f"/api/notices/{PID}/files/없는파일.pdf").status_code == 404
    assert c.get(f"/api/notices/{PID}/files/..%2Fmeta.json").status_code == 404
    assert c.get("/api/notices/abc/files/a.pdf").status_code == 400


# ---- AI 검토 ----

class FakeReviewer:
    def __init__(self):
        self.users, self.models = [], []

    def factory(self, model):
        self.models.append(model)
        outer = self

        class C:
            def complete(self, system, user):
                outer.users.append(user)
                return '{"판정":"일치","문제":[]}'
        return C()


def make_review(tmp_path):
    from test_tables import _hwpx_with_table
    store = NoticeStore(tmp_path / "data")
    files = tmp_path / "data" / "notices" / PID / "files"
    files.mkdir(parents=True)
    _hwpx_with_table(files / "공고문.hwpx", [(0, 0, "평가항목", 1), (0, 1, "배점", 1),
                                           (1, 0, "기술성", 1), (1, 1, "60", 1), (2, 0, "사업성", 1), (2, 1, "40", 1)])
    store.save_result(PID, {"파일들": [], "결과": [{"경고": [], "채점표": {
        "유형": "A", "총점": 100, "항목": [{"대항목": "기술성", "배점": 60}, {"대항목": "사업성", "배점": 40}],
        "출처": {"파일": "공고문.hwpx", "근거": "표 인식(규칙) · 표1"}}}]})
    rv = FakeReviewer()
    app = create_app(client=FakeLLM(), tmp_root=tmp_path, bizinfo=FakeBizinfo(), store=store,
                     review_client=rv.factory, review_models=["m-big", "m-small"])
    return TestClient(app), rv


def test_review_models_listed(tmp_path):
    c, _ = make_review(tmp_path)
    assert c.get("/api/review-models").json() == {"모델": ["m-big", "m-small"]}


def test_review_saved_rubric_against_source_table(tmp_path):
    c, rv = make_review(tmp_path)
    r = c.post(f"/api/notices/{PID}/review", params={"index": 0, "model": "m-small"})
    assert r.status_code == 200
    body = r.json()
    assert body["판정"] == "일치" and body["모델"] == "m-small" and isinstance(body["초"], float)
    assert rv.models == ["m-small"] and "기술성 | 60" in rv.users[0]


def test_review_rejects_unknown_model_and_bad_index(tmp_path):
    c, _ = make_review(tmp_path)
    assert c.post(f"/api/notices/{PID}/review", params={"index": 0, "model": "evil"}).status_code == 400
    assert c.post(f"/api/notices/{PID}/review", params={"index": 5, "model": "m-big"}).status_code == 404


def test_review_without_result_is_400(tmp_path):
    c, _ = make_review(tmp_path)
    assert c.post("/api/notices/PBLN_000000000000001/review", params={"index": 0, "model": "m-big"}).status_code == 400


def test_analyze_default_is_rule_only(tmp_path):
    c, _, _ = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    FakeLLM.calls = 0
    body = c.post(f"/api/notices/{PID}/analyze").json()
    assert FakeLLM.calls == 0 and body["결과"] == []
    assert body["파일들"][0]["상태"] == "ok · 표 인식 없음"


def test_analyze_bad_mode_rejected(tmp_path):
    c, _, _ = make(tmp_path)
    c.post(f"/api/notices/{PID}/fetch")
    assert c.post(f"/api/notices/{PID}/analyze", params={"mode": "x"}).status_code == 422


class FakeKanana:
    def __init__(self):
        self.states = []

    def decide(self, state, questions):
        self.states.append(state)
        return {k: {"type": "noul", "noul": 0.9 if i == 0 else 0.1} for i, k in enumerate(questions)}


def make_check(tmp_path, kanana):
    from test_tables import _hwpx_with_table
    store = NoticeStore(tmp_path / "data")
    files = tmp_path / "data" / "notices" / PID / "files"
    files.mkdir(parents=True)
    _hwpx_with_table(files / "공고문.hwpx", [(0, 0, "평가항목", 1), (0, 1, "배점", 1),
                                           (1, 0, "기술성", 1), (1, 1, "60", 1), (2, 0, "사업성", 1), (2, 1, "40", 1)])
    store.save_result(PID, {"파일들": [], "결과": [{"경고": [], "채점표": {
        "유형": "A", "총점": 100, "항목": [{"대항목": "기술성", "배점": 60}, {"대항목": "사업성", "배점": 40}],
        "출처": {"파일": "공고문.hwpx", "근거": "표 인식(규칙) · 표1"}}}]})
    app = create_app(client=FakeLLM(), tmp_root=tmp_path, bizinfo=FakeBizinfo(), store=store,
                     review_models=["m"], kanana_client=kanana)
    return TestClient(app)


def test_check_marks_suspicious_items_against_source_table(tmp_path):
    k = FakeKanana()
    c = make_check(tmp_path, k)
    r = c.post(f"/api/notices/{PID}/check", params={"index": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["판정"] == "의심" and [x["의심"] for x in body["항목"]] == [False, True]
    assert "기술성 | 60" in k.states[0] and isinstance(body["초"], float)


def test_check_unavailable_without_kanana(tmp_path):
    c = make_check(tmp_path, None)
    assert c.get("/api/check-enabled").json() == {"사용": False}
    assert c.post(f"/api/notices/{PID}/check", params={"index": 0}).status_code == 400


def test_check_bad_index_is_404(tmp_path):
    c = make_check(tmp_path, FakeKanana())
    assert c.get("/api/check-enabled").json() == {"사용": True}
    assert c.post(f"/api/notices/{PID}/check", params={"index": 3}).status_code == 404


# ---- LLM 분석 모델 선택 ----

class PickedLLM:
    def __init__(self):
        self.models = []

    def factory(self, model):
        self.models.append(model)
        return FakeLLM()


def test_llm_analyze_uses_picked_model(tmp_path):
    pk = PickedLLM()
    c, _, _ = make(tmp_path, review_client=pk.factory, review_models=["m-big", "m-small"])
    c.post(f"/api/notices/{PID}/fetch")
    r = c.post(f"/api/notices/{PID}/analyze", params={"mode": "llm", "model": "m-small"})
    assert r.status_code == 200 and pk.models == ["m-small"]


def test_llm_analyze_rejects_model_not_in_llm_list(tmp_path):
    c, _, _ = make(tmp_path, review_client=PickedLLM().factory, review_models=["m-big"])
    c.post(f"/api/notices/{PID}/fetch")
    # 결정모델(카나나)은 글을 만들지 못해 LLM 분석 모델이 될 수 없다
    assert c.post(f"/api/notices/{PID}/analyze", params={"mode": "llm", "model": "kanana"}).status_code == 400
