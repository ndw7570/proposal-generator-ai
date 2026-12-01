from dataclasses import dataclass, field
from pathlib import Path

import pytest

from notice_analyzer import kordoc_bridge as kb

REAL_HWP = Path("C:/tmp/bz_sample/files/PBLN_000000000127380")


def cell(text, rs=1, cs=1):
    return {"text": text, "rowSpan": rs, "colSpan": cs}


TABLE_BLOCK = {"type": "table", "pageNumber": 12, "table": {"rows": 3, "cols": 3, "cells": [
    [cell("평가 항목", cs=2), cell(""), cell("배점")],
    [cell("기술성\n(60점)", rs=2), cell("혁신성"), cell("30")],
    [cell(""), cell("완성도"), cell("30")],
]}}


@dataclass
class FakeResult:
    success: bool = True
    blocks: list = field(default_factory=list)
    markdown: str = ""


class FakeClient:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def parse(self, path, **kw):
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_table_grid_keeps_merged_cells_blank():
    assert kb.table_grid(TABLE_BLOCK) == [["평가 항목", "", "배점"], ["기술성\n(60점)", "혁신성", "30"], ["", "완성도", "30"]]


def test_hwp_tables_uses_page_numbers():
    c = FakeClient(FakeResult(blocks=[{"type": "paragraph", "text": "x"}, TABLE_BLOCK]))
    assert kb.hwp_tables(Path("a.hwp"), client=c) == [("12쪽", kb.table_grid(TABLE_BLOCK))]


def test_hwp_tables_without_page_numbers_are_numbered():
    blk = dict(TABLE_BLOCK)
    blk.pop("pageNumber")
    assert kb.hwp_tables(Path("a.hwp"), client=FakeClient(FakeResult(blocks=[blk, blk])))[1][0] == "표2"


def test_hwp_text_returns_markdown():
    assert kb.hwp_text(Path("a.hwp"), client=FakeClient(FakeResult(markdown="# 공고\n평가항목"))) == "# 공고\n평가항목"


def test_failures_return_none_not_raise():
    assert kb.hwp_text(Path("a.hwp"), client=FakeClient(FakeResult(success=False))) is None
    assert kb.hwp_tables(Path("a.hwp"), client=FakeClient(RuntimeError("worker died"))) is None


def test_not_configured_returns_none(monkeypatch):
    monkeypatch.setattr(kb, "get_client", lambda: None)
    assert kb.hwp_tables(Path("a.hwp")) is None and kb.hwp_text(Path("a.hwp")) is None


@pytest.mark.skipif(kb.get_client() is None or not REAL_HWP.exists(), reason="kordoc 엔진 또는 실데이터 없음")
def test_real_hwp_rubric_via_kordoc():
    from notice_analyzer.tables import rule_rubrics
    f = next(REAL_HWP.glob("*.hwp"))
    rs = rule_rubrics(f)
    assert [(i.대항목, i.배점) for i in rs[0].항목] == [
        ("스마트공장 구축 필요성", 30), ("지원 적정성", 35), ("공급기업 역량", 15), ("도입기업 역량", 20)]
    assert rs[0].항목[3].방식 == "정량"
    assert rs[0].항목[0].세부[0].내용.startswith("∘데이터 수집")


def test_shutdown_close_swallows_errors():
    class Boom:
        def close(self):
            raise RuntimeError("can't register atexit after shutdown")

    kb._safe_close(Boom())  # 종료 중 오류로 traceback 을 찍지 않는다


def test_settings_default_kordoc_cli_is_vendor_build(tmp_path, monkeypatch):
    from notice_analyzer import config
    monkeypatch.delenv("KORDOC_CLI", raising=False)
    fake_root = tmp_path / "repo"
    cli = fake_root / "vendor" / "kordoc" / "dist" / "cli.js"
    monkeypatch.setattr(config, "REPO_ROOT", fake_root)
    assert config.Settings.load(tmp_path / "none.env").kordoc_cli == ""  # 빌드 전이면 비어 있음
    cli.parent.mkdir(parents=True)
    cli.write_text("// built", encoding="utf-8")
    assert config.Settings.load(tmp_path / "none.env").kordoc_cli == str(cli)
