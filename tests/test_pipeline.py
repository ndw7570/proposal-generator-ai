import json
import zipfile
from pathlib import Path

from notice_analyzer.pipeline import analyze_files

TABLE = "붙임 2 평가지표 평가항목 배점 구축 필요성 30 지원 적정성 70 총점 100"


def _hwpx(path: Path, text: str) -> Path:
    body = "".join(f"<hp:p><hp:t>{line}</hp:t></hp:p>" for line in text.splitlines())
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec>{body}</hs:sec>")
    return path


def _answer(kind: str, items=(("구축 필요성", 30), ("지원 적정성", 70))) -> str:
    return json.dumps({
        "유형": kind, "총점": 100,
        "항목": [{"대항목": n, "배점": p} for n, p in items] if kind in "AB" else [],
    }, ensure_ascii=False)


class ByFileClient:
    """프롬프트의 '파일: 이름' 을 보고 미리 정한 답을 준다."""

    def __init__(self, answers: dict[str, str], default: str = ""):
        self.answers, self.default, self.calls = answers, default, 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        first = user.splitlines()[0]
        for name, ans in self.answers.items():
            if name in first:
                return ans
        return self.default


def test_one_bad_file_does_not_stop_others(tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"not a pdf")
    good = _hwpx(tmp_path / "good.hwpx", TABLE)
    rep = analyze_files([bad, good], ByFileClient({}, _answer("A")), tmp_path / "w", mode="llm")
    status = {f.파일: f.상태 for f in rep.파일들}
    assert status["broken.pdf"].startswith("오류:")
    assert status["good.hwpx"] == "ok · 판정 A"
    assert len(rep.결과) == 1
    assert rep.결과[0].채점표.출처.파일 == "good.hwpx"
    assert rep.결과[0].경고 == []


def test_duplicate_table_hwp_and_pdf_merged(tmp_path):
    a = _hwpx(tmp_path / "공고.hwpx", TABLE)
    b = _hwpx(tmp_path / "공고_사본.hwpx", TABLE)
    rep = analyze_files([a, b], ByFileClient({}, _answer("A")), tmp_path / "w", mode="llm")
    assert len(rep.결과) == 1


def test_no_candidates_skips_llm(tmp_path):
    f = _hwpx(tmp_path / "plain.hwpx", "선착순 모집합니다\n문의는 전화로")
    client = ByFileClient({}, _answer("A"))
    rep = analyze_files([f], client, tmp_path / "w", mode="llm")
    assert client.calls == 0
    assert rep.파일들[0].상태 == "ok · 후보 없음"
    assert rep.파일들[0].후보수 == 0
    assert rep.결과 == []


def test_order_a_before_c(tmp_path):
    c = _hwpx(tmp_path / "loan.hwpx", TABLE)
    a = _hwpx(tmp_path / "plan.hwpx", TABLE)
    client = ByFileClient({"loan.hwpx": _answer("C"), "plan.hwpx": _answer("A")})
    rep = analyze_files([c, a], client, tmp_path / "w", mode="llm")
    assert [r.채점표.유형 for r in rep.결과] == ["A", "C"]


def test_e_and_failed_excluded_from_results(tmp_path):
    e = _hwpx(tmp_path / "e.hwpx", TABLE)
    x = _hwpx(tmp_path / "x.hwpx", TABLE)
    client = ByFileClient({"e.hwpx": _answer("E"), "x.hwpx": "모르겠어요"})
    rep = analyze_files([e, x], client, tmp_path / "w", mode="llm")
    assert rep.결과 == []
    status = {f.파일: f.상태 for f in rep.파일들}
    assert status == {"e.hwpx": "ok · 판정 E", "x.hwpx": "ok · 판정 판정실패"}


def test_zip_contents_analyzed(tmp_path):
    inner = _hwpx(tmp_path / "inner.hwpx", TABLE)
    z = tmp_path / "bundle.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(inner, "평가표.hwpx")
    rep = analyze_files([z], ByFileClient({}, _answer("B")), tmp_path / "w", mode="llm")
    assert [f.파일 for f in rep.파일들] == ["평가표.hwpx"]
    assert rep.결과[0].채점표.유형 == "B"


