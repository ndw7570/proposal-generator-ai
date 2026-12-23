import re

from .model import CaseCard, LinkedCase, ProductCard

CARD_ID = re.compile(r"^[A-Z]{1,2}-\d+$")
ANY_ID = re.compile(r"[A-Z]{1,2}-\d+")
EMPTY = {"", "-", "없음", "원문에 없음"}
PROBLEM_TYPES = ("제어·최적화", "분석·시각화", "예측", "인식", "기타")
YEAR = re.compile(r"20\d{2}")
BUNDLE = re.compile(r"([A-Z]{1,2})-(\d+)((?:·\d+)*)")
SOURCE_NOTE = re.compile(r"\(\s*[A-Z]{2}\s+L\d[^)]*\)")
SIDE_NOTE = re.compile(r"\([^()]*(?:원문에 없음|용도)[^()]*\)")
PROJECT_TAG = "(과제 적용)"


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().split("|")[1:-1]]


def _tables(md: str) -> list[tuple[list[str], list[list[str]]]]:
    tables = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].startswith("| id |"):
            header = _cells(lines[i])
            rows = []
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            tables.append((header, [r for r in rows if r and CARD_ID.match(r[0])]))
        else:
            i += 1
    return tables


def _value(text: str) -> str:
    return "" if text in EMPTY else text


def _split(text: str) -> list[str]:
    return [p.strip() for p in text.split(",") if _value(p.strip())]


def _problem_types(text: str) -> list[str]:
    found = []
    rest = text
    for name in PROBLEM_TYPES:
        if name in rest:
            found.append((text.index(name), name))
            rest = rest.replace(name, " ")
    return [name for _, name in sorted(found)]


def _date_status(text: str) -> tuple[int | None, str]:
    years = [int(y) for y in YEAR.findall(text)]
    status = "진행 중" if "진행" in text else "완료" if "완료" in text else "모름"
    return (max(years) if years else None), status


def _customer(text: str) -> tuple[str, str]:
    if text.startswith("행에 없음"):
        return "", text
    return _value(text), ""


def _industry_process_types(text: str) -> tuple[str, list[str], list[str]]:
    parts = [p.strip() for p in text.split(" / ")]
    industry = _value(parts[0]) if parts else ""
    process = [_value(parts[1])] if len(parts) > 1 and _value(parts[1]) else []
    types = _problem_types(parts[2]) if len(parts) > 2 else []
    return industry, process, types


def _bundle(memo: str) -> list[str]:
    ids = []
    for prefix, first, more in BUNDLE.findall(memo.split("묶음", 1)[1] if "묶음" in memo else ""):
        ids.append(f"{prefix}-{first}")
        ids += [f"{prefix}-{n}" for n in more.split("·") if n]
    return ids


def load_case_cards(md: str) -> list[CaseCard]:
    cards = []
    for header, rows in _tables(md):
        if "종류" not in header:
            continue
        for row in rows:
            f = dict(zip(header, row))
            year, status = _date_status(f.get("날짜·상태", ""))
            customer, customer_note = _customer(f.get("고객", ""))
            industry, process, types = _industry_process_types(f.get("산업 / 공정 / 유형", ""))
            memo = " ".join(m for m in (f.get("메모", ""), customer_note) if m)
            cards.append(CaseCard(
                id=f["id"], 종류=f["종류"], 주장=f["주장"], 출처=f.get("출처", ""),
                효과수치=_value(f.get("효과 수치", "")), 규모=_value(f.get("규모", "")),
                연도=year, 상태=status, 고객=customer, 산업=industry, 공정=process, 문제유형=types,
                주체=_value(f.get("주체", "")), 묶음=_bundle(memo), 메모=memo,
            ))
    return cards


def _linked(text: str) -> list[LinkedCase]:
    if _value(text) == "":
        return []
    segments = [s.strip() for s in re.split(r",(?![^()]*\))", text) if s.strip()]
    applies_to_all = "추정" in segments[-1] and not any("(" in s for s in segments[:-1])
    links = []
    for s in segments:
        for card_id in ANY_ID.findall(s.split("(")[0]):
            links.append(LinkedCase(id=card_id, 추정=("추정" in s) or applies_to_all))
    return links


def _places(text: str) -> tuple[list[str], list[str], list[str]]:
    cleaned = SIDE_NOTE.sub("", SOURCE_NOTE.sub("", text)).strip()
    industries: list[str] = []
    processes: list[str] = []
    project: list[str] = []
    if _value(cleaned) == "" or cleaned.startswith("원문에 없음"):
        return industries, processes, project
    for entry in (e.strip() for e in cleaned.split(";")):
        if not entry:
            continue
        if PROJECT_TAG in entry:
            project.append(entry.replace(PROJECT_TAG, "").strip())
        elif " / " in entry:
            industry, process = entry.split(" / ", 1)
            industries.append(industry.strip())
            processes.append(process.strip())
        else:
            industries.append(entry)
    return industries, processes, project


def load_product_cards(md: str) -> list[ProductCard]:
    cards = []
    for header, rows in _tables(md):
        if "한 줄 설명" not in header:
            continue
        for row in rows:
            f = dict(zip(header, row))
            target = _value(f.get("목표 수치 (실측 아님)", ""))
            industries, processes, project = _places(f.get("적용 산업·공정", ""))
            memo = f"제공: {f['제공']}" if _value(f.get("제공", "")) else ""
            if _value(f.get("과제", "")):
                memo = f"과제: {f['과제']}"
            cards.append(ProductCard(
                id=f["id"], 대표이름=f.get("대표 이름") or f.get("이름", ""), 한줄설명=f["한 줄 설명"],
                출처=f.get("출처", ""), 다른이름=_split(f.get("다른 이름", "")),
                문제유형=[re.sub(r"\(.*?\)", "", t).strip() for t in _split(f.get("문제 유형", ""))],
                주요기능=_value(f.get("주요 기능", "")), 핵심기술=_value(f.get("핵심 기술", "")),
                인증=_value(f.get("인증·특허·TRL", "")), 출시=_value(f.get("출시") or f.get("상태", "")),
                산업=industries, 공정=processes, 과제적용=project,
                제품수치=f"목표: {target}" if target else "", 연결사례=_linked(f.get("연결 사례", "")), 메모=memo,
            ))
    return cards
