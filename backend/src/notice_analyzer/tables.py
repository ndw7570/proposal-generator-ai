"""규칙 기반 채점표 추출: 문서의 표를 칸 단위로 읽어 "배점" 열이 있는 표를 채점표로 만든다.

LLM 보다 수백 배 빠르고 원문 숫자를 그대로 쓴다. 배점 합이 맞지 않거나 표를 못 찾으면 None/[] 를
돌려주고, 그때만 LLM 으로 넘긴다(pipeline). hwp(바이너리)는 kordoc 엔진이 설정돼 있을 때만 표를 읽는다.
"""

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pymupdf

from . import extract, kordoc_bridge
from .rubric import Detail, Item, Rubric, Source, validate_rubric

_HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
_ITEM_HEADERS = ("평가항목", "심사항목", "평가지표", "평가요소", "평가부문", "항목")
_DETAIL_HEADERS = ("평가기준", "세부", "내용", "지표", "평가요소", "심사기준")
_TOTAL_WORDS = {"합계", "계", "총계", "총점", "합"}
_NUM = re.compile(r"\d+(?:\.\d+)?")
# 배점 칸은 숫자(와 "점")만 인정한다. "12%이상" 같은 구간 기준표를 채점표로 오인하지 않게.
_POINTS = re.compile(r"^\s*\(?\s*(\d+(?:\.\d+)?)\s*점?\s*\)?\s*$")  # "15", "15점", "(5)"
_SKIP_WORDS = {"소계"}
# "기술성 (30)", 줄바꿈된 "기술성 / (30점)", "도입기업 역량 (20점, 정량평가)" 모두 소계로 읽는다.
_SUBTOTAL = re.compile(r"^(.*?)\s*\(\s*(\d+(?:\.\d+)?)\s*점?\s*(?:[,·][^)]*)?\)\s*$", re.S)

Rows = list[list[str]]
_MAX_SCALE_CELL = 20  # 척도 칸은 짧다("우수 20", "상 (5)"). 긴 칸은 문항·설명이다.


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def _num(s: str | None) -> float | None:
    m = _NUM.search(s or "")
    return float(m.group()) if m else None


def _clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    # "기 술 성", "기 업 건실도" 처럼 앞에서부터 글자마다 띄운 부분은 붙인다(표 칸 맞춤용 띄어쓰기).
    tokens = s.split(" ")
    k = next((i for i, t in enumerate(tokens) if len(t) != 1), len(tokens))
    if k >= 2:
        s = " ".join(["".join(tokens[:k])] + tokens[k:])
    return s


def _ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _scale_piece(cell: str) -> str:
    """척도 칸이면 글자, 아니면 "". 체크박스(□)는 떼고 본다."""
    c = _ws((cell or "").replace("□", ""))
    if not c or len(c) > _MAX_SCALE_CELL or not re.search(r"\d", c) or re.match(r"^\d+\.", c):
        return ""
    return c


def _total_row(cell: str | None) -> tuple[bool, float | None]:
    """합계 칸인가, 그 칸에 적힌 합계값. "합계", "총 점(70)", "최대(107)" 모양."""
    m = re.fullmatch(r"(?:합계|계|총계|총점|합)(?:최대)?\(?(\d+(?:\.\d+)?)?점?\)?", _norm(cell))
    return (True, float(m.group(1)) if m and m.group(1) else None) if m else (False, None)


def _find_col(header: list[str], names: tuple[str, ...], exclude: set[int]) -> int | None:
    for name in names:
        for i, cell in enumerate(header):
            if i not in exclude and name in _norm(cell):
                return i
    return None


