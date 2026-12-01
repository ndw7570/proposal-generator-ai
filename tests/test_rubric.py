from notice_analyzer.rubric import Detail, Item, Rubric, Source, validate_rubric

SPEC_EXAMPLE = {
    "유형": "A", "평가단계": "서면", "총점": 100,
    "항목": [{"대항목": "스마트공장 구축 필요성", "배점": 30, "방식": "정성",
              "세부": [{"내용": "제조공정 보유 또는 운영 계획", "배점": 15}]}],
    "척도": "매우우수10/우수8/보통6/미흡4/매우미흡2",
    "정량기준": [], "가점": [], "감점": [],
    "출처": {"파일": "a.hwp", "근거": "원문 일부"},
}


def _item(name, pts, details=()):
    return Item(대항목=name, 배점=pts, 세부=[Detail(내용=f"{name}-{i}", 배점=d) for i, d in enumerate(details)])


def _rubric(items, total=100, kind="A"):
    return Rubric(유형=kind, 총점=total, 항목=items, 출처=Source(파일="a.hwp"))


def test_valid_smartfactory_no_warning():
    r = _rubric([_item("필요성", 30, [15, 15]), _item("적정성", 35, [15, 10, 10]),
                 _item("공급기업", 15, [15]), _item("도입기업", 20, [5, 5, 5, 5])])
    assert validate_rubric(r) == []


def test_detail_sum_mismatch():
    r = _rubric([_item("필요성", 30, [15, 10]), _item("나머지", 70)])
    assert validate_rubric(r) == ["'필요성' 세부 합 25 ≠ 배점 30"]


def test_item_sum_mismatch_default_100():
    r = _rubric([_item("가", 50), _item("나", 40)], total=None)
    assert validate_rubric(r) == ["대항목 합 90 ≠ 총점 100"]


def test_type_d_e_not_validated():
    assert validate_rubric(_rubric([], kind="E")) == []
    assert validate_rubric(_rubric([_item("가", 10)], kind="D")) == []


def test_missing_points_warned_not_crashed():
    r = _rubric([_item("가", None), _item("나", 100)])
    assert validate_rubric(r) == ["'가' 배점 없음"]


def test_korean_keys_roundtrip():
    dumped = Rubric.model_validate(SPEC_EXAMPLE).model_dump()
    assert set(SPEC_EXAMPLE) <= set(dumped)
    assert dumped["항목"][0]["세부"][0]["배점"] == 15


def test_nulls_from_llm_accepted():
    # 실측: 로컬 LLM 은 빈 칸을 null 로 준다("척도": null). 통째로 판정실패가 되면 안 된다.
    data = dict(SPEC_EXAMPLE, 척도=None, 평가단계=None, 정량기준=None, 가점=None, 감점=None)
    data["항목"] = [{"대항목": "가", "배점": 100, "방식": None, "세부": None}]
    r = Rubric.model_validate(data)
    assert r.척도 == "" and r.평가단계 == "" and r.가점 == []
    assert r.항목[0].방식 == "" and r.항목[0].세부 == []


def test_object_items_in_lists_flattened():
    # 실측: 정량기준·가점을 {"항목":…, "기준":…} 객체로 준다. 정보를 버리지 않고 한 줄 글로 편다.
    data = dict(SPEC_EXAMPLE,
                정량기준=[{"항목": "매출액 증가율", "기준": "5점: 12%이상"}],
                가점=[{"항목": "스마트공장 확인", "배점": 2}, "청년 고용 1점"])
    r = Rubric.model_validate(data)
    assert r.정량기준 == ["항목: 매출액 증가율 / 기준: 5점: 12%이상"]
    assert r.가점 == ["항목: 스마트공장 확인 / 배점: 2", "청년 고용 1점"]
