"""기업마당 공고를 무작위로 골라 받아 규칙(표 인식)만으로 채점표를 뽑고 엑셀로 정리한다.

채점표 구조(표준분류·평가단계)를 정하기 전에 실제 공고에 어떤 표가 나오는지 보려는 표본 조사용.
LLM 은 공고당 수 분이라 끈다. 대신 "키워드 후보는 있는데 규칙이 못 읽은" 공고를 따로 표시해
규칙을 어디서 보강해야 하는지 보이게 한다.

사용: python scripts/sample_rubrics.py [건수=50] [시드=20261202]
출력: data/samples/<시드>/rubrics.xlsx, results.jsonl (data/ 는 git 에서 제외)
받은 파일은 앱과 같은 data/notices/ 에 저장되므로 화면에서 바로 열어 볼 수 있다.
"""

import json
import random
import sys
import tempfile
import time
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from notice_analyzer.bizinfo import BizinfoClient, filter_notices
from notice_analyzer.config import Settings
from notice_analyzer.pipeline import analyze_files
from notice_analyzer.store import NoticeStore


class _NoLLM:
    """LLM 자리에 끼워 즉시 실패시킨다. analyze_candidate 가 판정실패로 받아 후보 수만 남는다."""

    def complete(self, system: str, user: str) -> str:
        raise ValueError("표본 조사: LLM 끔")


def _verdict(rep) -> str:
    if rep.결과:
        return "규칙 인식"
    if any(f.후보수 for f in rep.파일들):
        return "후보만(규칙 미인식)"
    if any(f.상태.startswith("ok") for f in rep.파일들):
        return "채점표 단서 없음"
    return "읽기 실패"


def main(n: int, seed: int) -> None:
    s = Settings.load()
    notices = [x for x in filter_notices(BizinfoClient(s.bizinfo_api_key).fetch_all()) if x.파일]
    picked = random.Random(seed).sample(notices, min(n, len(notices)))
    store = NoticeStore(s.data_dir)
    out_dir = s.data_dir / "samples" / str(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"후보 공고 {len(notices)}건 중 {len(picked)}건 (시드 {seed})")

    rows_notice, rows_item, rows_file, raw = [], [], [], []
    for i, nt in enumerate(picked, 1):
        t0 = time.time()
        saved = store.save(nt)
        files = store.files(nt.공고ID)
        with tempfile.TemporaryDirectory() as tmp:
            rep = analyze_files(files, _NoLLM(), Path(tmp))
        sec = time.time() - t0
        verdict = _verdict(rep)
        first = rep.결과[0].채점표 if rep.결과 else None
        rows_notice.append([nt.공고ID, nt.공고명, nt.대분류, nt.소관기관, len(files), len(saved.실패), verdict,
                            len(rep.결과), first.유형 if first else "", first.총점 if first else "",
                            " / ".join(f"{it.대항목}({it.배점:g})" for it in first.항목) if first else "",
                            round(sec, 1)])
        for k, rr in enumerate(rep.결과, 1):
            r = rr.채점표
            for it in r.항목:
                rows_item.append([nt.공고ID, nt.공고명, k, r.유형, r.총점, it.대항목, it.배점, it.방식, it.표준분류, it.분량비율, len(it.세부),
                                  "; ".join(d.내용[:40] for d in it.세부), "; ".join(r.가점), "; ".join(r.감점),
                                  r.출처.파일, r.출처.근거, "; ".join(rr.경고)])
        for f in rep.파일들:
            rows_file.append([nt.공고ID, f.파일, f.상태, f.후보수])
        for name, why in saved.실패:
            rows_file.append([nt.공고ID, name, f"다운로드 실패: {why}", 0])
        raw.append({"공고": nt.model_dump(), "결과": rep.model_dump()})
        print(f"[{i:2}/{len(picked)}] {verdict:12} {sec:5.1f}초  {nt.공고명[:40]}")
        time.sleep(0.5)  # 기업마당 서버에 몰아서 요청하지 않게

    with (out_dir / "results.jsonl").open("w", encoding="utf-8") as fp:
        for r in raw:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    wb = Workbook()
    sheets = [
        ("공고별", ["공고ID", "공고명", "대분류", "소관기관", "파일수", "다운실패", "판정", "채점표수", "유형", "총점",
                  "대항목(배점)", "초"], rows_notice),
        ("대항목", ["공고ID", "공고명", "표번호", "유형", "총점", "대항목", "배점", "방식", "표준분류", "분량비율", "세부수", "세부(앞 40자)",
                  "가점", "감점", "파일", "근거", "경고"], rows_item),
        ("파일", ["공고ID", "파일", "상태", "후보수"], rows_file),
    ]
    for idx, (title, head, rows) in enumerate(sheets):
        ws = wb.active if idx == 0 else wb.create_sheet()
        ws.title = title
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(r)
        ws.freeze_panes = "A2"
        for col in range(1, len(head) + 1):
            width = max(len(str(ws.cell(r, col).value or "")) for r in range(1, min(ws.max_row, 200) + 1))
            ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 6), 60)
    wb.save(out_dir / "rubrics.xlsx")

    counts: dict[str, int] = {}
    for r in rows_notice:
        counts[r[6]] = counts.get(r[6], 0) + 1
    print("\n판정 요약:", ", ".join(f"{k} {v}" for k, v in counts.items()))
    print(f"저장: {out_dir / 'rubrics.xlsx'}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50, int(sys.argv[2]) if len(sys.argv) > 2 else 20261202)
