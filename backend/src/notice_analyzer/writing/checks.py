import re
from dataclasses import dataclass

ID = r"[A-Z]{1,2}-\d+"
CITATION = re.compile(rf"\[(?:근거\s*)?({ID}(?:\s*,\s*{ID})*)\]")
INTERNAL_PAREN = re.compile(rf"\s*\((?:\s*(?:R\d{{2}}(?:\s*~\s*R\d{{2}})?|문제\s?\d+|{ID})\s*,?)+\)")
LATIN_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[ /\-]+[A-Za-z][A-Za-z0-9]*)*")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SEQUENCE_NUMBER = re.compile(r"\d+\s*(?:년차|차년도|단계|차)")
YEAR_HEADING = re.compile(r"^\s*[-◦*]?\s*(\d)\s*년차")
TRAILING_PAREN = re.compile(r"\(([^()]*)\)\s*$")
NEEDS_DATA_NOTE = re.compile(r"\s*NEEDS DATA\([^)]*\)")
REQUIREMENT_MARK = re.compile(r"\(\s*R\d{2}")
EXCLUSION_HEADING = re.compile(r"^\s*[-◦*]?\s*제외\s*(?:범위)?\s*:?\s*$")
ACTION = re.compile(r"구축|개발|적용|도입|연계|구현|고도화|확보|자동화|최적화")
GENERIC_NAMES = {"ai"}
NEEDS_DATA = "NEEDS DATA"
SPECIFIC_YEARS = {"1년차", "2년차", "3년차"}


@dataclass(frozen=True)
class Finding:
    code: str
    line: int
    message: str


@dataclass(frozen=True)
class PlanRow:
    id: str
    type: str
    text: str
    org: str
    year: str


