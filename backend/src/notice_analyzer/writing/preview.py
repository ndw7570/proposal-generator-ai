from dataclasses import dataclass

from ..criteria.model import Criteria
from .checks import NEEDS_DATA, _linked_ids
from .draft import write_section
from .model import LedgerRow, PreviewSection, Section


@dataclass(frozen=True)
class CardPick:
    sources: dict[str, str]
    recommended: int


def preview_section(model, section: Section, criteria: Criteria, ledger: list[LedgerRow], cards: CardPick,
                    toc_saved: bool) -> PreviewSection:
    draft = write_section(model, section, criteria, ledger, cards.sources, "")
    status = {r.id: r.상태 for r in ledger}
    cited = {i for line in draft.본문.split("\n") for i in _linked_ids(line)}
    unconfirmed = sum(1 for i in cited if i in status and status[i] != "확인됨")
    defaults = cards.recommended + (0 if toc_saved else 1) + (0 if criteria.상태 == "확정" else 1)
    return PreviewSection(섹션=section.번호, 제목=section.제목, 본문=draft.본문, NEEDS_DATA=draft.본문.count(NEEDS_DATA),
                          미확인값=unconfirmed, AI기본값=defaults)
