from notice_analyzer.rubric import Detail, Item, Rubric, Source
from notice_analyzer.structure import annotate


def _r(items, total=100):
    return Rubric(유형="A", 총점=total, 항목=items, 출처=Source(파일="a.pdf"))


def test_ratios_and_category():
    r = annotate(_r([Item(대항목="지원 필요성", 배점=40, 세부=[Detail(내용="a", 배점=30), Detail(내용="b", 배점=10)]),
                     Item(대항목="기대효과", 배점=60)]))
    assert [(i.표준분류, i.분량비율) for i in r.항목] == [("필요성", 0.4), ("성과·파급효과", 0.6)]
    assert [d.분량비율 for d in r.항목[0].세부] == [0.75, 0.25]


def test_missing_points_give_none():
    r = annotate(_r([Item(대항목="기술성", 배점=None, 세부=[Detail(내용="a", 배점=5)])], total=None))
    assert r.항목[0].분량비율 is None and r.항목[0].세부[0].분량비율 is None
    assert annotate(_r([], total=0)).항목 == []


def test_partial_detail_points():
    r = annotate(_r([Item(대항목="계획", 배점=30, 세부=[Detail(내용="a", 배점=20), Detail(내용="b")])]))
    assert [d.분량비율 for d in r.항목[0].세부] == [0.6667, None]


def test_annotate_keeps_names_and_order():
    src = _r([Item(대항목="B 항목", 배점=50), Item(대항목="A 항목", 배점=50)])
    assert [i.대항목 for i in annotate(src).항목] == ["B 항목", "A 항목"]
    assert src.항목[0].표준분류 == ""  # 입력은 그대로
