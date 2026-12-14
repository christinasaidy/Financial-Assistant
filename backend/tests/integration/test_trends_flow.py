"""The Trends page (D097) through the real API and database, with "today" fixed: Monday 14 December 2026."""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.app import create_app
from app.infrastructure.config import Settings
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import FakeReceiptExtractor
from tests.integration.accounts import sign_up


@pytest.fixture
def client(engine, tmp_path):
    container = build_container(
        Settings(), extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path), today=lambda: date(2026, 12, 14)
    )
    return TestClient(create_app(container))


@pytest.fixture
def sign_in(client, engine):
    emails: list[str] = []

    def _sign_in() -> dict[str, str]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        return {"Authorization": f"Bearer {sign_up(client, email)['access_token']}"}

    yield _sign_in
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def add(client, headers, day, total, item=None, currency="USD", rate=None, shop="Happy"):
    lines = [{"description": item.upper(), "line_total": total, "normalized_name": item}] if item else []
    body = {"vendor_name": shop, "receipt_date": day, "currency": currency, "total": total,
            "primary_category_id": None, "lines": lines, "lbp_per_usd": rate}  # fmt: skip
    response = client.post("/receipts/manual", json=body, headers=headers)
    assert response.status_code == 201, response.text


def test_trends_needs_a_signed_in_user(client):
    assert client.get("/spending/trends").status_code == 401


def test_a_new_user_has_six_empty_months(client, sign_in):
    result = client.get("/spending/trends", headers=sign_in())
    assert result.status_code == 200, result.text
    body = result.json()
    assert [(m["year"], m["month"], m["total_usd"], m["lbp_share"]) for m in body["months"]] == [
        (2026, month, "0.00", None) for month in range(7, 13)
    ]
    assert body["average_usd"] is None and body["price_rises"] == []


def test_the_page_in_one_response(client, sign_in):
    alice = sign_in()
    add(client, alice, "2026-09-10", "100.00", item="ice cream")
    add(client, alice, "2026-11-04", "8950000", currency="LBP", rate="89500")  # $100, paid in lira
    add(client, alice, "2026-12-03", "300.00", item="ice cream")
    add(client, alice, "2026-06-20", "500.00")  # before the window
    body = client.get("/spending/trends", headers=alice).json()
    assert [m["total_usd"] for m in body["months"]] == ["0.00", "0.00", "100.00", "0.00", "100.00", "300.00"]
    assert [m["lbp_share"] for m in body["months"]] == [None, None, "0.0000", None, "1.0000", "0.0000"]
    assert body["average_usd"] == "100.00"  # September and November; December is partial
    assert body["price_rises"] == [{
        "item_name": "Ice cream", "shop_name": "Happy", "was_usd": "100.00", "now_usd": "300.00",
        "percent": 200, "first_date": "2026-09-10", "last_date": "2026-12-03",
    }]  # fmt: skip


def test_another_user_s_receipts_are_not_counted(client, sign_in):
    add(client, (alice := sign_in()), "2026-12-03", "50.00")
    assert client.get("/spending/trends", headers=sign_in()).json()["months"][-1]["total_usd"] == "0.00"
    assert client.get("/spending/trends", headers=alice).json()["months"][-1]["total_usd"] == "50.00"
