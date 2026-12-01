import httpx
import pytest

from notice_analyzer.bizinfo import BizinfoClient, BizinfoError, filter_notices

KEY = "SECRET-KEY-123"


def item(pid, title, lcls="기술", created="2026-11-30 10:00:00", **kw):
    base = {
        "pblancId": pid, "pblancNm": title, "pldirSportRealmLclasCodeNm": lcls,
        "pldirSportRealmMlsfcCodeNm": "사업화지원", "trgetNm": "중소기업",
        "jrsdInsttNm": "중소벤처기업부", "excInsttNm": "창업진흥원",
        "reqstBeginEndDe": "2026-12-01 ~ 2026-12-20", "creatPnttm": created,
        "pblancUrl": f"https://www.bizinfo.go.kr/x?pblancId={pid}",
        "bsnsSumryCn": "<p>사업 &amp; 개요</p>",
        "printFileNm": "공고문.hwp", "printFlpthNm": "https://f/print",
        "fileNm": "", "flpthNm": "",
    }
    base.update(kw)
    return base


def client_returning(payload=None, status=200):
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        return httpx.Response(status, json=payload if payload is not None else {})

    return BizinfoClient(KEY, transport=httpx.MockTransport(handler)), seen


def test_fields_mapped():
    c, seen = client_returning({"jsonArray": [item("PBLN_1", "AX 기술개발 공고")]})
    n = c.fetch_all()[0]
    assert (n.공고ID, n.공고명, n.대분류, n.중분류, n.대상) == ("PBLN_1", "AX 기술개발 공고", "기술", "사업화지원", "중소기업")
    assert (n.소관기관, n.수행기관, n.신청기간, n.등록일) == ("중소벤처기업부", "창업진흥원", "2026-12-01 ~ 2026-12-20", "2026-11-30")
    assert n.요약 == "사업 & 개요"
    assert "crtfcKey=SECRET-KEY-123" in seen["url"] and "searchCnt=0" in seen["url"]


def test_files_split_and_print_first():
    it = item("PBLN_2", "t", fileNm="신청서.hwp@평가표.pdf@남는이름", flpthNm="https://f/a@https://f/b")
    c, _ = client_returning({"jsonArray": [it]})
    files = c.fetch_all()[0].파일
    assert [(f.이름, f.주소, f.구분) for f in files] == [
        ("공고문.hwp", "https://f/print", "공고문"),
        ("신청서.hwp", "https://f/a", "첨부"),
        ("평가표.pdf", "https://f/b", "첨부"),
    ]


def test_missing_print_file_skipped():
    c, _ = client_returning({"jsonArray": [item("PBLN_3", "t", printFileNm="", printFlpthNm="")]})
    assert c.fetch_all()[0].파일 == []


def test_reqerr_raises():
    c, _ = client_returning({"reqErr": "존재하지 않는 인증키 입니다."})
    with pytest.raises(BizinfoError, match="API 거부: 존재하지 않는 인증키"):
        c.fetch_all()


def test_http_error_message_hides_key():
    c, _ = client_returning({}, status=500)
    with pytest.raises(BizinfoError) as e:
        c.fetch_all()
    assert KEY not in str(e.value)
    assert "500" in str(e.value)


def test_sorted_newest_first():
    c, _ = client_returning({"jsonArray": [item("PBLN_1", "old", created="2026-10-01 00:00:00"),
                                           item("PBLN_2", "new", created="2026-11-30 00:00:00")]})
    assert [n.공고ID for n in c.fetch_all()] == ["PBLN_2", "PBLN_1"]


def test_filter():
    c, _ = client_returning({"jsonArray": [
        item("PBLN_1", "스마트공장 구축", lcls="기술"),
        item("PBLN_2", "정책자금 융자", lcls="금융"),
        item("PBLN_3", "수출 바우처", lcls="수출", excInsttNm="KOTRA"),
    ]})
    items = c.fetch_all()
    assert [n.공고ID for n in filter_notices(items)] == ["PBLN_1", "PBLN_3"]
    assert [n.공고ID for n in filter_notices(items, exclude_finance=False)] == ["PBLN_1", "PBLN_2", "PBLN_3"]
    assert [n.공고ID for n in filter_notices(items, q="kotra")] == ["PBLN_3"]
    assert [n.공고ID for n in filter_notices(items, field="기술")] == ["PBLN_1"]


def test_settings_bizinfo_and_data_dir(tmp_path, monkeypatch):
    from notice_analyzer.config import Settings
    for k in ("BIZINFO_API_KEY", "DATA_DIR"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text(f"BIZINFO_API_KEY=k1\nDATA_DIR={tmp_path / 'd'}\n", encoding="utf-8")
    s = Settings.load(env)
    assert s.bizinfo_api_key == "k1"
    assert s.data_dir == tmp_path / "d"
    assert Settings.load(tmp_path / "none.env").data_dir.name == "data"


def test_empty_names_with_url_kept():
    it = item("PBLN_4", "t", printFileNm="", printFlpthNm="https://f/print",
              fileNm="a.hwp@@c.pdf", flpthNm="https://f/a@https://f/b@https://f/c")
    c, _ = client_returning({"jsonArray": [it]})
    files = c.fetch_all()[0].파일
    assert [(f.이름, f.주소) for f in files] == [
        ("", "https://f/print"), ("a.hwp", "https://f/a"), ("", "https://f/b"), ("c.pdf", "https://f/c")]
