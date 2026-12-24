from notice_analyzer.criteria.model import Criteria, Gate, Item, Limit, Limits, Requirement
from notice_analyzer.evidence.model import CaseCard, ProductCard
from notice_analyzer.writing.draft import card_sources, write_section
from notice_analyzer.writing.model import LedgerRow, Section


class FakeModel:
    def __init__(self, classification, body):
        self.classification = classification
        self.body = body
        self.prompts = []

    def ask_json(self, system, user):
        self.prompts.append(user)
        return self.classification

    def ask(self, system, user):
        self.prompts.append(user)
        return self.body


def criteria() -> Criteria:
    limits = Limits(**{n: Limit(값=None, 단위="", 공고에없음=True) for n in ("분량한도", "지원한도", "부담비율", "사업기간")})
    return Criteria(공고ID="P", 범위="테마", 관문=[Gate(코드="G1", 문장="g", 출처="s")],
                    항목=[Item(코드="S1", 배점=50, 층1="고객 숫자"), Item(코드="S2", 배점=50, 층1="범위와 제외")],
                    요구=[Requirement(번호="R01", 문장="수집 체계 구축", 출처="s", 담당="S2"),
                          Requirement(번호="R02", 문장="MES 연동", 출처="s", 담당="S2")],
                    한도=limits)


LEDGER = [
    LedgerRow(id="B-01", 종류="현황", 구분="값", 이름="충진 불량률", 값="3.2", 단위="%", 출처="고객.pdf", 상태="확인됨"),
    LedgerRow(id="C-01", 종류="계획", 구분="실행", 이름="수집 서버 구축", 수행기관="가나테크", 연차="1년차", 출처="구상", 상태="확인됨"),
    LedgerRow(id="C-02", 종류="계획", 구분="실행", 이름="충돌 줄", 출처="구상", 상태="충돌"),
]
S2 = Section(번호="2", 제목="해결 · 실행", 주S="S2", 요구=["R01", "R02"], 필수요소=["구축 범위와 제외 범위"])


def test_s2_section_starts_with_scope_and_marks_unsupported_numbers():
    model = FakeModel({"R01": {"ids": ["C-01"], "reason": ""}, "R02": {"ids": [], "reason": "MES 연동 구상이 없다"}},
                      "◦ 데이터 수집\n- 불량률 5% 를 낮춘다 [근거 B-01]\n- 수집 서버 구축 (가나테크) [근거 C-01]")
    draft = write_section(model, S2, criteria(), LEDGER, {}, "2026-12-24T10:00")
    assert draft.본문.startswith("◦ 구축 범위")
    assert draft.제외 == {"R02": "MES 연동 구상이 없다"}
    assert "불량률 5% 를 낮춘다 [근거 B-01] NEEDS DATA(근거에 없음: 5)" in draft.본문
    assert "충돌 줄" not in model.prompts[-1]
    assert draft.생성시각 == "2026-12-24T10:00" and not draft.잠금


def test_no_plan_rows_excludes_without_model_call():
    model = FakeModel(None, "◦ 현황\n- 충진 불량률 3.2% [근거 B-01]")
    draft = write_section(model, S2, criteria(), LEDGER[:1], {}, "t")
    assert set(draft.제외) == {"R01", "R02"}
    assert len(model.prompts) == 1


def test_cards_are_masked_before_prompt():
    case = CaseCard(id="AA-01", 종류="사례", 주장="가나공업㈜ 라인 불량 감소", 출처="L1", 고객="가나공업", 산업="사출",
                    효과수치="3% → 1%")
    product = ProductCard(id="P-01", 대표이름="Alpha.AI", 한줄설명="조건 추천", 출처="L2")
    cards = card_sources([case], [product])
    assert "가나공업" not in cards["AA-01"] and "사출 A사" in cards["AA-01"]
    assert "Alpha.AI" in cards["P-01"]
    model = FakeModel({"R01": {"ids": ["C-01"]}, "R02": {"ids": ["C-01"]}}, "본문")
    write_section(model, S2, criteria(), LEDGER, cards, "t")
    assert "가나공업" not in model.prompts[-1] and "AA-01" in model.prompts[-1]