def parse_rubric_table(rows: Rows, file: str, where: str) -> Rubric | None:
    h = next((i for i, r in enumerate(rows) if any(_norm(c).startswith("배점") for c in r)), None)
    if h is None:
        return _parse_named_points(rows, file, where)
    header = rows[h]
    pts_col = next(i for i, c in enumerate(header) if _norm(c).startswith("배점"))
    item_col = _find_col(header, _ITEM_HEADERS, {pts_col})
    group_col = _find_col(header, ("구분",), {pts_col} | ({item_col} if item_col is not None else set()))
    if item_col is None:
        item_col, group_col = (group_col, None) if group_col is not None else (0, None)
    # 머리 이름만으로 고른 열이 틀릴 수 있다(북구: 오른쪽 "평가지표" 열은 비고용). 왼쪽 열에 "운영 역량 (35점)"
    # 같은 소계 이름이 2개 이상이면 그 열이 대항목 열이다. "구분"(정량/정성 묶음) 열은 제외.
    body = rows[h + 1:]
    subtotals = lambda c: sum(1 for r in body if c < len(r) and _SUBTOTAL.match((r[c] or "").strip()))  # noqa: E731
    if subtotals(item_col) == 0:
        item_col = next((c for c in range(item_col) if c != group_col and subtotals(c) >= 2), item_col)
    detail_col = _find_col(header, _DETAIL_HEADERS, {pts_col, item_col} | ({group_col} - {None}))
    if detail_col is None:
        # 머리 칸이 병합돼("평가 항목" 이 두 칸 차지) 세부 열 머리가 빈칸인 표: 항목과 배점 사이 빈 머리 열을 세부로 본다.
        detail_col = next((i for i in range(item_col + 1, pts_col) if not _norm(header[i])), None)
    # 세부와 배점 사이 머리가 빈 열 = 척도 열(북구: "우수 | 20"). 척도는 세부 아래 줄로 이어진다.
    scale_cols = [i for i in range(detail_col + 1, pts_col) if not _norm(header[i])] if detail_col is not None else []

    items: dict[str, dict] = {}
    bonus: list[str] = []
    penalty: list[str] = []
    total = None
    cur_item, cur_group = None, ""
    pending = ""  # 배점이 다음 줄에 따로 적힌 세부("가격 경쟁력" / 빈칸 20)를 앞 세부 글자에 붙이려고 기억한다
    scale: list[str] = []  # 지금 세부의 척도 조각. 세부 글자가 새로 나오면 새 목록
    for row in rows[h + 1:]:
        cell = lambda i: (row[i] if i is not None and i < len(row) else "") or ""  # noqa: E731
        hits = [_total_row(c) for c in row[:max(item_col, group_col or 0) + 1]]
        if any(is_total for is_total, _ in hits):
            # 단계별 표는 합계가 "총 점(70)" 처럼 이름 칸에 있다(전북 마을기업: 재무 30 + 대면 70).
            total = next((v for _, v in hits if v is not None), None) or _num(cell(pts_col))
            continue
        if _norm(cell(group_col)):
            cur_group = _norm(_SUBTOTAL.sub(r"\1", cell(group_col)))
        if any(_norm(c) in _SKIP_WORDS for c in row):  # "소계" 는 어느 열에 있든 평가항목이 아니다
            continue
        if _norm(cell(item_col)):
            raw = cell(item_col)
            pm = _POINTS.match(cell(pts_col))
            sm = _SUBTOTAL.match(raw.strip())
            label = _clean_name(sm.group(1) if sm else raw)
            if "가점" in _norm(raw) or "감점" in _norm(raw):
                # 가점·감점은 100점 안의 평가항목이 아니다. 따로 모은다.
                text = f"{label}: 최대 {float(pm.group(1)):g}점" if pm else label
                (bonus if "가점" in _norm(raw) else penalty).append(text)
                cur_item = None
                scale = []  # 가점 줄 뒤 칸이 앞 세부 척도에 붙지 않게
                continue
            m = _SUBTOTAL.match(raw.strip())
            cur_item = _clean_name(m.group(1) if m else raw)
            # "(20점, 정량평가)" 처럼 항목 이름에 평가 방식이 붙은 경우도 구분으로 쓴다.
            group = cur_group + ("정량" if "정량" in raw else "정성" if "정성" in raw else "")
            items.setdefault(cur_item, {"subtotal": float(m.group(2)) if m else None,
                                        "details": [], "group": group})
            pending = ""
            scale = []
        text = re.sub(r"\s+", " ", cell(detail_col)).strip()
        if text:
            pending = text
            scale = []
        # 한 줄의 척도 칸("우수" | "20")을 이은 뒤 거른다. 착안사항 같은 문장 칸은 척도가 아니다.
        piece = _scale_piece(" ".join(cell(i) for i in scale_cols))
        if piece and cur_item is not None:
            scale.append(piece)  # 목록을 세부와 공유하므로 아래 줄 조각도 같은 세부에 붙는다
        pm = _POINTS.match(cell(pts_col))
        pts = float(pm.group(1)) if pm else None
        if cur_item is None or pts is None:
            continue
        items[cur_item]["details"].append((text or pending, pts, scale))
        pending = ""

    built = []
    for name, it in items.items():
        if not it["details"]:
            continue
        pts_sum = sum(p for _, p, _ in it["details"])
        details = []
        if detail_col is not None:
            details = [Detail(내용=t, 배점=p, 척도="/".join(sc)) for t, p, sc in it["details"]]
        method = "정량" if "정량" in it["group"] else "정성" if "정성" in it["group"] else ""
        built.append(Item(대항목=name, 배점=it["subtotal"] if it["subtotal"] is not None else pts_sum,
                          방식=method, 세부=details))
    # "배점" 열에 등급 글자(S/A/B)·구간("30%이상")만 있는 표는 배점 열로 못 읽는다. 이름 괄호 방식으로 다시 본다.
    return _finish(built, total, bonus, penalty, file, where) or _parse_named_points(rows, file, where)


