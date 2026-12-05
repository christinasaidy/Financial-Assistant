"""HTTP shapes for receipts. Money and quantities are Decimal, sent as JSON strings to stay exact."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.application.receipts.dtos import (
    ConfirmReceiptRequest,
    ReceiptSearch,
    ReceiptView,
)
from app.domain.merchants.matching import merchant_for
from app.domain.receipts.files import is_photo
from app.domain.receipts.receipt import Receipt, ReceiptLine


class LineIn(BaseModel):
    description: str
    line_total: Decimal
    quantity: Decimal = Decimal(1)
    unit_price: Decimal | None = None
    normalized_name: str | None = None
    size_amount: Decimal | None = None
    size_unit: str | None = None
    category_id: int | None = None
    brand: str | None = None
    kind: str | None = None
    search_words: list[str] = []
    printed_latin: str | None = None


class ConfirmBody(BaseModel):
    vendor_name: str | None = None
    receipt_date: date
    currency: str
    total: Decimal
    primary_category_id: int | None = None
    lines: list[LineIn] = []
    # LBP per USD. Leave it out to keep the saved rate, or to use today's default on a new receipt.
    lbp_per_usd: Decimal | None = None
    # Only used by POST /receipts/manual: name a line that has no item name from its description (see ReceiptService).
    name_untitled_lines: bool = False
    # Only used by POST /receipts/manual: the app's one-time key for this receipt, so a Save sent twice saves it once.
    request_key: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")

    def to_request(self) -> ConfirmReceiptRequest:
        return ConfirmReceiptRequest(
            vendor_name=self.vendor_name,
            receipt_date=self.receipt_date,
            currency=self.currency,
            total=self.total,
            primary_category_id=self.primary_category_id,
            lines=[ReceiptLine(**(line.model_dump() | {"search_words": tuple(line.search_words)})) for line in self.lines],
            lbp_per_usd=self.lbp_per_usd,
            name_untitled_lines=self.name_untitled_lines,
            request_key=self.request_key,
        )


class LineOut(BaseModel):
    id: int | None
    description: str
    line_total: Decimal
    quantity: Decimal
    unit_price: Decimal | None
    normalized_name: str | None
    size_amount: Decimal | None
    size_unit: str | None
    category_id: int | None
    brand: str | None
    kind: str | None
    search_words: list[str]
    printed_latin: str | None


class ReceiptSummaryOut(BaseModel):
    id: int
    status: str
    vendor_name: str | None
    receipt_date: date | None
    currency: str | None
    total: Decimal | None
    primary_category_id: int | None
    lbp_per_usd: Decimal | None
    has_file: bool
    has_photo: bool  # a photo the app can show at GET /receipts/{id}/photo (not a PDF, not typed in by hand)
    created_at: datetime
    merchant: str | None = None  # the catalogue merchant the shop is, for its logo (D078); None keeps the initials

    @classmethod
    def from_receipt(cls, receipt: Receipt) -> "ReceiptSummaryOut":
        return cls(**_summary_fields(receipt))


class ReceiptOut(ReceiptSummaryOut):
    lines: list[LineOut]
    lines_total: Decimal
    flags: list[str]

    @classmethod
    def from_view(cls, view: ReceiptView) -> "ReceiptOut":
        receipt = view.receipt
        return cls(
            **_summary_fields(receipt),
            lines=[LineOut(**vars(line)) for line in receipt.lines],
            lines_total=receipt.lines_total,
            flags=view.flags,
        )


def _summary_fields(receipt: Receipt) -> dict[str, object]:
    return {
        "id": receipt.id,
        "status": receipt.status.value,
        "vendor_name": receipt.vendor_name,
        "receipt_date": receipt.receipt_date,
        "currency": receipt.currency.value if receipt.currency else None,
        "total": receipt.total,
        "primary_category_id": receipt.primary_category_id,
        "lbp_per_usd": receipt.lbp_per_usd,
        "has_file": receipt.file_path is not None,
        "has_photo": is_photo(receipt.file_path),
        "created_at": receipt.created_at,
        "merchant": merchant_for(receipt.vendor_name),
    }


class SearchHitOut(ReceiptSummaryOut):
    item_count: int
    matched_lines: list[LineOut]  # the items that matched; empty when the shop or category matched
    amount: Decimal  # what it adds to the search's total, in the receipt's currency


class ReceiptSearchOut(BaseModel):
    query: str
    count: int  # every match; at most 100 are listed
    spent_usd: Decimal
    suggestion: str | None
    receipts: list[SearchHitOut]

    @classmethod
    def from_search(cls, search: ReceiptSearch) -> "ReceiptSearchOut":
        return cls(
            query=search.query,
            count=search.count,
            spent_usd=search.spent_usd,
            suggestion=search.suggestion,
            receipts=[
                SearchHitOut(
                    **_summary_fields(hit.receipt),
                    item_count=len(hit.receipt.lines),
                    matched_lines=[LineOut(**vars(line)) for line in hit.lines],
                    amount=hit.amount,
                )
                for hit in search.hits
            ],
        )


class PhotoLinkOut(BaseModel):
    """Where the phone loads a receipt's photo from directly: a private link to the cloud copy that expires (D083).
    `url` is null when the photo is not in the cloud: the phone loads GET /receipts/{id}/photo instead."""

    url: str | None
    expires_at: datetime | None