def test_warning_attached(tmp_path):
    f = _hwpx(tmp_path / "w.hwpx", TABLE)
    bad_sum = _answer("A", (("가", 30), ("나", 60)))
    rep = analyze_files([f], ByFileClient({}, bad_sum), tmp_path / "w", mode="llm")
    assert rep.결과[0].경고 == ["대항목 합 90 ≠ 총점 100"]


def test_broken_zip_entry_does_not_stop_others(tmp_path):
    z = tmp_path / "pw.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("secret.hwpx", b"x")
    _mark_first_entry_encrypted(z)
    good = _hwpx(tmp_path / "good.hwpx", TABLE)
    rep = analyze_files([z, good], ByFileClient({}, _answer("A")), tmp_path / "w", mode="llm")
    status = {f.파일: f.상태 for f in rep.파일들}
    assert status["secret.hwpx"].startswith("오류:")
    assert status["good.hwpx"] == "ok · 판정 A"
    assert len(rep.결과) == 1


def test_empty_item_results_from_different_files_kept(tmp_path):
    a = _hwpx(tmp_path / "a.hwpx", TABLE)
    b = _hwpx(tmp_path / "b.hwpx", TABLE)
    rep = analyze_files([a, b], ByFileClient({}, _answer("D")), tmp_path / "w", mode="llm")
    assert sorted(r.채점표.출처.파일 for r in rep.결과) == ["a.hwpx", "b.hwpx"]


def _mark_first_entry_encrypted(path):
    """zipfile 은 쓰기 때 암호 비트를 지우므로, 첫 항목의 지역·중앙 헤더 플래그를 직접 켠다."""
    data = bytearray(path.read_bytes())
    assert data[:4] == b"PK"
    data[6] |= 0x1
    c = data.find(b"PK")
    data[c + 8] |= 0x1
    path.write_bytes(bytes(data))


