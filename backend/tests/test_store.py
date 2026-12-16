import json

import httpx
import pytest

from notice_analyzer.bizinfo import Notice, RemoteFile
from notice_analyzer.store import NoticeStore, valid_id


def notice(files, pid="PBLN_000000000128191"):
    return Notice(공고ID=pid, 공고명="AX 기술개발", 대분류="기술",
                  파일=[RemoteFile(이름=n, 주소=u, 구분=k) for n, u, k in files])


def store(tmp_path, routes: dict, **kw):
    def handler(request: httpx.Request):
        body = routes.get(str(request.url))
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, content=body)

    return NoticeStore(tmp_path / "data", http=httpx.Client(transport=httpx.MockTransport(handler)), **kw)


def test_save_writes_files_and_meta(tmp_path):
    s = store(tmp_path, {"https://f/p": b"%PDF-1", "https://f/a": b"HWP"})
    n = notice([("공고문.pdf", "https://f/p", "공고문"), ("평가표.hwp", "https://f/a", "첨부")])
    res = s.save(n)
    assert res.저장 == ["공고문.pdf", "평가표.hwp"] and res.실패 == []
    assert sorted(p.name for p in s.files(n.공고ID)) == ["공고문.pdf", "평가표.hwp"]
    assert s.meta(n.공고ID)["공고명"] == "AX 기술개발"
    assert n.공고ID in s.saved_ids()


def test_same_and_empty_names_kept(tmp_path):
    s = store(tmp_path, {"https://f/1": b"a", "https://f/2": b"b", "https://f/3": b"c"})
    n = notice([("서식.hwp", "https://f/1", "첨부"), ("서식.hwp", "https://f/2", "첨부"), ("", "https://f/3", "첨부")])
    res = s.save(n)
    assert res.저장 == ["서식.hwp", "2_서식.hwp", "파일3"]
    assert sorted(p.read_bytes() for p in s.files(n.공고ID)) == [b"a", b"b", b"c"]


def test_one_failed_download_others_saved(tmp_path):
    s = store(tmp_path, {"https://f/ok": b"ok"})
    n = notice([("ok.pdf", "https://f/ok", "공고문"), ("gone.hwp", "https://f/gone", "첨부")])
    res = s.save(n)
    assert res.저장 == ["ok.pdf"]
    assert res.실패 == [("gone.hwp", "HTTP 404")]


def test_file_size_cap(tmp_path):
    s = store(tmp_path, {"https://f/big": b"0" * 5000, "https://f/s": b"s"}, max_file_bytes=1000)
    n = notice([("big.pdf", "https://f/big", "공고문"), ("s.pdf", "https://f/s", "첨부")])
    res = s.save(n)
    assert res.저장 == ["s.pdf"]
    assert res.실패 == [("big.pdf", "크기 한도 초과")]
    assert [p.name for p in s.files(n.공고ID)] == ["s.pdf"]


def test_resave_replaces_previous_files(tmp_path):
    s = store(tmp_path, {"https://f/p": b"new"})
    n = notice([("공고문.pdf", "https://f/p", "공고문")])
    s.save(n)
    s.save(n)
    assert [p.name for p in s.files(n.공고ID)] == ["공고문.pdf"]


def test_bad_id_rejected(tmp_path):
    s = store(tmp_path, {})
    assert not valid_id("../etc") and not valid_id("PBLN_12/../x") and valid_id("PBLN_000000000128191")
    with pytest.raises(ValueError):
        s.files("../etc")
    with pytest.raises(ValueError):
        s.save(notice([], pid="../x"))


def test_result_roundtrip(tmp_path):
    s = store(tmp_path, {"https://f/p": b"x"})
    n = notice([("a.pdf", "https://f/p", "공고문")])
    s.save(n)
    assert s.load_result(n.공고ID) is None
    s.save_result(n.공고ID, {"결과": [{"유형": "A"}]})
    assert s.load_result(n.공고ID) == {"결과": [{"유형": "A"}]}
    assert json.loads((tmp_path / "data" / "notices" / n.공고ID / "result.json").read_text(encoding="utf-8"))


def test_unsaved_notice_has_no_files(tmp_path):
    s = store(tmp_path, {})
    assert s.files("PBLN_1") == [] and s.meta("PBLN_1") is None


def test_case_only_names_both_kept(tmp_path):
    s = store(tmp_path, {"https://f/1": b"upper", "https://f/2": b"lower"})
    n = notice([("A.pdf", "https://f/1", "첨부"), ("a.pdf", "https://f/2", "첨부")])
    res = s.save(n)
    assert res.저장 == ["A.pdf", "2_a.pdf"]
    assert sorted(p.read_bytes() for p in s.files(n.공고ID)) == [b"lower", b"upper"]


def test_unexpected_url_error_does_not_abort(tmp_path):
    s = store(tmp_path, {"https://f/ok": b"ok"})
    n = notice([("bad.pdf", "", "공고문"), ("ok.pdf", "https://f/ok", "첨부")])
    res = s.save(n)
    assert res.저장 == ["ok.pdf"]
    assert res.실패[0][0] == "bad.pdf"


def test_resave_clears_old_result(tmp_path):
    s = store(tmp_path, {"https://f/p": b"x"})
    n = notice([("a.pdf", "https://f/p", "공고문")])
    s.save(n)
    s.save_result(n.공고ID, {"결과": []})
    s.save(n)
    assert s.load_result(n.공고ID) is None


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="열린 파일 잠금은 Windows 동작")
def test_resave_with_open_file_is_busy_and_keeps_old(tmp_path):
    from notice_analyzer.store import StoreBusy
    s = store(tmp_path, {"https://f/p": b"old"})
    n = notice([("a.pdf", "https://f/p", "공고문")])
    s.save(n)
    f = s.files(n.공고ID)[0]
    with f.open("rb"):
        with pytest.raises(StoreBusy):
            s.save(n)
    assert [p.read_bytes() for p in s.files(n.공고ID)] == [b"old"]


def test_lock_rejects_second_holder(tmp_path):
    from notice_analyzer.store import StoreBusy
    s = store(tmp_path, {})
    with s.lock("PBLN_1"):
        with pytest.raises(StoreBusy):
            with s.lock("PBLN_1"):
                pass
    with s.lock("PBLN_1"):  # 풀린 뒤에는 다시 잡힌다
        pass
