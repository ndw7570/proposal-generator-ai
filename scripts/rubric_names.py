"""표본 조사 결과(results.jsonl 여러 개)의 대항목 이름을 모아 빈도를 세고 표준분류 초안을 붙인다.

표준분류(서로 다른 공고의 대항목을 같은 이름으로 묶는 기준)를 정하기 위한 탐색용. 분류 사전은
키워드 첫 일치 방식의 초안이며 사람이 엑셀을 보고 고친다.

사용: python scripts/rubric_names.py data/samples/20261202 data/samples/20261203 ...
출력: data/samples/names.xlsx
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from notice_analyzer.taxonomy import classify, norm_name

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
