"""실제 공고 폴더들로 파이프라인을 돌려 결과를 표로 찍는다(로컬 LLM 필요).

사용: python scripts/acceptance.py <폴더> [<폴더> ...]   (각 폴더 = 공고 하나의 파일들)
"""

import sys
import tempfile
import time
from pathlib import Path

from notice_analyzer.config import Settings
from notice_analyzer.llm import OpenAICompatClient
from notice_analyzer.pipeline import analyze_files


def main(folders: list[str]) -> None:
    s = Settings.load()
    client = OpenAICompatClient(s.llm_base_url, s.llm_model, s.llm_api_key, s.llm_timeout,
                                reasoning_effort=s.llm_reasoning_effort)
    print(f"모델: {s.llm_model}")
    for folder in folders:
        files = sorted(p for p in Path(folder).iterdir() if p.is_file() and not p.name.endswith(".txt"))
        t0 = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            rep = analyze_files(files, client, Path(tmp), mode="llm")
        print(f"\n## {Path(folder).name}  ({time.time() - t0:.0f}초)")
        for f in rep.파일들:
            print(f"  - {f.파일[:50]} | {f.상태} | 후보 {f.후보수}")
        if not rep.결과:
            print("  결과 없음")
        for res in rep.결과:
            r = res.채점표
            items = ", ".join(f"{it.대항목} {it.배점:g}" if it.배점 is not None else f"{it.대항목} -" for it in r.항목)
            print(f"  [{r.유형}] {r.출처.파일[:40]} 총점 {r.총점} | {items}")
            for w in res.경고:
                print(f"     경고: {w}")


if __name__ == "__main__":
    main(sys.argv[1:])
