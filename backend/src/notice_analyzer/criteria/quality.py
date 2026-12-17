from difflib import SequenceMatcher

from pydantic import BaseModel

from .model import Criteria

PASS_RECALL = 0.8
PASS_OWNER = 0.7
MATCH_RATIO = 0.5


class QualityScore(BaseModel):
    뽑은비율: float
    담당일치비율: float
    짝: list[tuple[str, str]]

    @property
    def 통과(self) -> bool:
        return self.뽑은비율 >= PASS_RECALL and self.담당일치비율 >= PASS_OWNER


def score_draft(draft: Criteria, gold: Criteria) -> QualityScore:
    gold_reqs = [r for r in gold.요구 if not r.삭제]
    if not gold_reqs:
        raise ValueError("정답 세트에 요구 문장이 없다")
    free = [r for r in draft.요구 if not r.삭제]

    pairs = []
    same_owner = 0
    for g in gold_reqs:
        best, best_ratio = None, 0.0
        for d in free:
            ratio = SequenceMatcher(None, g.문장, d.문장).ratio()
            if ratio > best_ratio:
                best, best_ratio = d, ratio
        if best is None or best_ratio < MATCH_RATIO:
            continue
        free.remove(best)
        pairs.append((g.번호, best.번호))
        if g.담당 == best.담당:
            same_owner += 1

    return QualityScore(
        뽑은비율=len(pairs) / len(gold_reqs),
        담당일치비율=same_owner / len(pairs) if pairs else 0.0,
        짝=pairs,
    )
