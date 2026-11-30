"""Searching the user's confirmed receipts, across every month (the Receipts tab's search, 2026-11-29).

A receipt matches when every word typed is found, ignoring case, in its shop, its category or its items:
- A word found in the shop or the receipt's category narrows the receipts ("spinneys").
- The other words pick the items: an item matches when each of them is in its printed name, its generic name,
  its brand, its kind, one of its search words, its printed text in Latin letters or its own category
  ("labneh", "terea", "rim water", "argile").
- When every word is in the shop or category, the whole receipt matches; otherwise only its matching items do,
  and a receipt with none of them does not match. So "spinneys labneh" is the labneh bought at Spinneys.

What a match adds to the total is the whole receipt for a shop or category match, else its matching items.

When nothing matches, a close spelling the user has (`domain.shared.spelling`: "terea" for "terrea", "argile" from
the printed argileh for "argeele") may be offered, never searched for them.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.domain.receipts.receipt import Receipt, ReceiptLine
from app.domain.shared.currency import Currency
from app.domain.shared.spelling import CLOSE, score

MAX_QUERY_LENGTH = 100
_CENT = Decimal("0.01")


@dataclass(frozen=True)
class SearchHit:
    receipt: Receipt
    lines: tuple[ReceiptLine, ...]  # the matching items; () when the shop or category matched the whole receipt

    @property
    def amount(self) -> Decimal:
        """What this match adds to the total, in the receipt's own currency."""
        if not self.lines:
            return self.receipt.total or Decimal(0)
        return sum((line.line_total for line in self.lines), Decimal(0))


def search_words(query: str) -> tuple[str, ...]:
    """The words typed, lower case, each once, in order."""
    return tuple(dict.fromkeys(query.casefold().split()))


def find(receipts: Sequence[Receipt], words: Sequence[str], category_names: Mapping[int, str]) -> list[SearchHit]:
    """The receipts matching every word, in the order given."""
    if not words:
        return []
    hits = []
    for receipt in receipts:
        around = _text(receipt.vendor_name, category_names.get(receipt.primary_category_id or 0))
        rest = [word for word in words if word not in around]
        if not rest:
            hits.append(SearchHit(receipt, ()))
            continue
        lines = tuple(line for line in receipt.lines if all(word in _line_text(line, category_names) for word in rest))
        if lines:
            hits.append(SearchHit(receipt, lines))
    return hits


def total_usd(hits: Iterable[SearchHit], default_lbp_per_usd: Decimal) -> Decimal:
    """The matches added up in dollars, each pound amount at its receipt's own rate."""
    total = Decimal(0)
    for hit in hits:
        amount = hit.amount
        if hit.receipt.currency is Currency.LBP:
            amount = amount / (hit.receipt.lbp_per_usd or default_lbp_per_usd)
        total += amount
    return total.quantize(_CENT)


def suggestion(query: str, names: Iterable[str]) -> str | None:
    """The user's name most like what they typed, when it is a close spelling: a whole name or one word of it
    (the shorter of two as close)."""
    typed = " ".join(search_words(query))
    best: tuple[float, str] | None = None
    for name in names:
        for candidate in (name, *name.split()):
            key = candidate.casefold()
            if key == typed:
                continue
            value = score(typed, [candidate])
            if value >= CLOSE and (best is None or (value, -len(key)) > (best[0], -len(best[1]))):
                best = (value, candidate)
    return best[1] if best else None


def _text(*parts: str | None) -> str:
    return " ".join(part for part in parts if part).casefold()


def _line_text(line: ReceiptLine, category_names: Mapping[int, str]) -> str:
    category = category_names.get(line.category_id) if line.category_id is not None else None
    return _text(
        line.description, line.normalized_name, line.brand, line.kind, *line.search_words, line.printed_latin, category
    )
