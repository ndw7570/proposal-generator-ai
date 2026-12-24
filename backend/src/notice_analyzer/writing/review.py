from pydantic import BaseModel

from ..evidence.model import CaseCard, ProductCard, mask
from .checks import NEEDS_DATA, Finding, _linked_ids, check_citations, check_internal_marks, check_plan_lines, strip_internal_marks
from .draft import ledger_sources, plan_rows
from .model import LedgerRow, SectionDraft, Toc

NL = "\n"
NO_DRAFT = f"{NEEDS_DATA}(초안 없음)"


class ReviewItem(BaseModel):
    섹션: str
    code: str
    line: int
    message: str


def _section_items(draft: SectionDraft, sources: dict[str, str], ledger: list[LedgerRow]) -> list[ReviewItem]:
    findings = [Finding("7-12", f.line, f.message) for f in check_citations(draft.본문, sources)]
    findings += check_plan_lines(draft.본문, plan_rows(ledger))
    findings += check_internal_marks(strip_internal_marks(draft.본문))
    items = [ReviewItem(섹션=draft.섹션, code=f.code, line=f.line, message=f.message) for f in findings]
    items += [ReviewItem(섹션=draft.섹션, code="7-11", line=n, message="NEEDS DATA 가 남아 있다")
              for n, line in enumerate(draft.본문.split(NL), 1) if NEEDS_DATA in line]
    return sorted(items, key=lambda i: (i.line, i.code))


def review(drafts: list[SectionDraft], toc: Toc, ledger: list[LedgerRow], cards: dict[str, str],
           unconfirmed_cards: list[str]) -> list[ReviewItem]:
    by_section = {d.섹션: d for d in drafts}
    sources = ledger_sources(ledger) | cards
    items: list[ReviewItem] = []
    needs_rows = [r.id for r in ledger if r.상태 == "NEEDS DATA"]
    if needs_rows:
        items.append(ReviewItem(섹션="", code="7-11", line=0, message="장부 NEEDS DATA: " + ", ".join(needs_rows)))
    if unconfirmed_cards:
        items.append(ReviewItem(섹션="", code="7-12", line=0,
                                message=f"확인 필요 카드 {len(unconfirmed_cards)}장: " + ", ".join(unconfirmed_cards)))
    for section in toc.섹션:
        draft = by_section.get(section.번호)
        if draft is None:
            items.append(ReviewItem(섹션=section.번호, code="7-11", line=0, message="초안 없음"))
            continue
        items += _section_items(draft, sources, ledger)
    return items


def _card_row(card: CaseCard | ProductCard) -> str:
    if isinstance(card, CaseCard):
        claim = mask(" ".join(x for x in (card.주장, card.효과수치) if x), card)
    else:
        claim = f"{card.대표이름}: {card.한줄설명}"
    source = mask(card.출처, card) if isinstance(card, CaseCard) else card.출처
    return f"| {card.id} | {claim} | {source} | {card.확인상태} |"


def export_markdown(drafts: list[SectionDraft], toc: Toc, ledger: list[LedgerRow], cards_used: list[CaseCard | ProductCard],
                    사업이름: str, 내보낸시각: str) -> str:
    by_section = {d.섹션: d for d in drafts}
    lines = [f"# {사업이름}", "", f"내보낸 시각: {내보낸시각}", ""]
    cited: list[str] = []
    for section in toc.섹션:
        draft = by_section.get(section.번호)
        lines += [f"## {section.번호}. {section.제목}", ""]
        if draft is None:
            lines += [NO_DRAFT, ""]
            continue
        cited += [i for line in draft.본문.split(NL) for i in _linked_ids(line)]
        lines += [strip_internal_marks(draft.본문), ""]
    cited_set = set(cited)
    rows = [f"| {r.id} | {' '.join(x for x in (r.이름, r.값, r.단위) if x)} | {r.출처} | {r.상태} |"
            for r in ledger if r.id in cited_set]
    rows += [_card_row(c) for c in cards_used if c.id in cited_set]
    lines += ["## 근거 목록", "", "| 번호 | 내용 | 출처 | 확인 상태 |", "|---|---|---|---|", *rows]
    return NL.join(lines) + NL