def _squash(text: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def _cited_ids(line: str) -> list[str]:
    return [i.strip() for group in CITATION.findall(line) for i in group.split(",")]


def _linked_ids(line: str) -> list[str]:
    in_parens = [i for m in INTERNAL_PAREN.finditer(line) for i in re.findall(ID, m.group())]
    problems = [f"문제{n}" for m in INTERNAL_PAREN.finditer(line) for n in re.findall(r"문제\s?(\d+)", m.group())]
    return list(dict.fromkeys(_cited_ids(line) + in_parens + problems))


def strip_internal_marks(text: str) -> str:
    cleaned = (INTERNAL_PAREN.sub("", CITATION.sub("", line)).rstrip() for line in text.split("\n"))
    return "\n".join(cleaned)


def check_internal_marks(text: str) -> list[Finding]:
    return [
        Finding("7-23", n, "내부 표시(요구 · 근거 · 문제 번호)가 남아 있다")
        for n, line in enumerate(text.split("\n"), 1)
        if CITATION.search(line) or INTERNAL_PAREN.search(line)
    ]


def _number_in(number: str, source: str) -> bool:
    return re.search(rf"(?<![\d.]){re.escape(number)}(?![\d])", source) is not None


def _name_in(name: str, squashed_source: str) -> bool:
    if _squash(name) in squashed_source:
        return True
    parts = [p for p in name.split("/") if p.strip()]
    return len(parts) > 1 and all(_squash(p) in squashed_source for p in parts)


def _missing_terms(line: str, source: str) -> list[str]:
    body = strip_internal_marks(line).replace(NEEDS_DATA, "")
    squashed_source = _squash(source)
    names = [n for n in LATIN_NAME.findall(body) if _squash(n) not in GENERIC_NAMES]
    missing = [n for n in names if not _name_in(n, squashed_source)]
    plain_source = source.replace(",", "")
    numbers = [n.replace(",", "") for n in NUMBER.findall(SEQUENCE_NUMBER.sub("", body))]
    missing += [n for n in numbers if not _number_in(n, plain_source)]
    return list(dict.fromkeys(missing))


def check_citations(text: str, sources: dict[str, str]) -> list[Finding]:
    findings = []
    for n, line in enumerate(text.split("\n"), 1):
        ids = _linked_ids(line)
        if not ids:
            continue
        unknown = [i for i in ids if i not in sources]
        if unknown:
            findings.append(Finding("5-2", n, "없는 근거 번호: " + ", ".join(unknown)))
        missing = _missing_terms(line, " ".join(sources[i] for i in ids if i in sources))
        if missing:
            findings.append(Finding("5-2", n, "근거에 없음: " + ", ".join(missing)))
    return findings


def mark_unsupported(text: str, findings: list[Finding]) -> str:
    lines = text.split("\n")
    for f in findings:
        if f.code == "5-2":
            lines[f.line - 1] = f"{lines[f.line - 1]} {NEEDS_DATA}({f.message})"
    return "\n".join(lines)


def _written_org(line: str, rows: list[PlanRow]) -> str | None:
    found = TRAILING_PAREN.search(NEEDS_DATA_NOTE.sub("", strip_internal_marks(line)))
    if not found:
        return None
    written = found.group(1).strip()
    if any(_squash(written) and _squash(written) in _squash(r.text) for r in rows):
        return None
    return written


def _check_org(n: int, line: str, rows: list[PlanRow]) -> list[Finding]:
    if not any(r.type == "실행" for r in rows):
        return []
    written = _written_org(line, rows)
    expected = {r.org.strip() for r in rows if r.org.strip()}
    if not expected:
        if written is not None and written != NEEDS_DATA:
            return [Finding("7-20", n, f"장부에 수행기관이 없는데 「{written}」로 채웠다")]
        return []
    if written is None:
        return [Finding("7-20", n, "수행기관 표시가 없다")]
    allowed = {_squash(part) for o in expected for part in o.split("+")} | {_squash(NEEDS_DATA)}
    if not {_squash(part) for part in written.split("+")} <= allowed:
        return [Finding("7-20", n, f"수행기관 「{written}」이 장부({', '.join(sorted(expected))})와 다르다")]
    return []


def _check_year(n: int, year: str | None, rows: list[PlanRow]) -> list[Finding]:
    if year is None:
        return []
    ledger_years = {r.year for r in rows}
    if ledger_years & SPECIFIC_YEARS:
        if year not in ledger_years:
            return [Finding("7-20", n, f"{year} 아래에 있으나 장부 연차는 {', '.join(sorted(ledger_years))}")]
        return []
    return [Finding("7-20", n, f"장부에 연차가 없는데 {year} 아래에 두었다")]


def check_plan_lines(text: str, plan: list[PlanRow]) -> list[Finding]:
    by_id = {r.id: r for r in plan}
    findings: list[Finding] = []
    year: str | None = None
    year_indent = 0
    exclusion_indent: int | None = None
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if year is not None and indent <= year_indent:
            year = None
        if exclusion_indent is not None:
            if indent > exclusion_indent:
                continue
            exclusion_indent = None
        if EXCLUSION_HEADING.match(line):
            exclusion_indent = indent
            continue
        heading = YEAR_HEADING.match(line)
        cited = [by_id[i] for i in _cited_ids(line) if i in by_id]
        if heading and not cited:
            year = f"{heading.group(1)}년차"
            year_indent = indent
            continue
        if not cited:
            answers_requirement = REQUIREMENT_MARK.search(line) and not _linked_ids(line)
            if ACTION.search(line) and (_written_org(line, []) or answers_requirement):
                findings.append(Finding("7-19", n, "사업 구상 근거(C-) 없는 실행 줄"))
            continue
        findings += _check_org(n, line, cited)
        findings += _check_year(n, year, cited)
    return findings


def parse_check_table(table: str) -> dict[str, bool]:
    marks: dict[str, bool] = {}
    for row in table.splitlines():
        cells = [c.strip() for c in row.split("|")[1:-1]]
        i = 0
        while i < len(cells):
            cell = cells[i]
            if cell not in ("V", "") and i + 1 < len(cells) and cells[i + 1] in ("V", ""):
                name = re.sub(r"\(.*?\)", "", cell).strip()
                if name and name != "기타":
                    marks[name] = cells[i + 1] == "V"
                i += 2
            else:
                i += 1
    return marks


def check_tech_table(text: str, table: dict[str, bool]) -> list[Finding]:
    unchecked = [name for name, checked in table.items() if not checked]
    return [
        Finding("7-21", n, f"체크표에 표시 안 된 기술을 썼다: {name}")
        for n, line in enumerate(text.split("\n"), 1)
        for name in unchecked
        if name in line
    ]
