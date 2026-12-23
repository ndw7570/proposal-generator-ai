from notice_analyzer.evidence.markdown import load_case_cards, load_product_cards

CASES_MD = """# 합성 근거 카드

## 문서 A

| id | 종류 | 주장 | 효과 수치 | 규모 | 출처 | 날짜·상태 | 고객 | 산업 / 공정 / 유형 | 주체 | 메모 |
|---|---|---|---|---|---|---|---|---|---|---|
| AA-01 | 사례 | 사출 불량을 줄였다 | 불량률 3% → 1% | - | L10 | 2024, 완료 | 가나공업㈜ | 사출 / 생산조건·품질 예측 / 제어·최적화 | 인터엑스 | 묶음 AA-07·08 |
| AA-02 | 실적 | 검사 AI 를 납품했다 | 없음 | 1억 | L20 | 2024.06-2026.12, 진행 중 | 행에 없음 (다라전자로 보임) | - / 현미경 검사 / 인식·기타 | 인터엑스 | |
| AA-03 | 실적 | 회사 실적 | - | - | L30 | 없음 | - | 없음 | 인터엑스 | 회사 실적 |

## 뺀 것

| id | 이유 |
|---|---|
| AA-99 | 목표 |
"""

PRODUCTS_MD = """# 합성 제품 카드

## 1. 판매 중

| id | 대표 이름 | 다른 이름 | 한 줄 설명 | 문제 유형 | 주요 기능 | 핵심 기술 | 인증·특허·TRL | 출시 | 연결 사례 | 출처 |
|---|---|---|---|---|---|---|---|---|---|---|
| P-01 | Alpha.AI | 알파 AI, Alpha AI | 조건을 추천 | 제어·최적화, 예측 | 추천 | 클러스터링 | 특허 1건 | 2021.06 | AA-01, AA-02 (둘 다 추정) | A L1 |
| P-02 | Beta.AI | 없음 | 검사 | 인식(비전) | 검사 | 비전 | - | 2022 | AA-02 (추정), BB-12 | A L2 |
| P-03 | Gamma | - | 묶음 | 데이터 연동 | - | - | - | 원문에 없음 | 없음 | A L3 |

## 2. 개발 중

| id | 대표 이름 | 한 줄 설명 | 상태 | 출처 |
|---|---|---|---|---|
| P-04 | Delta.Kit | 하드웨어 | TRL5 | A L4 |

## 3. 과제 산출물

| id | 이름 | 한 줄 설명 | 과제 | 목표 수치 (실측 아님) | 출처 |
|---|---|---|---|---|---|
| X-01 | 운영 Agent | 운영 결정 | A 2년차 | 정확도 95% | A L5 |

## 4. 참여기관 제품

| id | 이름 | 한 줄 설명 | 제공 | 출처 |
|---|---|---|---|---|
| Q-01 | 공정 자동화 | 운전 자동 실행 | 마바기술 | A L6 |
"""


def test_case_cards_parse_columns():
    cards = {c.id: c for c in load_case_cards(CASES_MD)}
    assert sorted(cards) == ["AA-01", "AA-02", "AA-03"]
    a = cards["AA-01"]
    assert (a.종류, a.효과수치, a.연도, a.상태, a.고객) == ("사례", "불량률 3% → 1%", 2024, "완료", "가나공업㈜")
    assert (a.산업, a.공정, a.문제유형) == ("사출", ["생산조건·품질 예측"], ["제어·최적화"])
    assert a.묶음 == ["AA-07", "AA-08"]
    assert a.확인상태 == "확인 필요" and a.실명허락 == "모름"
    b = cards["AA-02"]
    assert (b.연도, b.상태, b.고객, b.산업) == (2026, "진행 중", "", "")
    assert "다라전자로 보임" in b.메모
    assert b.문제유형 == ["인식", "기타"]
    assert b.효과수치 == ""
    c = cards["AA-03"]
    assert (c.연도, c.상태, c.공정, c.문제유형) == (None, "모름", [], [])


def test_product_cards_parse_each_table_shape():
    cards = {p.id: p for p in load_product_cards(PRODUCTS_MD)}
    assert sorted(cards) == ["P-01", "P-02", "P-03", "P-04", "Q-01", "X-01"]
    p1 = cards["P-01"]
    assert p1.다른이름 == ["알파 AI", "Alpha AI"] and p1.문제유형 == ["제어·최적화", "예측"]
    assert [(l.id, l.추정) for l in p1.연결사례] == [("AA-01", True), ("AA-02", True)]
    assert [(l.id, l.추정) for l in cards["P-02"].연결사례] == [("AA-02", True), ("BB-12", False)]
    assert cards["P-02"].다른이름 == [] and cards["P-02"].문제유형 == ["인식"]
    assert cards["P-03"].연결사례 == [] and cards["P-03"].출시 == ""
    assert cards["P-04"].출시 == "TRL5"
    assert cards["X-01"].대표이름 == "운영 Agent" and cards["X-01"].제품수치 == "목표: 정확도 95%"
    assert "마바기술" in cards["Q-01"].메모


PLACES_MD = """| id | 대표 이름 | 한 줄 설명 | 상태 | 적용 산업·공정 | 출처 |
|---|---|---|---|---|---|
| P-01 | A | a | 판매 | 사출 성형 / 조건 최적화; 발효 / 충진탑 제어, 분리탑 (과제 적용) (AA L1, L2) | AA L1 |
| P-02 | B | b | 판매 | 원문에 없음 (용도: 관제) (AA L3) | AA L3 |
| P-03 | C | c | 판매 | 제조 현장 / 레시피 최적화 (구체 산업 원문에 없음) (AA L4) | AA L4 |
"""


def test_product_places_split_real_and_project_applied():
    cards = {p.id: p for p in load_product_cards(PLACES_MD)}
    p1 = cards["P-01"]
    assert (p1.산업, p1.공정) == (["사출 성형"], ["조건 최적화"])
    assert p1.과제적용 == ["발효 / 충진탑 제어, 분리탑"]
    assert (cards["P-02"].산업, cards["P-02"].공정, cards["P-02"].과제적용) == ([], [], [])
    assert (cards["P-03"].산업, cards["P-03"].공정) == (["제조 현장"], ["레시피 최적화"])
