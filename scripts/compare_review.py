"""[AI 검토] 모델 비교: 규칙으로 뽑은 채점표(정답)와 일부러 배점을 바꾼 채점표(오답)를 각 모델에 검토시킨다.

좋은 검토 모델 = 정답엔 "일치", 오답엔 "불일치". 시간도 잰다.
오답은 대항목 두 개의 배점을 ±(작은 배점) 만큼 맞바꿔 합계는 그대로 둔다(합계 검사로는 못 잡는 오류).

사용: python scripts/compare_review.py <건수> <모델> [<모델> ...]
"""

import json
import sys
import tempfile
import time
from pathlib import Path

from notice_analyzer.config import Settings
from notice_analyzer.llm import OpenAICompatClient
from notice_analyzer.review import reasoning_for, review_rubric, source_text
from notice_analyzer.rubric import Rubric
from notice_analyzer.store import NoticeStore
from notice_analyzer.unpack import unpack_uploads


def corrupt(r: Rubric) -> Rubric:
    bad = r.model_copy(deep=True)
    a, b = bad.항목[0], bad.항목[1]
    d = min(a.배점, b.배점) / 2
    a.배점, b.배점 = a.배점 + d, b.배점 - d
    for it in (a, b):
        it.세부 = []  # 세부 합과의 어긋남으로 티 나지 않게
    return bad


def main(n: int, models: list[str]) -> None:
    s = Settings.load()
    store = NoticeStore(s.data_dir)
    cases, seen = [], set()
    for d in sorted((s.data_dir / "samples").glob("*/results.jsonl")):
        for line in d.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            for rr in rec["결과"]["결과"]:
                r = Rubric.model_validate(rr["채점표"])
                key = (r.출처.파일, r.출처.근거)
                if "규칙" in r.출처.근거 and len(r.항목) >= 2 and key not in seen:
                    seen.add(key)
                    cases.append((rec["공고"]["공고ID"], rec["공고"]["공고명"], r))
    cases = cases[:n]
    rows = []
    for nid, name, r in cases:
        with tempfile.TemporaryDirectory() as tmp:
            files = unpack_uploads(store.files(nid), Path(tmp))
            path = next((f for f in files if f.name == r.출처.파일), None)
            src = source_text(path, r.출처.근거) if path else ""
        for model in models:
            client = OpenAICompatClient(s.llm_base_url, model, s.llm_api_key, s.llm_timeout,
                                        reasoning_effort=reasoning_for(model, s.llm_reasoning_effort))
            for label, rub, want in (("정답", r, "일치"), ("오답", corrupt(r), "불일치")):
                t0 = time.time()
                rv = review_rubric(client, rub, src)
                sec = time.time() - t0
                ok = rv.판정 == want
                rows.append((model, label, ok, sec))
                print(f"{name[:24]:24} | {model:14} | {label} | {rv.판정:4} {'O' if ok else 'X'} | {sec:5.0f}초 | {'; '.join(rv.문제)[:70]}",
                      flush=True)
    print("\n요약")
    for model in models:
        mine = [x for x in rows if x[0] == model]
        for label in ("정답", "오답"):
            part = [x for x in mine if x[1] == label]
            print(f"  {model:14} {label}: 맞춤 {sum(x[2] for x in part)}/{len(part)}")
        print(f"  {model:14} 평균 {sum(x[3] for x in mine) / max(len(mine), 1):.0f}초")


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2:])
