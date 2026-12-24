from notice_analyzer.criteria.model import Criteria, Gate, Item, Limit, Limits, Requirement
from notice_analyzer.writing.model import LedgerRow
from notice_analyzer.writing.preview import CardPick, preview_section
from notice_analyzer.writing.toc import build_toc


class FakeModel:
    def __init__(self, body):
        self.body = body

    def ask_json(self, system, user):
        return {"R01": {"ids": ["C-01"]}}

    def ask(self, system, user):
        return self.body


def criteria(state="초안") -> Criteria:
    limits = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True) for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(공고ID="P", 범위="테마", 상태=state, 관문=[Gate(코드="G1", 문장="g", 출처="s")],
                    항목=[Item(코드="S1", 배점=40), Item(코드="S2", 배점=60)],
                    요구=[Requirement(번호="R01", 문장="수집", 출처="s", 담당="S2")], 한도=limits)


def test_no_plan_rows_gives_needs_data_and_counts():
    c = criteria()
    section = build_toc(c).섹션[1]
    result = preview_section(FakeModel("- 실행 항목 NEEDS DATA"), section, c, [], CardPick({}, 0), toc_saved=False)
    assert "NEEDS DATA" in result.본문
    assert result.NEEDS_DATA >= 2
    assert result.AI기본값 == 2
    assert result.미확인값 == 0


def test_counts_unconfirmed_ledger_rows_and_recommended_cards():
    c = criteria(state="확정")
    section = build_toc(c).섹션[1]
    ledger = [LedgerRow(id="C-01", 종류="계획", 구분="실행", 이름="수집 서버 구축", 수행기관="가나", 출처="f"),
              LedgerRow(id="B-01", 종류="현황", 구분="값", 이름="불량률", 값="3", 출처="f", 상태="확인됨")]
    body = "- 수집 서버 구축 (가나) [근거 C-01]\n- 불량률 3 [근거 B-01]"
    result = preview_section(FakeModel(body), section, c, ledger, CardPick({"P-01": "Alpha"}, 1), toc_saved=True)
    assert result.미확인값 == 1
    assert result.AI기본값 == 1
    assert (result.섹션, result.제목) == ("2", "해결 · 실행")
