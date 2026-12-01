"""Subscriptions (D065) through the real API and database, with "today" fixed. Monday 30 November 2026 unless a test
says otherwise. Needs migration 0019: on 2026-12-01 it runs only against a throwaway database, never the dev one."""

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

MONDAY = date(2026, 11, 30)


@pytest.fixture
def client_on(engine, tmp_path):
    with engine.connect() as conn:
        if conn.execute(text("SELECT to_regclass('subscriptions')")).scalar() is None:
            pytest.skip("migration 0019 (subscriptions) is not applied to this database")

    def _client_on(today: date) -> TestClient:
        container = build_container(
            Settings(), extractor=FakeReceiptExtractor(), storage=LocalFileStorage(tmp_path), today=lambda: today
        )
        return TestClient(create_app(container))

    return _client_on


@pytest.fixture
def client(client_on):
    return client_on(MONDAY)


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


def category_id(client, headers, name):
    return next(item["id"] for item in client.get("/categories", headers=headers).json() if item["name"] == name)


def add(client, headers, **changes):
    body = {"name": "Netflix", "amount": "9.99", "currency": "USD", "repeats": "monthly",
            "next_payment": "2026-12-02", "category_id": category_id(client, headers, "Subscriptions"),
            "remind_days": 2} | changes  # fmt: skip
    response = client.post("/subscriptions", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def notifications(client, headers, kind=None):
    items = client.get("/notifications", headers=headers).json()["items"]
    return [item for item in items if kind is None or item["kind"] == kind]


def test_subscriptions_start_in_a_category_named_exactly_subscriptions(client, alice):
    names = [item["name"] for item in client.get("/categories", headers=alice).json()]
    assert names.count("Subscriptions") == 1
    listed = client.get("/subscriptions", headers=alice).json()
    assert listed["subscriptions"] == []
    assert listed["category_id"] == category_id(client, alice, "Subscriptions")
    assert listed["lbp_per_usd"]


def test_add_list_change_and_remove(client, alice):
    netflix = add(client, alice)
    assert (netflix["name"], netflix["amount"], netflix["monthly_share"]) == ("Netflix", "9.99", "9.99")
    add(client, alice, name="  Generator   (ishtirak) ", amount="800000", currency="LBP", next_payment="2026-12-01")
    add(client, alice, name="iCloud+", amount="11.88", repeats="yearly", next_payment="2027-03-15", remind_days=None)

    listed = client.get("/subscriptions", headers=alice).json()["subscriptions"]
    assert [item["name"] for item in listed] == ["Generator (ishtirak)", "Netflix", "iCloud+"]  # by next payment
    assert listed[2]["monthly_share"] == "0.99" and listed[2]["remind_days"] is None

    changed = client.put(f"/subscriptions/{netflix['id']}", json={**netflix, "amount": "12.99"}, headers=alice)
    assert changed.status_code == 200 and changed.json()["amount"] == "12.99"
    assert client.delete(f"/subscriptions/{netflix['id']}", headers=alice).status_code == 204
    assert client.delete(f"/subscriptions/{netflix['id']}", headers=alice).status_code == 404
    assert len(client.get("/subscriptions", headers=alice).json()["subscriptions"]) == 2


def test_wrong_values_are_refused(client, alice):
    for body, message in [
        ({"name": " "}, "Give the subscription a name"),
        ({"amount": "0"}, "greater than zero"),
        ({"currency": "LBP", "amount": "800000.50"}, "whole numbers"),
        ({"category_id": 999999999}, "Unknown category"),
    ]:
        response = client.post("/subscriptions", json={"name": "Netflix", "amount": "9.99", "next_payment": "2026-12-02",
                                                       **body}, headers=alice)  # fmt: skip
        assert (response.status_code, message in response.json()["detail"]) == (422, True), response.text
    assert client.post("/subscriptions", json={"name": "x", "amount": "1", "next_payment": "2026-12-02",
                                               "remind_days": 5}, headers=alice).status_code == 422  # fmt: skip


def test_the_reminder_arrives_once_two_days_before(client, alice):
    add(client, alice)
    for _ in range(3):  # however often the app asks
        due = notifications(client, alice, "subscription_due")
    assert [(item["title"], item["body"]) for item in due] == [
        ("Your Netflix is due in 2 days", "$9.99 on Wednesday, 2 December.")
    ]
    assert due[0]["data"]["payment_date"] == "2026-12-02" and due[0]["read"] is False
    assert client.get("/notifications/unread-count", headers=alice).json()["unread_count"] == 1


def test_no_reminder_when_switched_off_or_too_early(client, alice):
    add(client, alice, remind_days=None)
    add(client, alice, name="Gym", amount="35", next_payment="2026-12-20")
    assert notifications(client, alice) == []


def test_yes_on_the_day_saves_the_payment_as_a_receipt_and_moves_to_next_month(client_on, client, alice):
    netflix = add(client, alice)
    wednesday = client_on(date(2026, 12, 2))
    question = notifications(wednesday, alice, "subscription_renewal")
    assert [item["title"] for item in question] == ["Did Netflix renew today?"]
    assert question[0]["data"] == {"subscription_id": netflix["id"], "payment_date": "2026-12-02", "amount": "9.99",
                                   "currency": "USD"}  # fmt: skip

    answer = wednesday.post(f"/subscriptions/{netflix['id']}/payments",
                            json={"payment_date": "2026-12-02", "answer": "paid"}, headers=alice)  # fmt: skip
    assert answer.status_code == 200, answer.text
    receipt = wednesday.get(f"/receipts/{answer.json()['receipt_id']}", headers=alice).json()
    assert (receipt["vendor_name"], receipt["receipt_date"], receipt["currency"], receipt["total"], receipt["status"]) == (
        "Netflix", "2026-12-02", "USD", "9.99", "confirmed")  # fmt: skip
    assert receipt["primary_category_id"] == category_id(client, alice, "Subscriptions")
    assert [(line["description"], line["normalized_name"]) for line in receipt["lines"]] == [("Netflix", "netflix")]

    assert wednesday.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-01-02"
    answered = notifications(wednesday, alice, "subscription_renewal")[0]
    assert (answered["data"]["answer"], answered["read"]) == ("paid", True)
    again = wednesday.post(f"/subscriptions/{netflix['id']}/payments",
                           json={"payment_date": "2026-12-02", "answer": "paid"}, headers=alice)  # fmt: skip
    assert again.status_code == 409
    assert len(wednesday.get("/receipts", headers=alice).json()) == 1  # still one payment


def test_a_payment_takes_the_item_name_the_user_already_has(client_on, client, alice):
    scanned = {"vendor_name": "Anghami", "receipt_date": "2026-11-02", "currency": "USD", "total": "4.99",
               "lines": [{"description": "ANGHAMI PLUS MONTHLY", "normalized_name": "anghami plus", "line_total": "4.99"}]}  # fmt: skip
    assert client.post("/receipts/manual", json=scanned, headers=alice).status_code == 201
    anghami = add(client, alice, name="Plus Anghami", amount="4.99")
    wednesday = client_on(date(2026, 12, 2))
    receipt_id = wednesday.post(f"/subscriptions/{anghami['id']}/payments",
                                json={"payment_date": "2026-12-02", "answer": "paid"}, headers=alice).json()["receipt_id"]  # fmt: skip
    lines = wednesday.get(f"/receipts/{receipt_id}", headers=alice).json()["lines"]
    assert [(line["description"], line["normalized_name"]) for line in lines] == [("Plus Anghami", "anghami plus")]


def test_reading_everything_leaves_an_unanswered_question_unread(client_on, client, alice):
    netflix = add(client, alice)
    wednesday = client_on(date(2026, 12, 2))
    assert len(notifications(wednesday, alice)) == 2  # the reminder from Monday and today's question
    assert wednesday.post("/notifications/read-all", headers=alice).status_code == 204
    assert wednesday.get("/notifications/unread-count", headers=alice).json()["unread_count"] == 1
    wednesday.post(f"/subscriptions/{netflix['id']}/payments", json={"payment_date": "2026-12-02", "answer": "skipped"},
                   headers=alice)  # fmt: skip
    assert wednesday.get("/notifications/unread-count", headers=alice).json()["unread_count"] == 0


def test_not_this_time_saves_nothing_and_moves_on(client_on, client, alice):
    netflix = add(client, alice)
    wednesday = client_on(date(2026, 12, 2))
    answer = wednesday.post(f"/subscriptions/{netflix['id']}/payments",
                            json={"payment_date": "2026-12-02", "answer": "skipped"}, headers=alice)  # fmt: skip
    assert answer.json() == {"receipt_id": None}
    assert wednesday.get("/receipts", headers=alice).json() == []
    assert wednesday.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-01-02"


def test_a_changed_price_is_saved_as_paid(client_on, client, alice):
    generator = add(client, alice, name="Generator (ishtirak)", amount="800000", currency="LBP",
                    next_payment="2026-12-01")  # fmt: skip
    tuesday = client_on(date(2026, 12, 1))
    receipt_id = tuesday.post(f"/subscriptions/{generator['id']}/payments",
                              json={"payment_date": "2026-12-01", "answer": "paid", "amount": "850000"},
                              headers=alice).json()["receipt_id"]  # fmt: skip
    receipt = tuesday.get(f"/receipts/{receipt_id}", headers=alice).json()
    assert (receipt["currency"], receipt["total"]) == ("LBP", "850000.00")
    assert tuesday.get("/subscriptions", headers=alice).json()["subscriptions"][0]["amount"] == "800000.00"


def test_a_missed_payment_moves_on_and_can_still_be_answered(client_on, client, alice):
    netflix = add(client, alice)
    later = client_on(date(2026, 12, 10))
    assert later.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-01-02"
    question = notifications(later, alice, "subscription_renewal")
    assert [(item["title"], item["data"]["payment_date"]) for item in question] == [("Did Netflix renew?", "2026-12-02")]
    paid = later.post(f"/subscriptions/{netflix['id']}/payments",
                      json={"payment_date": "2026-12-02", "answer": "paid"}, headers=alice)  # fmt: skip
    assert paid.status_code == 200
    assert later.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-01-02"


def test_only_a_payment_date_that_has_come_can_be_answered(client, alice):
    netflix = add(client, alice)
    for day, message in [("2026-12-02", "not come yet"), ("2026-11-15", "not due on that date")]:
        response = client.post(f"/subscriptions/{netflix['id']}/payments", json={"payment_date": day, "answer": "paid"},
                               headers=alice)  # fmt: skip
        assert response.status_code == 422 and message in response.json()["detail"], response.text


def test_the_31st_comes_back_after_a_short_month(client_on, sign_in):
    january = client_on(date(2027, 1, 31))
    alice = sign_in()
    rent = add(january, alice, name="Storage unit", amount="40", next_payment="2027-01-31")
    january.post(f"/subscriptions/{rent['id']}/payments", json={"payment_date": "2027-01-31", "answer": "paid"},
                 headers=alice)  # fmt: skip
    assert january.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-02-28"
    february = client_on(date(2027, 2, 28))
    february.post(f"/subscriptions/{rent['id']}/payments", json={"payment_date": "2027-02-28", "answer": "skipped"},
                  headers=alice)  # fmt: skip
    assert february.get("/subscriptions", headers=alice).json()["subscriptions"][0]["next_payment"] == "2027-03-31"


def test_users_cannot_reach_each_others_subscriptions(client_on, client, alice, sign_in):
    netflix = add(client, alice)
    bob = sign_in()
    assert client.get("/subscriptions", headers=bob).json()["subscriptions"] == []
    assert client.put(f"/subscriptions/{netflix['id']}", json={**netflix, "amount": "1"}, headers=bob).status_code == 404
    assert client.delete(f"/subscriptions/{netflix['id']}", headers=bob).status_code == 404
    wednesday = client_on(date(2026, 12, 2))
    answer = wednesday.post(f"/subscriptions/{netflix['id']}/payments",
                            json={"payment_date": "2026-12-02", "answer": "paid"}, headers=bob)  # fmt: skip
    assert answer.status_code == 404
    assert notifications(client, bob) == []
    assert client.get("/subscriptions").status_code == 401


def test_removing_a_subscription_keeps_its_saved_payments(client_on, client, alice):
    netflix = add(client, alice)
    wednesday = client_on(date(2026, 12, 2))
    wednesday.post(f"/subscriptions/{netflix['id']}/payments", json={"payment_date": "2026-12-02", "answer": "paid"},
                   headers=alice)  # fmt: skip
    assert wednesday.delete(f"/subscriptions/{netflix['id']}", headers=alice).status_code == 204
    assert [item["vendor_name"] for item in wednesday.get("/receipts", headers=alice).json()] == ["Netflix"]


# --- Something paid that repeats, added by hand (D072) ---


def paid(client, headers, key="7c1d0e2f-3a4b-4c5d-8e6f-0a1b2c3d4e5f", **changes):
    body = {"name": "Uber One", "amount": "4.99", "currency": "USD", "repeats": "monthly",
            "next_payment": "2026-11-30", "category_id": category_id(client, headers, "Subscriptions"),
            "remind_days": 2, "description": "Membership", "request_key": key} | changes  # fmt: skip
    return client.post("/subscriptions/paid", json=body, headers=headers)


def test_a_repeating_payment_added_by_hand_is_a_receipt_and_a_subscription(client, alice):
    response = paid(client, alice)
    assert response.status_code == 201, response.text
    made = response.json()
    assert (made["subscription"]["name"], made["subscription"]["next_payment"]) == ("Uber One", "2026-12-30")
    receipt = client.get(f"/receipts/{made['receipt_id']}", headers=alice).json()
    assert (receipt["vendor_name"], receipt["receipt_date"], receipt["total"], receipt["status"]) == (
        "Uber One", "2026-11-30", "4.99", "confirmed")  # fmt: skip
    assert [line["description"] for line in receipt["lines"]] == ["Membership"]
    listed = client.get("/subscriptions", headers=alice).json()["subscriptions"]
    assert [item["name"] for item in listed] == ["Uber One"]
    assert notifications(client, alice, "subscription_renewal") == []  # today's payment is answered already


def test_a_repeating_payment_sent_twice_makes_one_of_each(client, alice):
    first = paid(client, alice).json()
    again = paid(client, alice)
    assert again.status_code == 201, again.text
    assert (again.json()["receipt_id"], again.json()["subscription"]["id"]) == (first["receipt_id"], first["subscription"]["id"])
    assert len(client.get("/receipts", headers=alice).json()) == 1
    assert len(client.get("/subscriptions", headers=alice).json()["subscriptions"]) == 1


def test_a_repeating_payment_cannot_be_in_the_future(client, alice):
    response = paid(client, alice, next_payment="2026-12-05")
    assert response.status_code == 422 and "day it is paid" in response.json()["detail"]
    assert client.get("/receipts", headers=alice).json() == []


def test_a_subscription_comes_with_its_category_and_answered_payments_newest_first(client_on, client, alice, sign_in):
    netflix = add(client, alice, next_payment="2026-11-02")  # its first payment is past: it is asked about
    client.post(f"/subscriptions/{netflix['id']}/payments", json={"payment_date": "2026-11-02", "answer": "paid",
                                                                   "amount": "10.99"}, headers=alice)  # fmt: skip
    january = client_on(date(2027, 1, 3))
    january.post(f"/subscriptions/{netflix['id']}/payments", json={"payment_date": "2026-12-02", "answer": "skipped"},
                 headers=alice)  # fmt: skip
    detail = january.get(f"/subscriptions/{netflix['id']}", headers=alice)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert (body["subscription"]["name"], body["category_name"], body["subscription"]["next_payment"]) == (
        "Netflix", "Subscriptions", "2027-02-02")  # fmt: skip  (2 January has passed)
    assert [(p["payment_date"], p["answer"], p["amount"], p["currency"]) for p in body["payments"]] == [
        ("2026-12-02", "skipped", None, None),
        ("2026-11-02", "paid", "10.99", "USD"),  # the price it was paid at, not today's
    ]
    assert body["payments"][1]["receipt_id"] is not None
    bob = sign_in()
    assert january.get(f"/subscriptions/{netflix['id']}", headers=bob).status_code == 404