def _finish(built: list[Item], total: float | None, bonus: list[str], penalty: list[str],
            file: str, where: str) -> Rubric | None:
    if len(built) < 2:
        return None
    item_sum = sum(i.배점 for i in built)
    # 합계 줄이 있으면 그것과, 없으면 100점과 맞아야 채점표로 인정한다(구간표·옵션표 오인 방지).
    if item_sum != (total if total is not None else 100):
        return None
    rubric = Rubric(유형="A", 총점=item_sum, 항목=built, 가점=bonus, 감점=penalty,
                    출처=Source(파일=file, 근거=f"표 인식(규칙) · {where}"))
    # 합이 안 맞으면 규칙이 표를 잘못 읽었을 수 있다. 확정하지 않고 LLM 에 넘긴다.
    return rubric if not validate_rubric(rubric) else None


_NAMED_HEADERS = _ITEM_HEADERS + ("평가기준",)


def _parse_named_points(rows: Rows, file: str, where: str) -> Rubric | None:
    """배점 열이 없고 배점이 이름 괄호에만 있는 표: 첫 열 = 대항목 "기술성 (30)", 둘째 열 = 세부 "혁신성 (10)".

    세부 배점은 둘째 열 괄호, 없으면 셋째 열(문항) 끝 괄호에서 읽는다. 척도 열(10/8/6, "상 (5)")은
    세부 배점이 아니므로 보지 않는다. 대항목 이름에 배점이 없으면 세부 합을 쓴다.
    """
    h = next((i for i, r in enumerate(rows) if any(n in _norm(c) for c in r for n in _NAMED_HEADERS)), None)
    if h is None:
        return None
    items: list[dict] = []
    bonus: list[str] = []
    penalty: list[str] = []
    total = None
    cur = None
    for row in rows[h + 1:]:
        cell = lambda i: (row[i] if i < len(row) else "") or ""  # noqa: E731
        n0 = _norm(cell(0))
        is_total, value = _total_row(cell(0))
        if is_total:
            total = value if value is not None else                 next((float(m.group(2)) for c in row[1:] if (m := _SUBTOTAL.match(c.strip()))), None)
            continue
        if n0 in _SKIP_WORDS:
            continue
        if n0:
            if "가점" in n0 or "감점" in n0:
                rest = " ".join(re.sub(r"\s+", " ", c).strip() for c in row[1:] if _norm(c))
                (bonus if "가점" in n0 else penalty).append(f"{_clean_name(cell(0))}: {rest}" if rest else cell(0))
                cur = None
                continue
            m = _SUBTOTAL.match(cell(0).strip())
            # 이름 칸 바로 옆 머리 없는 칸에 배점만 숫자로 둔 표("성장성 | 10")도 있다.
            side = _POINTS.match(cell(1)) if not m else None
            cur = {"name": _clean_name(m.group(1) if m else cell(0)),
                   "pts": float(m.group(2)) if m else float(side.group(1)) if side else None, "details": []}
            items.append(cur)
            if side:
                continue
        if cur is None or not _norm(cell(1)):
            continue
        m1 = _SUBTOTAL.match(cell(1).strip())
        # 셋째 칸은 문항 끝 배점("…적절한가?(15)")일 때만 쓴다. "S (5) A (4)" 처럼 괄호가 여럿이면 척도다.
        m2 = _SUBTOTAL.match(cell(2).strip()) if len(re.findall(r"\(\s*\d", cell(2))) == 1 else None
        # 척도는 문항 칸(셋째 칸) 뒤에 같은 줄로 펼쳐진다("10 | 8 | 6", "상 (5) | 중 (3)").
        sc = "/".join(x for c in row[3:] if (x := _scale_piece(c)))
        if m1:
            name = _clean_name(m1.group(1)) or (_clean_name(m2.group(1)) if m2 else _clean_name(cell(2)))
            cur["details"].append((name, float(m1.group(2)), sc))
        elif m2:
            cur["details"].append((_clean_name(cell(1)), float(m2.group(2)), sc))

    built = []
    for it in items:
        if it["pts"] is None and not it["details"]:
            continue  # "기본요건" 처럼 배점 없는 제목 줄
        pts = it["pts"] if it["pts"] is not None else sum(p for _, p, _ in it["details"])
        built.append(Item(대항목=it["name"], 배점=pts,
                          세부=[Detail(내용=t, 배점=p, 척도=sc) for t, p, sc in it["details"]]))
    return _finish(built, total, bonus, penalty, file, where)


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
        if ext == ".hwp":
            return kordoc_bridge.hwp_tables(path) or []
    except Exception:  # 표 인식 실패는 치명적이지 않다: LLM 경로가 남아 있다
        return []
    return []


def _header_key(rows: Rows) -> str:
    return "".join(_norm(c) for c in rows[0]) if rows else ""


def rule_rubrics(path: Path) -> list[Rubric]:
    tables = extract_tables(path)
    out = []
    i = 0
    while i < len(tables):
        # 쪽이 넘어가며 갈라진 표는 머리 줄이 같은 표로 이어진다. 합쳐서 먼저 읽고, 안 되면 하나씩 읽는다
        # (같은 머리의 독립된 표 두 개는 합치면 200점이 되어 거절되므로 하나씩 경로로 간다).
        j = i + 1
        while j < len(tables) and _header_key(tables[j][1]) and _header_key(tables[j][1]) == _header_key(tables[i][1]):
            j += 1
        group = tables[i:j]
        merged = None
        if len(group) > 1:
            rows = group[0][1] + [row for _, t in group[1:] for row in t[1:]]
            merged = parse_rubric_table(rows, path.name, f"{group[0][0]}~{group[-1][0]}")
        if merged is not None:
            out.append(merged)
        else:
            for where, rows in group:
                r = parse_rubric_table(rows, path.name, where)
                if r is not None:
                    out.append(r)
        i = j
    return out
