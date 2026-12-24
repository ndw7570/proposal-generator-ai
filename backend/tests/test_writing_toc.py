from notice_analyzer.criteria.model import Criteria, Gate, Item, Limit, Limits, Requirement
from notice_analyzer.writing.toc import build_toc, toc_exit_failures, unassigned


def criteria(pages: float | None = 10) -> Criteria:
    limits = {n: Limit(값=None, 단위="", 공고에없음=True) for n in ("지원한도", "부담비율", "사업기간")}
    limits["분량한도"] = Limit(값=pages, 단위="쪽", 출처="공고") if pages else Limit(값=None, 단위="", 공고에없음=True)
    return Criteria(
        공고ID="PBLN_1", 범위="테마", 유형="고객향", 판=2,
        관문=[Gate(코드="G1", 문장="g", 출처="공고")],
        항목=[Item(코드="S1", 배점=30, 층1="고객 숫자 3종"), Item(코드="S2", 배점=40), Item(코드="S3", 배점=30),
              Item(코드="S5", 배점=0)],
        요구=[Requirement(번호="R01", 문장="구축", 출처="공고", 담당="S2"),
              Requirement(번호="R02", 문장="역량", 출처="공고", 담당="S5"),
              Requirement(번호="R03", 문장="지움", 출처="공고", 담당="S1", 삭제=True)],
        한도=Limits(**limits),
    )


def test_build_toc_sections_pages_and_assignment():
    toc = build_toc(criteria())
    assert [s.주S for s in toc.섹션] == ["S1", "S2", "S3"]
    assert [s.쪽수 for s in toc.섹션] == [3.0, 4.0, 3.0]
    assert toc.섹션[1].요구 == ["R01"]
    assert toc.섹션[0].요구 == []
    assert "①층: 고객 숫자 3종" in toc.섹션[0].필수요소
    assert "R01 답 자리" in toc.섹션[1].필수요소
    assert toc.기준표판 == 2 and toc.상태 == "초안"
    assert unassigned(toc, criteria()) == ["R02"]


def test_no_page_limit_leaves_pages_empty():
    toc = build_toc(criteria(pages=None))
    assert all(s.쪽수 is None for s in toc.섹션)


def test_exit_failures():
    c = criteria()
    toc = build_toc(c)
    failures = toc_exit_failures(toc, c)
    assert "자리 없는 요구를 아직 보지 않았다: R02" in failures
    assert "목차를 확정하지 않았다" in failures
    toc.섹션[0].필수요소 = []
    toc.섹션[1].쪽수 = 9.0
    failures = toc_exit_failures(toc, c)
    assert any(f.startswith("필수 요소가 없는 섹션") for f in failures)
    assert any(f.startswith("목표 분량 합계가 한도를 넘는다") for f in failures)
    toc.섹션 = toc.섹션[:2]
    assert any(f.startswith("연결 S 배점 합계가 100이 아니다") for f in toc_exit_failures(toc, c))


def test_exit_passes_when_seen_and_confirmed():
    c = criteria()
    toc = build_toc(c).model_copy(update={"자리없는요구봤음": True, "상태": "확정", "확정자": "담당", "확정일": "2026-12-24"})
    assert toc_exit_failures(toc, c) == []
