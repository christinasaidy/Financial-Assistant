from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.receipts.flags import review_flags
from app.domain.receipts.receipt import Receipt, ReceiptLine
from app.domain.receipts.search import SearchHit


@dataclass(frozen=True)
class UploadReceiptRequest:
    content: bytes
    content_type: str | None


@dataclass(frozen=True)
class ReceiptPhoto:
    content: bytes
    content_type: str


@dataclass(frozen=True)
class ConfirmReceiptRequest:
    vendor_name: str | None
    receipt_date: date
    currency: str
    total: Decimal
    primary_category_id: int | None
    lines: Sequence[ReceiptLine] = ()
    # LBP per USD for this receipt. None keeps the rate already saved, or uses today's default.
    lbp_per_usd: Decimal | None = None
    # Manual entry only: a line with no item name is named from its description, in the user's own spelling.
    name_untitled_lines: bool = False
    # Manual entry only: the app's one-time key for this receipt; a second Save with it returns the first (0020).
    request_key: str | None = None


@dataclass(frozen=True)
class ReceiptSearch:
    """What a search found: the newest matches, how many there are in all and what they add up to."""

    query: str
    hits: Sequence[SearchHit]  # newest first, at most MAX_SEARCH_RESULTS
    count: int  # every match, also those not shown
    spent_usd: Decimal  # every match added up in dollars (see `search.total_usd`)
    suggestion: str | None  # with no match: a similar name the user has, to offer


@dataclass(frozen=True)
class ReceiptView:
    """A receipt plus the review flags worked out for it."""

    receipt: Receipt
    flags: list[str]


def to_view(receipt: Receipt, today: date) -> ReceiptView:
    return ReceiptView(receipt=receipt, flags=review_flags(receipt, today))
