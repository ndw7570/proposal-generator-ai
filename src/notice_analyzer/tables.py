"""규칙 기반 채점표 추출: 문서의 표를 칸 단위로 읽어 "배점" 열이 있는 표를 채점표로 만든다.

LLM 보다 수백 배 빠르고 원문 숫자를 그대로 쓴다. 배점 합이 맞지 않거나 표를 못 찾으면 None/[] 를
돌려주고, 그때만 LLM 으로 넘긴다(pipeline). hwp(바이너리)는 표 구조를 읽지 못해 대상이 아니다.
"""

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pymupdf

from . import extract
from .rubric import Detail, Item, Rubric, Source, validate_rubric

_HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
_ITEM_HEADERS = ("평가항목", "심사항목", "평가지표", "평가요소", "평가부문", "항목")
_DETAIL_HEADERS = ("평가기준", "세부", "내용", "지표", "평가요소", "심사기준")
_TOTAL_WORDS = {"합계", "계", "총계", "총점", "합"}
_NUM = re.compile(r"\d+(?:\.\d+)?")
_SUBTOTAL = re.compile(r"^(.*?)\s*\(\s*(\d+(?:\.\d+)?)\s*점?\s*\)\s*$", re.S)

Rows = list[list[str]]


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def _num(s: str | None) -> float | None:
    m = _NUM.search(s or "")
    return float(m.group()) if m else None


def _clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    # "기 술 성" 처럼 글자마다 띄운 이름은 붙인다.
    if re.fullmatch(r"(\S )+\S", s):
        s = s.replace(" ", "")
    return s


def _find_col(header: list[str], names: tuple[str, ...], exclude: set[int]) -> int | None:
    for name in names:
        for i, cell in enumerate(header):
            if i not in exclude and name in _norm(cell):
                return i
    return None


def parse_rubric_table(rows: Rows, file: str, where: str) -> Rubric | None:
    h = next((i for i, r in enumerate(rows) if any(_norm(c).startswith("배점") for c in r)), None)
    if h is None:
        return None
    header = rows[h]
    pts_col = next(i for i, c in enumerate(header) if _norm(c).startswith("배점"))
    item_col = _find_col(header, _ITEM_HEADERS, {pts_col})
    group_col = _find_col(header, ("구분",), {pts_col} | ({item_col} if item_col is not None else set()))
    if item_col is None:
        item_col, group_col = (group_col, None) if group_col is not None else (0, None)
    detail_col = _find_col(header, _DETAIL_HEADERS, {pts_col, item_col} | ({group_col} - {None}))

    items: dict[str, dict] = {}
    total = None
    cur_item, cur_group = None, ""
    for row in rows[h + 1:]:
        cell = lambda i: (row[i] if i is not None and i < len(row) else "") or ""  # noqa: E731
        if any(_norm(c) in _TOTAL_WORDS for c in row[:max(item_col, group_col or 0) + 1]):
            total = _num(cell(pts_col))
            continue
        if _norm(cell(group_col)):
            cur_group = _norm(_SUBTOTAL.sub(r"\1", cell(group_col)))
        if _norm(cell(item_col)):
            raw = cell(item_col)
            m = _SUBTOTAL.match(raw.strip())
            cur_item = _clean_name(m.group(1) if m else raw)
            items.setdefault(cur_item, {"subtotal": float(m.group(2)) if m else None,
                                        "details": [], "group": cur_group})
        pts = _num(cell(pts_col))
        if cur_item is None or pts is None:
            continue
        items[cur_item]["details"].append((re.sub(r"\s+", " ", cell(detail_col)).strip(), pts))

    built = []
    for name, it in items.items():
        if not it["details"]:
            continue
        pts_sum = sum(p for _, p in it["details"])
        details = [Detail(내용=t, 배점=p) for t, p in it["details"]] if detail_col is not None else []
        method = "정량" if "정량" in it["group"] else "정성" if "정성" in it["group"] else ""
        built.append(Item(대항목=name, 배점=it["subtotal"] if it["subtotal"] is not None else pts_sum,
                          방식=method, 세부=details))
    if len(built) < 2:
        return None
    rubric = Rubric(유형="A", 총점=total if total is not None else sum(i.배점 for i in built),
                    항목=built, 출처=Source(파일=file, 근거=f"표 인식(규칙) · {where}"))
    # 합이 안 맞으면 규칙이 표를 잘못 읽었을 수 있다. 확정하지 않고 LLM 에 넘긴다.
    return rubric if not validate_rubric(rubric) else None


def _pdf_tables(path: Path) -> list[tuple[str, Rows]]:
    out = []
    with pymupdf.open(path) as doc:
        for pno, page in enumerate(doc):
            for t in page.find_tables().tables:
                out.append((f"{pno + 1}쪽", [[c or "" for c in r] for r in t.extract()]))
    return out


def _cell_text(el: ET.Element) -> str:
    """셀 안 글자. 셀 속의 표(중첩 표)는 따로 읽으므로 건너뛴다."""
    parts = []
    for child in el:
        if child.tag == _HP + "tbl":
            continue
        if child.tag == _HP + "t" and child.text:
            parts.append(child.text)
        if child.tag == _HP + "p" and parts:
            parts.append("\n")
        parts.append(_cell_text(child))
    return "".join(parts)


def _hwpx_tables(path: Path) -> list[tuple[str, Rows]]:
    out = []
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
                       key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
        for name in names:
            if z.getinfo(name).file_size > extract.MAX_STREAM_BYTES:
                continue
            root = ET.fromstring(z.read(name))
            for tbl in root.iter(_HP + "tbl"):
                cells = []
                for tr in tbl.findall(_HP + "tr"):
                    for tc in tr.findall(_HP + "tc"):
                        addr = tc.find(_HP + "cellAddr")
                        if addr is None:
                            continue
                        cells.append((int(addr.get("rowAddr", 0)), int(addr.get("colAddr", 0)),
                                      _cell_text(tc).strip()))
                if not cells:
                    continue
                nrow = max(r for r, _, _ in cells) + 1
                ncol = max(c for _, c, _ in cells) + 1
                grid = [[""] * ncol for _ in range(nrow)]
                for r, c, text in cells:
                    grid[r][c] = text  # 병합된 칸은 빈칸으로 남는다(PDF 표 인식과 같은 모양)
                out.append((f"표{len(out) + 1}", grid))
    return out


def extract_tables(path: Path) -> list[tuple[str, Rows]]:
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            return _pdf_tables(path)
        if ext == ".hwpx":
            return _hwpx_tables(path)
    except Exception:  # 표 인식 실패는 치명적이지 않다: LLM 경로가 남아 있다
        return []
    return []


def rule_rubrics(path: Path) -> list[Rubric]:
    out = []
    for where, rows in extract_tables(path):
        r = parse_rubric_table(rows, path.name, where)
        if r is not None:
            out.append(r)
    return out
