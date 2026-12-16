"""채점표에 다음 단계(목차·분량 배분)가 쓸 값을 붙인다: 표준분류, 분량비율.

PlanAuto 처럼 배점 비중이 분량을 정한다. 다음 단계가 다시 계산하지 않게 결과에 저장한다.
"""

from .rubric import Rubric
from .taxonomy import classify


def _ratio(part: float | None, whole: float | None) -> float | None:
    if part is None or not whole:
        return None
    return round(part / whole, 4)


def annotate(r: Rubric) -> Rubric:
    out = r.model_copy(deep=True)
    for it in out.항목:
        it.표준분류 = classify(it.대항목)
        it.분량비율 = _ratio(it.배점, out.총점)
        for d in it.세부:
            d.분량비율 = _ratio(d.배점, it.배점)
    return out
