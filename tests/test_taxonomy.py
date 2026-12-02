from notice_analyzer.taxonomy import CATEGORIES, classify, norm_name


def test_categories_fixed():
    assert CATEGORIES == ["필요성", "성과·파급효과", "사업목적 부합", "기술성", "사업성",
                          "계획 충실성", "수행역량", "기타(사업 고유)"]


def test_norm_name_strips_bullets_numbers_and_scale():
    assert norm_name("◦ 사업 추진일정의 적정성 (매우우수10, 우수8, 보통6)") == "사업 추진일정의 적정성"
    assert norm_name("1. 수산업 경영에 대한 자세") == "수산업 경영에 대한 자세"
    assert norm_name("② 직무의 구체성") == "직무의 구체성"


def test_classify_priority_order():
    assert classify("스마트공장 구축 필요성") == "필요성"
    assert classify("사업성과 및 발전성") == "성과·파급효과"   # 사업성보다 성과가 먼저
    assert classify("기술 우수성 실현 가능성") == "기술성"     # 계획보다 기술성이 먼저
    assert classify("수산업 경영계획 구체성") == "계획 충실성"  # 수행역량보다 계획이 먼저
    assert classify("재무안정성") == "수행역량"
    assert classify("수익성") == "수행역량" and classify("안정성") == "수행역량"
    assert classify("선박 내빙등급") == "기타(사업 고유)"
    assert classify("1. 사업 적합성") == "사업목적 부합"       # 번호는 떼고 분류