def _hwpx_table(path, rows):
    ns = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"'
    trs = ""
    for r, row in enumerate(rows):
        tcs = "".join(f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{t}</hp:t></hp:run></hp:p></hp:subList>'
                      f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/></hp:tc>' for c, t in enumerate(row))
        trs += f"<hp:tr>{tcs}</hp:tr>"
    xml = f'<hs:sec {ns}><hp:p><hp:run><hp:t>평가항목 배점</hp:t></hp:run></hp:p><hp:p><hp:run><hp:tbl>{trs}</hp:tbl></hp:run></hp:p></hs:sec>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Contents/section0.xml", xml)
    return path


RULE_ROWS = [["평가항목", "배점"], ["기술성", "60"], ["사업성", "40"], ["합계", "100"]]


def test_rule_table_skips_llm(tmp_path):
    f = _hwpx_table(tmp_path / "t.hwpx", RULE_ROWS)
    client = ByFileClient({}, _answer("A"))
    rep = analyze_files([f], client, tmp_path / "w")
    assert client.calls == 0
    assert rep.파일들[0].상태 == "ok · 표 인식 A"
    r = rep.결과[0].채점표
    assert [(i.대항목, i.배점) for i in r.항목] == [("기술성", 60), ("사업성", 40)]
    assert r.출처.근거.startswith("표 인식(규칙)")


def test_rule_mode_reports_files_without_table(tmp_path):
    t = _hwpx_table(tmp_path / "t.hwpx", RULE_ROWS)
    p = _hwpx(tmp_path / "p.hwpx", TABLE)  # 키워드는 있지만 표가 아님
    client = ByFileClient({}, _answer("D"))
    rep = analyze_files([t, p], client, tmp_path / "w")
    assert client.calls == 0
    status = {f.파일: f.상태 for f in rep.파일들}
    assert status["p.hwpx"] == "ok · 표 인식 없음"
    assert len(rep.결과) == 1

def _with_text(f, text):
    import zipfile as _z
    with _z.ZipFile(f, "a") as z:
        z.writestr("Contents/section1.xml", '<hs:sec xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="x"><hp:p><hp:run><hp:t>' + text + '</hp:t></hp:run></hp:p></hs:sec>')
    return f


def test_rule_table_in_loan_notice_is_type_c(tmp_path):
    # 실측: 쇄빙선 이차보전 공고는 융자 관련 단어가 30번 넘게 나온다.
    f = _with_text(_hwpx_table(tmp_path / "t.hwpx", RULE_ROWS), "융자 이차보전 신용평가 등급 " * 3)
    rep = analyze_files([f], ByFileClient({}, _answer("A")), tmp_path / "w")
    assert rep.결과[0].채점표.유형 == "C"


def test_loan_word_in_file_name_is_type_c(tmp_path):
    # 실측: 청주 "경영안정자금 이자보전 지원(융자추천) 심사기준표.hwp" - 본문엔 융자 단어가 적을 수 있다.
    f = _hwpx_table(tmp_path / "이자보전 지원(융자추천) 심사기준표.hwpx", RULE_ROWS)
    rep = analyze_files([f], ByFileClient({}, _answer("A")), tmp_path / "w")
    assert rep.결과[0].채점표.유형 == "C"


def test_incidental_loan_mention_stays_a(tmp_path):
    # 실측: 청년어촌정착 평가방법 "사업자금 융자, 자체조달 등 자금마련계획" - 한두 번 언급은 융자 공고가 아니다.
    f = _with_text(_hwpx_table(tmp_path / "t.hwpx", RULE_ROWS), "사업자금 융자, 자체조달 등 자금마련계획")
    rep = analyze_files([f], ByFileClient({}, _answer("A")), tmp_path / "w")
    assert rep.결과[0].채점표.유형 == "A"


def test_budget_table_loan_column_stays_a(tmp_path):
    # 실측: 청년어촌정착 신청서·지침의 사업비 표 "국고 지방비 융자 자부담" 이 여러 번 반복된다.
    f = _with_text(_hwpx_table(tmp_path / "t.hwpx", RULE_ROWS), "계 국고 지방비 융자 자부담 " * 7)
    rep = analyze_files([f], ByFileClient({}, _answer("A")), tmp_path / "w")
    assert rep.결과[0].채점표.유형 == "A"


def test_results_carry_category_and_ratio(tmp_path):
    a = _hwpx_table(tmp_path / "a.hwpx", RULE_ROWS)
    b = _hwpx_table(tmp_path / "b.hwpx", RULE_ROWS)  # 같은 표가 두 번 와도 하나로
    rep = analyze_files([a, b], ByFileClient({}, _answer("A")), tmp_path / "w")
    assert len(rep.결과) == 1
    items = rep.결과[0].채점표.항목
    assert all(it.표준분류 for it in items)
    assert abs(sum(it.분량비율 for it in items) - 1.0) < 1e-6


# ---- 버튼 분리: [채점표 분석하기]=규칙만, [LLM 분석]=LLM만 ----

def test_rule_mode_never_calls_llm(tmp_path):
    p = _hwpx(tmp_path / "p.hwpx", TABLE)  # 표 인식은 실패, 키워드 후보는 있음
    client = ByFileClient({}, _answer("A"))
    rep = analyze_files([p], client, tmp_path / "w", mode="rule")
    assert client.calls == 0 and rep.결과 == []
    assert rep.파일들[0].상태 == "ok · 표 인식 없음"


def test_llm_mode_skips_rules(tmp_path):
    t = _hwpx_table(tmp_path / "t.hwpx", RULE_ROWS)  # 규칙으로 읽히는 표라도
    client = ByFileClient({}, _answer("B"))
    rep = analyze_files([t], client, tmp_path / "w", mode="llm")
    assert client.calls >= 1
    assert all("규칙" not in r.채점표.출처.근거 for r in rep.결과)
