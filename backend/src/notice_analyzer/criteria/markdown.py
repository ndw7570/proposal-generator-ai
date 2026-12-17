import re

from .model import Criteria, Gate, Item, Limit, Limits, Requirement, complete_items

SECTION_PREFIXES = {
    "관문": "## 1. 관문",
    "배점": "## 2. 배점",
    "요구": "## 3. 요구 문장",
    "층": "## 5. 항목별 층 기준",
}
EXTRA_GATE_LABEL = "점검 추가"
EXTRA_GATE_CODE = "의무"
ESC_PIPE = chr(92) + "|"
UNESCAPED_PIPE = re.compile("(?<!" + re.escape(chr(92)) + ")" + re.escape("|"))
LIMIT_UNITS = {"분량한도": "쪽", "지원한도": "원", "부담비율": "%", "사업기간": "개월"}


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = next((k for k, p in SECTION_PREFIXES.items() if line.startswith(p)), None)
            if current:
                sections[current] = []
        elif current:
            sections[current].append(line)
    return sections


def split_cells(line: str) -> list[str]:
    body = line.strip()[1:]
    if body.endswith("|") and not body.endswith(ESC_PIPE):
        body = body[:-1]
    return [c.replace(ESC_PIPE, "|").strip() for c in UNESCAPED_PIPE.split(body)]


def tables(lines: list[str]) -> list[list[list[str]]]:
    found, current = [], None
    for line in lines:
        if line.strip().startswith("|"):
            if current is None:
                current = []
                found.append(current)
            current.append(split_cells(line))
        else:
            current = None
    return [[row for row in t if not all(re.fullmatch(r":?-+:?", c) for c in row)] for t in found]


def table_with_header(lines: list[str], first_cells: list[str], section: str) -> list[list[str]]:
    for t in tables(lines):
        if t and t[0][:len(first_cells)] == first_cells:
            return t[1:]
    raise ValueError(f"{section} 에 {' | '.join(first_cells)} 표가 없다")


def header_value(text: str, key: str) -> str:
    match = re.search(rf"^- {key}:\s*(.+)$", text, re.MULTILINE)
    if not match:
        raise ValueError(f"머리에 '- {key}:' 줄이 없다")
    return match.group(1).strip()


def leading_number(cell: str) -> float | None:
    match = re.match(r"\d+(?:\.\d+)?", cell)
    return float(match.group()) if match else None


def item_code(cell: str, where: str) -> str:
    match = re.match(r"S\d", cell)
    if not match:
        raise ValueError(f"{where}: 항목 코드(S1~S9)를 읽지 못했다: {cell!r}")
    return match.group()


def read_gates(lines: list[str]) -> list[Gate]:
    gates = []
    for row in table_with_header(lines, ["#", "관문"], "## 1. 관문"):
        label = row[0]
        code = EXTRA_GATE_CODE if label == EXTRA_GATE_LABEL else label
        gates.append(Gate(코드=code, 문장=row[2], 통과조건=row[3], 출처=row[4]))
    return gates


def read_scores(lines: list[str]) -> dict[str, float | None]:
    scores = {}
    for row in table_with_header(lines, ["항목", "구분"], "## 2. 배점"):
        if not re.match(r"S\d", row[0]):
            continue
        code = item_code(row[0], "## 2. 배점")
        if code in scores:
            raise ValueError(f"## 2. 배점: 항목 코드가 겹친다: {code}")
        scores[code] = leading_number(row[2])
    return scores


def read_requirements(lines: list[str]) -> list[Requirement]:
    reqs = []
    for row in table_with_header(lines, ["번호", "요구 문장"], "## 3. 요구 문장"):
        reqs.append(Requirement(
            번호=row[0], 문장=row[1], 출처=row[2],
            담당=item_code(row[3], f"## 3. 요구 문장 {row[0]}"),
            관문=re.findall(r"G\d", row[4]),
        ))
    return reqs


def read_layers(lines: list[str]) -> dict[str, list[str]]:
    layers = {}
    for row in table_with_header(lines, ["항목"], "## 5. 항목별 층 기준"):
        layers[item_code(row[0], "## 5. 항목별 층 기준")] = row[1:4]
    return layers


def load_criteria_md(text: str, 공고ID: str) -> Criteria:
    sections = split_sections(text)
    missing = [p for k, p in SECTION_PREFIXES.items() if k not in sections]
    if missing:
        raise ValueError("확정본에 절이 없다: " + ", ".join(missing))

    scores = read_scores(sections["배점"])
    layers = read_layers(sections["층"])
    items = complete_items([
        Item(코드=code, 배점=score, **dict(zip(("층1", "층2", "층3"), layers.get(code, []))))
        for code, score in scores.items()
    ])
    confirmed = re.match(r"\d{4}-\d{2}-\d{2}", header_value(text, "확정"))
    if not confirmed:
        raise ValueError("'- 확정:' 줄이 날짜로 시작하지 않는다")

    return Criteria(
        공고ID=공고ID,
        범위=header_value(text, "범위"),
        상태="확정",
        확정일=confirmed.group(),
        관문=read_gates(sections["관문"]),
        항목=items,
        요구=read_requirements(sections["요구"]),
        한도=Limits(**{n: Limit(값=None, 단위=u, 공고에없음=False) for n, u in LIMIT_UNITS.items()}),
    )
