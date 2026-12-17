"""[공고 기준] 초안 품질 측정(사람이 실행): 공고 폴더 → 실제 모델 초안 → 정답 md 와 비교.

사용: python scripts/eval_criteria.py <공고 폴더> <정답 md> <범위>
"""

import sys
from pathlib import Path

from notice_analyzer.config import Settings
from notice_analyzer.criteria.draft import draft_criteria
from notice_analyzer.criteria.markdown import load_criteria_md
from notice_analyzer.criteria.quality import PASS_OWNER, PASS_RECALL, score_draft
from notice_analyzer.extract import extract_text
from notice_analyzer.llm import OpenAICompatClient
from notice_analyzer.tables import rule_rubrics


def main(folder: Path, gold_md: Path, scope: str) -> None:
    settings = Settings.load()
    client = OpenAICompatClient(
        settings.criteria_llm_base_url or settings.llm_base_url,
        settings.criteria_llm_model or settings.llm_model,
        settings.criteria_llm_api_key or settings.llm_api_key,
        settings.llm_timeout,
    )
    texts, rubrics = [], []
    for path in sorted(p for p in folder.iterdir() if p.is_file()):
        result = extract_text(path)
        if result.text is None:
            print(f"건너뜀: {path.name} ({result.status})")
            continue
        texts.append(result.text)
        rubrics.extend(rule_rubrics(path))

    gold = load_criteria_md(gold_md.read_text(encoding="utf-8"), folder.name)
    draft = draft_criteria(client, "\n\n".join(texts), rubrics, folder.name, scope,
                           write_layers=bool(settings.criteria_llm_model))
    score = score_draft(draft, gold)
    print(f"뽑은 비율: {score.뽑은비율:.0%} (기준 {PASS_RECALL:.0%})")
    print(f"담당 일치 비율: {score.담당일치비율:.0%} (기준 {PASS_OWNER:.0%})")
    print("통과" if score.통과 else "미달")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
