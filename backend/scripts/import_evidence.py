"""[근거 카드] 시험 추출 md 를 처음 데이터로 넣는다(사람이 실행). 카드는 기밀(S)이라 data/ (git 제외)에만 쓴다.

사용: python -I scripts/import_evidence.py <cards md> <products md>
"""

import sys
from pathlib import Path

from notice_analyzer.config import Settings
from notice_analyzer.evidence.markdown import load_case_cards, load_product_cards
from notice_analyzer.evidence.repo import EvidenceRepo


def main(argv: list[str]) -> None:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    cases = load_case_cards(Path(argv[1]).read_text(encoding="utf-8"))
    products = load_product_cards(Path(argv[2]).read_text(encoding="utf-8"))
    if not cases or not products:
        raise SystemExit(f"카드를 못 읽었다: 실적·사례 {len(cases)}, 제품 {len(products)}")
    no_place = [p.id for p in products if not p.산업 and not p.공정]
    if no_place:
        print(f"경고: 제품 카드 {len(no_place)}장에 적용 산업 · 공정이 없다(evidence-design 3-2 필수). "
              "「같은 공정 +2」 점수가 붙지 않는다: " + ", ".join(no_place))
    repo = EvidenceRepo(Settings.load().data_dir / "evidence.sqlite3")
    repo.upsert_cards(cases, products)
    print(f"넣음: 실적·사례 {len(cases)}, 제품 {len(products)} → {repo.path}")


if __name__ == "__main__":
    main(sys.argv)
