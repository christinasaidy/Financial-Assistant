"""Stable item names and brands through the real API and database (feature/better-item-names, approved by the user
on 2026-10-16). The vision model is a fake, so these tests check what the code does with its answer, never the
model's own choices (those are measured separately with the real API)."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.app import create_app
from app.domain.receipts.extraction import ExtractedLine, ExtractedReceipt
from app.domain.receipts.normalization import MAX_NAME_WORDS
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import user_scoped_connection
from app.infrastructure.database.receipt_repository import SqlReceiptRepository
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_container
from tests.fakes import FakeReceiptExtractor
from tests.integration.accounts import sign_up


@pytest.fixture
def extractor():
    return FakeReceiptExtractor()


@pytest.fixture
def container(engine, extractor, tmp_path):
    settings = Settings()
    return build_container(settings, extractor=extractor, storage=LocalFileStorage(tmp_path))


@pytest.fixture
def client(container):
    return TestClient(create_app(container))


@pytest.fixture
def sign_in(client, engine):
    emails: list[str] = []

    def _sign_in() -> tuple[dict[str, str], int]:
        email = f"{uuid.uuid4()}@test.local"
        emails.append(email)
        result = sign_up(client, email)
        return {"Authorization": f"Bearer {result['access_token']}"}, result["user"]["id"]

    yield _sign_in
    with engine.begin() as conn:
        for email in emails:
            conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def category_id(client, headers, name):
    return next(c["id"] for c in client.get("/categories", headers=headers).json() if c["name"] == name)


def confirm_manually(client, headers, lines, total="10"):
    """A receipt the user typed in and confirmed. `lines` are (normalized_name, category name or None, brand)."""
    body = {
        "receipt_date": "2026-10-10", "currency": "USD", "total": total,
        "lines": [
            {"description": name.upper(), "normalized_name": name, "line_total": "1", "brand": brand,
             "category_id": category_id(client, headers, category) if category else None}
            for name, category, brand in lines
        ],
    }  # fmt: skip
    response = client.post("/receipts/manual", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


_uploads = iter(range(10**6))


def read_by_model(client, headers, extractor, *lines: ExtractedLine) -> dict:
    """Upload a receipt that the fake model reads as `lines`; returns the draft."""
    extractor.result = ExtractedReceipt(vendor_name="Spinneys", receipt_date=date(2026, 10, 15), currency="USD",
                                        total=Decimal(len(lines)), lines=lines)  # fmt: skip
    content = f"receipt-{next(_uploads)}-{uuid.uuid4()}".encode()
    receipt_id = client.post("/receipts", files={"file": ("r", content, "image/jpeg")}, headers=headers).json()["id"]
    draft = client.get(f"/receipts/{receipt_id}", headers=headers).json()
    assert draft["status"] == "needs_review", draft
    return draft


def line(name, category=None, brand=None) -> ExtractedLine:
    # A brand is kept only when it is printed (2026-11-30), so it is printed on the line too.
    printed = " ".join(part.strip() for part in (brand, name or "?") if part).upper()
    return ExtractedLine(description=printed, line_total=Decimal(1), normalized_name=name,
                         category=category, brand=brand)  # fmt: skip


# --- The model is given the user's names, and its name takes the user's spelling ---


def test_the_model_gets_the_users_confirmed_names_most_recent_first(client, sign_in, extractor):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("milk", None, None), ("taanayel low fat milk 1l", None, None)])
    confirm_manually(client, alice, [("olive oil", None, None), ("milk", None, None)])
    read_by_model(client, alice, extractor, line("bread"))  # a draft: its name is not offered
    read_by_model(client, alice, extractor, line("tea"))

    # milk was used again most recently; the 5-word name is not offered; the draft's "bread" is not confirmed.
    assert extractor.known_names == ["milk", "olive oil"]


def test_another_users_names_are_never_offered(client, sign_in, extractor):
    alice, _ = sign_in()
    bob, _ = sign_in()
    confirm_manually(client, alice, [("labneh", None, None)])
    read_by_model(client, bob, extractor, line("tea"))
    assert extractor.known_names == []


@pytest.mark.parametrize(
    ("model_name", "known", "expected"),
    [
        ("Oil  Olive", "olive oil", "olive oil"),
        ("small water", "water", "water"),
        ("water heater", "water", "water heater"),
        ("water", "water heater", "water"),
        ("pizza 2pcs large", None, "pizza"),
    ],
)
def test_the_saved_name_follows_the_approved_examples(client, sign_in, extractor, model_name, known, expected):
    alice, _ = sign_in()
    if known:
        confirm_manually(client, alice, [(known, None, None)])
    draft = read_by_model(client, alice, extractor, line(model_name))
    assert draft["lines"][0]["normalized_name"] == expected


def test_a_name_typed_by_the_user_is_kept_as_typed(client, sign_in):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("olive oil", None, None)])
    receipt = confirm_manually(client, alice, [("Oil  Olive", None, None)])
    assert receipt["lines"][0]["normalized_name"] == "oil olive"  # tidied, not replaced


def post_unnamed_line(client, headers, description):
    """A hand-added receipt whose one line has no item name, as the app sends it."""
    body = {"receipt_date": "2026-10-10", "currency": "USD", "total": "4.5", "name_untitled_lines": True,
            "lines": [{"description": description, "line_total": "4.5"}]}  # fmt: skip
    response = client.post("/receipts/manual", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_a_line_typed_without_a_name_takes_the_users_existing_spelling(client, sign_in):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("ride", None, None)])
    receipt = post_unnamed_line(client, alice, "Ride")
    assert receipt["lines"][0]["description"] == "Ride"  # what she typed stays on the line
    assert receipt["lines"][0]["normalized_name"] == "ride"


def test_a_line_typed_without_a_name_stays_without_one_unless_asked(client, sign_in):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("ride", None, None)])
    body = {"receipt_date": "2026-10-10", "currency": "USD", "total": "4.5", "lines": [{"description": "Ride", "line_total": "4.5"}]}
    response = client.post("/receipts/manual", json=body, headers=alice)
    assert response.json()["lines"][0]["normalized_name"] is None


def test_a_name_typed_by_the_user_is_kept_even_when_untitled_lines_are_named(client, sign_in):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("ride", None, None)])
    body = {"receipt_date": "2026-10-10", "currency": "USD", "total": "4.5", "name_untitled_lines": True,
            "lines": [{"description": "Ride", "normalized_name": "Taxi  Ride", "line_total": "4.5"}]}  # fmt: skip
    assert client.post("/receipts/manual", json=body, headers=alice).json()["lines"][0]["normalized_name"] == "taxi ride"


def test_a_line_typed_without_a_name_matches_the_same_words_in_any_order(client, sign_in):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("olive oil", None, None)])
    assert post_unnamed_line(client, alice, "Oil  Olive")["lines"][0]["normalized_name"] == "olive oil"


def test_a_line_typed_without_a_name_with_no_match_is_just_tidied(client, sign_in):
    alice, _ = sign_in()
    assert post_unnamed_line(client, alice, "  Bolt   Ride ")["lines"][0]["normalized_name"] == "bolt ride"


def test_a_line_typed_without_a_name_never_takes_another_users_spelling(client, sign_in):
    alice, _ = sign_in()
    bob, _ = sign_in()
    confirm_manually(client, alice, [("ride taxi", None, None)])
    assert post_unnamed_line(client, bob, "Taxi Ride")["lines"][0]["normalized_name"] == "taxi ride"


# --- Category memory compares the same words in any order, in the database too ---


def test_category_memory_matches_the_same_words_in_another_order(client, sign_in, extractor):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("olive oil", "Groceries", None)])
    draft = read_by_model(client, alice, extractor, line("oil olive"))
    assert draft["lines"][0]["category_id"] == category_id(client, alice, "Groceries")


def test_category_memory_never_matches_part_of_a_name(client, sign_in, extractor):
    alice, _ = sign_in()
    confirm_manually(client, alice, [("water", "Dining", None)])
    draft = read_by_model(client, alice, extractor, line("water heater", category="Household"))
    assert draft["lines"][0]["category_id"] == category_id(client, alice, "Household")  # the model's suggestion


@pytest.mark.parametrize(
    "words", [("zaatar", "pâté"), ("fig", "éclair"), ("عيران", "لبن"), ("b", "a", "c"), ("oil", "olive", "extra")]
)  # "éclair" sorts before "fig" in the dev database's English collation, after it in Python
def test_the_databases_name_key_sorts_words_exactly_like_python(client, sign_in, extractor, words):
    # Category memory compares keys computed in SQL with keys computed in Python; accents and Arabic must sort the
    # same way in both, or a stored name would never be found again.
    alice, _ = sign_in()
    confirm_manually(client, alice, [(" ".join(words), "Groceries", None)])
    draft = read_by_model(client, alice, extractor, line(" ".join(reversed(words))))
    assert draft["lines"][0]["category_id"] == category_id(client, alice, "Groceries")


# --- Brands ---


def test_a_brand_is_saved_tidied_and_can_be_corrected_or_cleared(client, sign_in, extractor):
    alice, _ = sign_in()
    draft = read_by_model(client, alice, extractor, line("spaghetti", brand=" Barilla "), line("crepe"))
    names_and_brands = [(row["normalized_name"], row["brand"]) for row in draft["lines"]]
    assert names_and_brands == [("spaghetti", "barilla"), ("crepe", None)]

    body = {"receipt_date": "2026-10-15", "currency": "USD", "total": "2", "lines": [
        {"description": "BARILLA SPAGHETTI", "normalized_name": "spaghetti", "line_total": "1", "brand": "De Cecco"},
        {"description": "CREPE", "normalized_name": "crepe", "line_total": "1", "brand": ""},
    ]}  # fmt: skip
    confirmed = client.post(f"/receipts/{draft['id']}/confirm", json=body, headers=alice).json()
    assert [row["brand"] for row in confirmed["lines"]] == ["de cecco", None]  # an empty brand is no brand


def test_a_brand_with_a_nul_character_is_refused(client, sign_in):
    alice, _ = sign_in()
    body = {"receipt_date": "2026-10-15", "currency": "USD", "total": "1",
            "lines": [{"description": "x", "line_total": "1", "brand": "bar\u0000illa"}]}  # fmt: skip
    assert client.post("/receipts/manual", json=body, headers=alice).status_code == 422


def test_the_assistant_can_ask_for_a_brand(container, client, sign_in):
    # The user's question that led to the brand: "Barilla spaghetti five months ago vs now".
    if not Settings().readonly_database_url:
        pytest.skip("READONLY_DATABASE_URL is not set")
    alice, alice_id = sign_in()
    confirm_manually(client, alice, [("spaghetti", None, "barilla"), ("spaghetti", None, "de cecco")])
    result = container.assistant.run_query(
        alice_id, "SELECT item_name, brand FROM purchases WHERE item_name = 'spaghetti' AND brand = 'barilla'"
    )
    assert result.rows == [("spaghetti", "barilla")]


def test_known_item_names_respects_the_limit(engine, client, sign_in):
    alice, alice_id = sign_in()
    confirm_manually(client, alice, [("a", None, None), ("b", None, None), ("c", None, None)])
    with user_scoped_connection(engine, alice_id) as conn:
        assert SqlReceiptRepository(conn).known_item_names(2, MAX_NAME_WORDS) == ["c", "b"]


# --- Third review (2026-10-18), issue 3: the 1-3 word rule is applied before the 200 limit, not after ---


def test_older_short_names_are_offered_even_after_many_newer_long_ones(client, sign_in, extractor):
    # Before the fix the 400 newest names were read and then filtered, so 401 newer 4-word names hid "milk".
    alice, _ = sign_in()
    confirm_manually(client, alice, [("milk", None, None), ("olive oil", None, None)])
    confirm_manually(client, alice, [(f"brand x long name{i}", None, None) for i in range(401)])  # 4 words, newer
    read_by_model(client, alice, extractor, line("tea"))
    assert extractor.known_names == ["olive oil", "milk"]  # most recently used first


def test_at_most_200_names_are_offered_most_recent_first(client, sign_in, extractor):
    alice, _ = sign_in()
    confirm_manually(client, alice, [(f"item{i}", None, None) for i in range(205)])
    read_by_model(client, alice, extractor, line("tea"))
    assert extractor.known_names == [f"item{i}" for i in range(204, 4, -1)]  # the 200 newest of 205


def test_the_database_and_python_agree_on_which_names_are_short_enough(engine, client, sign_in):
    alice, alice_id = sign_in()
    names = ["milk", "olive oil", "extra virgin olive", "extra virgin olive oil", "a b c d e", "pâté de campagne"]
    confirm_manually(client, alice, [(name, None, None) for name in names])
    with user_scoped_connection(engine, alice_id) as conn:
        in_sql = SqlReceiptRepository(conn).known_item_names(10, MAX_NAME_WORDS)
    assert sorted(in_sql) == sorted(name for name in names if len(name.split()) <= MAX_NAME_WORDS)


# --- A Save sent twice saves once (migration 0020) ---


def test_a_save_sent_twice_with_its_key_saves_one_receipt(client, sign_in):
    """A bad connection: the first Save reaches the server, its answer is lost, the user saves again."""
    headers, _ = sign_in()
    body = {"vendor_name": "Uber Eats", "receipt_date": "2026-11-30", "currency": "USD", "total": "14.50",
            "lines": [{"description": "Dinner", "line_total": "14.50"}], "name_untitled_lines": True,
            "request_key": "5f0c3d2e-8a41-4b7e-9c10-2b6f1e9a7d33"}  # fmt: skip
    first = client.post("/receipts/manual", json=body, headers=headers)
    again = client.post("/receipts/manual", json=body, headers=headers)
    assert (first.status_code, again.status_code) == (201, 201), again.text
    assert again.json()["id"] == first.json()["id"]
    assert [item["vendor_name"] for item in client.get("/receipts", headers=headers).json()] == ["Uber Eats"]


def test_a_new_key_or_no_key_is_a_new_receipt_and_keys_are_per_user(client, sign_in):
    (alice, _), (bob, _) = sign_in(), sign_in()
    body = {"vendor_name": "Bolt", "receipt_date": "2026-11-30", "currency": "USD", "total": "4.50",
            "lines": [{"description": "Ride", "line_total": "4.50"}]}  # fmt: skip
    key = {"request_key": "a1b2c3d4-0000-4000-8000-000000000001"}
    assert client.post("/receipts/manual", json=body | key, headers=alice).status_code == 201
    assert client.post("/receipts/manual", json=body, headers=alice).status_code == 201  # no key: a second ride
    assert client.post("/receipts/manual", json=body | {"request_key": "a1b2c3d4-0000-4000-8000-000000000002"},
                       headers=alice).status_code == 201  # fmt: skip
    assert len(client.get("/receipts", headers=alice).json()) == 3
    assert client.post("/receipts/manual", json=body | key, headers=bob).status_code == 201  # Bob's own receipt
    assert len(client.get("/receipts", headers=bob).json()) == 1


def test_a_malformed_key_is_refused(client, sign_in):
    headers, _ = sign_in()
    body = {"vendor_name": "Bolt", "receipt_date": "2026-11-30", "currency": "USD", "total": "4.50",
            "lines": [{"description": "Ride", "line_total": "4.50"}], "request_key": "x; DROP"}  # fmt: skip
    assert client.post("/receipts/manual", json=body, headers=headers).status_code == 422


def test_a_receipt_says_which_catalogue_merchant_it_is_for_its_logo(client, sign_in):
    headers, _ = sign_in()
    for shop in ("SPINNEYS ACHRAFIEH", "Abou Rami"):
        body = {"vendor_name": shop, "receipt_date": "2026-11-30", "currency": "USD", "total": "5.00",
                "lines": [{"description": "Bread", "line_total": "5.00"}]}  # fmt: skip
        assert client.post("/receipts/manual", json=body, headers=headers).status_code == 201
    listed = {item["vendor_name"]: item["merchant"] for item in client.get("/receipts", headers=headers).json()}
    assert listed == {"SPINNEYS ACHRAFIEH": "Spinneys Lebanon", "Abou Rami": None}
