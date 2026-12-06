"""The forecast (D088) through the real API and database, with "today" fixed: Monday 14 December 2026, 17 days left."""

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

TODAY = date(2026, 12, 14)


@pytest.fixture
def client_on(engine, tmp_path):
    def _client_on(today: date) -> TestClient:
        container = build_container(
            Settings(), extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path), today=lambda: today
        )
        return TestClient(create_app(container))

    return _client_on


@pytest.fixture
def client(client_on):
    return client_on(TODAY)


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


@pytest.fixture
def alice(sign_in):
    return sign_in()


def add(client, headers, day, total):
    body = {"vendor_name": "Spinneys", "receipt_date": day, "currency": "USD", "total": total,
            "primary_category_id": None, "lines": []}  # fmt: skip
    response = client.post("/receipts/manual", json=body, headers=headers)
    assert response.status_code == 201, response.text


def forecast(client, headers):
    response = client.get("/spending/forecast", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_there_is_no_forecast_in_the_first_month(client, alice):
    assert forecast(client, alice) is None  # no receipt at all
    add(client, alice, "2026-12-03", "150.00")
    assert forecast(client, alice) is None  # receipts only this month: no usual day yet


def test_spent_plus_the_usual_day_for_each_day_left_plus_the_subscription_still_due(client_on, client, alice):
    for day, total in [("2026-09-01", "400.00"), ("2026-10-09", "300.00"), ("2026-11-02", "210.00"),
                       ("2026-12-03", "150.00"), ("2026-12-10", "30.00")]:  # fmt: skip
        add(client, alice, day, total)
    # Netflix paid on 20 November: its receipt is not everyday spending; December's payment is still due.
    netflix = {"name": "Netflix", "amount": "9.99", "currency": "USD", "repeats": "monthly", "next_payment": "2026-11-20",
               "category_id": None, "remind_days": 2, "description": None, "request_key": str(uuid.uuid4())}  # fmt: skip
    made = client_on(date(2026, 11, 20)).post("/subscriptions/paid", json=netflix, headers=alice)
    assert made.status_code == 201, made.text

    result = forecast(client, alice)
    assert result == {
        "month": "2026-12-01",
        "currency": "USD",
        "spent": "180.00",
        "usual_day": "10.00",  # $910 from 1 September to 30 November (91 days), Netflix left out
        "days_left": 17,
        "subscriptions_due": "9.99",
        "due": [{"name": "Netflix", "payment_date": "2026-12-20", "amount": "9.99"}],
        "month_end": "359.99",
        "history_from": "2026-09-01",
        "history_months": 3,
    }

    # Paid on the 20th: it moves from "still due" into spent, and is not counted twice.
    on_the_20th = client_on(date(2026, 12, 20))
    answer = on_the_20th.post(f"/subscriptions/{made.json()['subscription']['id']}/payments",
                              json={"payment_date": "2026-12-20", "answer": "paid"}, headers=alice)  # fmt: skip
    assert answer.status_code == 200, answer.text
    later = forecast(on_the_20th, alice)
    assert (later["spent"], later["subscriptions_due"], later["days_left"]) == ("189.99", "0.00", 11)
    assert later["month_end"] == "299.99"  # 189.99 + 10.00 x 11


def test_another_user_s_receipts_are_not_counted(client, alice, sign_in):
    add(client, alice, "2026-11-02", "300.00")
    bob = sign_in()
    assert forecast(client, bob) is None
