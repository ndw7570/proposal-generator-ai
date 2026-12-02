"""표본 조사 결과(results.jsonl 여러 개)의 대항목 이름을 모아 빈도를 세고 표준분류 초안을 붙인다.

표준분류(서로 다른 공고의 대항목을 같은 이름으로 묶는 기준)를 정하기 위한 탐색용. 분류 사전은
키워드 첫 일치 방식의 초안이며 사람이 엑셀을 보고 고친다.

사용: python scripts/rubric_names.py data/samples/20261202 data/samples/20261203 ...
출력: data/samples/names.xlsx
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

# 초안(2026-12-02, 표본 194건 · 대항목 160개를 보고 정함). 위에서부터 처음 맞는 분류를 쓴다.
# 순서가 곧 우선순위다: "사업성과" 는 사업성보다 성과, "기술 실현 가능성" 은 계획보다 기술성.
TAXONOMY = [
    ("필요성", r"필요성|목적의|시급|문제"),
    ("성과·파급효과", r"효과|성과|파급|기여|일자리|시너지|정착"),
    ("사업목적 부합", r"적합성|부합|연계성|정책|지역"),
    ("기술성", r"기술|창의|독창|혁신|품질|인증|시연|IP|R&D"),
    ("사업성", r"사업화|시장|경쟁력|상품|판매|수출|매출|성장|확장|가격"),
    ("계획 충실성", r"계획|추진|구체성|적정|적절|타당|충실|일정|사업비|직무|준비도|가능성|교섭|비전"),
    ("수행역량", r"역량|능력|건실|재무|현황|업력|근로자|규모|시설|의지|자세|수행기관|기반|관리체계"),
]
OTHER = "기타(사업 고유)"


def norm_name(name: str) -> str:
    s = re.sub(r"\s+", " ", name).strip()
    s = re.sub(r"^[◦○ㅇ·\-]\s*", "", s)
    s = re.sub(r"^[①-⑳]\s*", "", s)
    s = re.sub(r"^[\dⅠ-Ⅹ]+(\.\d+)*\.?\s+", "", s)  # "1. ", "2.3 " 번호
    s = re.sub(r"\s*\([^()]*\d[^()]*\)\s*(\*.*)?$", "", s)  # 끝의 척도 "(매우우수5, 우수4 …)"
    return s.strip()


def classify(name: str) -> str:
    return next((cat for cat, pat in TAXONOMY if re.search(pat, name)), OTHER)


def main(dirs: list[str]) -> None:
    seen: set[str] = set()
    names: dict[str, list] = defaultdict(list)
    rubrics = 0
    for d in dirs:
        for line in (Path(d) / "results.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            nid = rec["공고"]["공고ID"]
            if nid in seen:
                continue
            seen.add(nid)
            for rr in rec["결과"]["결과"]:
                rb = rr["채점표"]
                rubrics += 1
                for it in rb["항목"]:
                    names[norm_name(it["대항목"])].append((it["배점"], rb["유형"], rec["공고"]["공고명"]))

    wb = Workbook()
    ws = wb.active
    ws.title = "대항목 이름"
    ws.append(["이름", "분류 초안", "횟수", "평균 배점", "유형", "예시 공고"])
    rows = sorted(names.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for name, occ in rows:
        pts = [p for p, _, _ in occ if p is not None]
        ws.append([name, classify(name), len(occ), round(sum(pts) / len(pts), 1) if pts else "",
                   ",".join(sorted({t for _, t, _ in occ})), occ[0][2][:50]])

    cat = defaultdict(lambda: [0, 0.0, []])
    for name, occ in rows:
        c = cat[classify(name)]
        c[0] += len(occ)
        c[1] += sum(p for p, _, _ in occ if p is not None)
        c[2].append(name)
    ws2 = wb.create_sheet("분류 초안")
    ws2.append(["분류", "대항목 수", "평균 배점", "이름들"])
    for k, (n, s, ns) in sorted(cat.items(), key=lambda kv: -kv[1][0]):
        ws2.append([k, n, round(s / n, 1) if n else "", " / ".join(ns)])
    for w in (ws, ws2):
        for c in w[1]:
            c.font = Font(bold=True)
        w.freeze_panes = "A2"
        w.column_dimensions["A"].width = 36
    out = Path(dirs[0]).parent / "names.xlsx"
    wb.save(out)

    print(f"공고 {len(seen)}건, 채점표 {rubrics}개, 대항목 {sum(len(v) for v in names.values())}개, 이름 {len(names)}종")
    for k, (n, s, ns) in sorted(cat.items(), key=lambda kv: -kv[1][0]):
        print(f"  {k:10} {n:3}개  평균 {s / n:4.1f}점  예: {', '.join(ns[:4])}")
    print(f"저장: {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
