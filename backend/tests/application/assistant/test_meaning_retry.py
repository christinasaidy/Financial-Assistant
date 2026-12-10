"""The SQL step with the meaning checks (2026-11-25): a reply a check sends back gets the one repair with its reason.
A name the user never mentioned no longer sends the query back (her decision, 2026-12-08): it runs, and the name
comes back for the answer to say. The model and the
database are fakes; nothing is saved or run for real."""

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.application.assistant.assistant_service import APP_WRITER, BRAND_NAMES_LIMIT, AssistantService
from app.application.assistant.dtos import QueryResult
from app.domain.assistant.errors import QueryFailed
from app.domain.assistant.names import KnownName
from app.domain.budgets.budget import Budget
from app.domain.shared.currency import Currency
from app.infrastructure.sql.query_rules import SqlGlotQueryRules
from app.infrastructure.sql.sql_guard import SqlGlotGuard
from tests.fakes import FakeAssistantModel

TODAY = date(2026, 11, 3)
BREAD = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'bread' GROUP BY currency"
RICE = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'rice' GROUP BY currency"
EGGS = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'eggs' GROUP BY currency"


ASKED_LIMITS: list[int] = []


def _brands(limit: int) -> list[KnownName]:
    ASKED_LIMITS.append(limit)
    return [KnownName("terea", 3, date(2026, 11, 2)), KnownName("almarai", 5, date(2026, 10, 1))]


def _spellings(limit: int) -> list[tuple[KnownName, tuple[str, ...]]]:
    return [(KnownName("eggs", 2, date(2026, 11, 20)), ("eggs", "farmfresh"))]  # a search word the table lacks


NAMES = SimpleNamespace(brands=_brands, item_spellings=_spellings)  # the names port: brands, item spellings
# Listed by next payment, as the repository gives them; one entered by hand with no receipt (her Claude Max).
SUBSCRIPTIONS = SimpleNamespace(list_all=lambda: [SimpleNamespace(name=n) for n in ("netflix", "Claude Max", "Anghami")])
CATEGORIES = SimpleNamespace(list_all=lambda: [SimpleNamespace(id=i, name=n) for i, n in ((1, "Groceries"), (2, "Health"),
                                                                                     (3, "Dining"))])
# Groceries since October (it repeats), Dining set only from January: this month (November) has Groceries alone.
BUDGETS = SimpleNamespace(list_up_to=lambda month: [b for b in (
    Budget(1, date(2026, 10, 1), Currency.USD, Decimal("50")), Budget(3, date(2027, 1, 1), Currency.USD, Decimal("30")))
    if b.month <= month])


def unit_of_work(user_id: int):
    work = SimpleNamespace(
        receipts=SimpleNamespace(known_item_names=lambda limit, words: ["rice", "bread", "eggs"]),
        vendors=SimpleNamespace(recent_names=lambda limit: ["Spinneys", "Pharmacie Mazloum", "Pharmacie Nassar"]),
        categories=CATEGORIES,
        budgets=BUDGETS,
        names=NAMES,
        subscriptions=SUBSCRIPTIONS,
    )

    @contextmanager
    def opened():
        yield work

    return opened()


def one_pharmacy(user_id: int):
    work = SimpleNamespace(
        receipts=SimpleNamespace(known_item_names=lambda limit, words: ["rice"]),
        vendors=SimpleNamespace(recent_names=lambda limit: ["Spinneys", "Pharmacie Mazloum"]),
        categories=SimpleNamespace(list_all=lambda: [SimpleNamespace(id=2, name="Health")]),
        budgets=SimpleNamespace(list_up_to=lambda month: []),
        names=NAMES,
        subscriptions=SUBSCRIPTIONS,
    )

    @contextmanager
    def opened():
        yield work

    return opened()


class Runner:
    def __init__(self) -> None:
        self.ran: list[str] = []

    def run(self, user_id: int, sql: str) -> QueryResult:
        if "GROUP BY item_name, category" in sql:  # the user's items and the categories their receipts give them
            return QueryResult(sql, ["item_name", "category", "lines"], [("rice", "Groceries", 4)], False)
        self.ran.append(sql)
        return QueryResult(sql, ["currency", "total_spent"], [("USD", 3)], False)


def test_the_checks_use_the_categories_from_the_receipts():  # rice bought at a restaurant: Dining
    dining = "SELECT currency, SUM(amount) AS total_spent FROM category_spending WHERE category = 'Dining' GROUP BY currency"

    class Receipts(Runner):
        def run(self, user_id: int, sql: str) -> QueryResult:
            if "GROUP BY item_name, category" in sql:
                return QueryResult(sql, ["item_name", "category", "lines"], [("rice", "Dining", 2)], False)
            return super().run(user_id, sql)

    model = FakeAssistantModel(sql=[dining])
    outcome = service(model, Receipts()).run_question(1, "aday sarafet 3al roz?")
    assert outcome.result is not None and len(model.sql_prompts) == 1


def test_a_word_saved_with_the_users_item_names_it():  # the reader's search words (2026-12-02)
    eggs = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'eggs' GROUP BY currency"
    model = FakeAssistantModel(sql=[eggs])
    outcome = service(model, Runner()).run_question(1, "aday sarafet 3al farmfresh?")
    assert outcome.result is not None and len(model.sql_prompts) == 1
    assert service(FakeAssistantModel(), Runner()).item_words(1) == {"eggs": ("eggs", "farmfresh")}


def test_the_categories_of_the_users_items_come_from_their_receipts():
    rows = [("shampoo", "Health", 3), ("shampoo", "Household", 1), ("rice", "Groceries", 2)]

    class Receipts(Runner):
        def run(self, user_id: int, sql: str) -> QueryResult:
            return QueryResult(sql, ["item_name", "category", "lines"], rows, False)

    assert service(FakeAssistantModel(), Receipts()).item_categories(1) == {"shampoo": "Health", "rice": "Groceries"}


def test_without_the_receipts_categories_the_word_table_is_used():
    class Failing(Runner):
        def run(self, user_id: int, sql: str) -> QueryResult:
            raise QueryFailed

    assert service(FakeAssistantModel(), Failing()).item_categories(1) == {}


def service(model: FakeAssistantModel, runner: Runner) -> AssistantService:
    return AssistantService(unit_of_work, SqlGlotGuard(), runner, SqlGlotQueryRules(), model, lambda: TODAY)


def test_a_name_she_never_mentioned_runs_and_comes_back_to_be_named():  # her decision, 2026-12-08
    model, runner = FakeAssistantModel(sql=[BREAD]), Runner()
    outcome = service(model, runner).run_question(1, "aday sarafet 3al zawrate?")
    assert outcome.result is not None and "'bread'" in outcome.result.sql
    assert outcome.unconfirmed == "bread" and len(model.sql_prompts) == 1 and len(runner.ran) == 1


def test_her_own_word_leaves_nothing_to_name():
    model, runner = FakeAssistantModel(sql=[RICE]), Runner()
    outcome = service(model, runner).run_question(1, "aday sarafet 3al roz?")
    assert outcome.result is not None and outcome.unconfirmed is None


def test_when_the_repair_still_does_not_ask_which_pharmacy_the_app_asks():  # the lead's decision, 2026-11-25
    both = ("SELECT currency, SUM(total) AS total_spent FROM receipts WHERE vendor IN ('Pharmacie Mazloum', "
            "'Pharmacie Nassar') GROUP BY currency")  # fmt: skip
    model, runner = FakeAssistantModel(sql=[both, "CLARIFY: aya saydaliye?"]), Runner()
    outcome = service(model, runner).run_question(1, "aday sarafet bel saydaliye?")
    assert outcome.reply is not None
    assert outcome.reply.text == "2ayya saydaliye bel zabt: Pharmacie Mazloum aw Pharmacie Nassar?"
    assert outcome.attempts[-1].model == APP_WRITER and runner.ran == []


def test_with_one_pharmacy_a_question_asked_twice_goes_through():  # the lead's decision, 2026-11-25
    model = FakeAssistantModel(sql=["CLARIFY: aya saydaliye?", "CLARIFY: aya saydaliye bel zabt?"])
    one = AssistantService(one_pharmacy, SqlGlotGuard(), Runner(), SqlGlotQueryRules(), model, lambda: TODAY)
    outcome = one.run_question(1, "aday sarafet bel saydaliye?")
    assert outcome.reply is not None and outcome.reply.text == "aya saydaliye bel zabt?"
    assert "The user has one pharmacy, Pharmacie Mazloum" in model.sql_prompts[1]


def test_a_question_back_is_checked_too():
    model, runner = FakeAssistantModel(sql=["CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?", "CLARIFY: aya wa7de?"]), Runner()
    outcome = service(model, runner).run_question(1, "aday sarafet bel saydaliyet?")
    assert "nothing to ask" in model.sql_prompts[1]
    assert outcome.reply is None


def test_a_missing_column_repair_names_the_view_that_has_it():  # C1, 2026-11-25 ("aya mat3am reht eendo ekher mara")
    wrong = "SELECT receipt_date, vendor FROM receipts WHERE category = 'Dining' ORDER BY receipt_date DESC LIMIT 1"
    right = ("SELECT receipt_date, vendor FROM category_spending WHERE category = 'Dining' ORDER BY receipt_date DESC "
             "LIMIT 1")  # fmt: skip

    class Columns(Runner):
        def run(self, user_id: int, sql: str) -> QueryResult:
            if "FROM receipts" in sql and "category" in sql:
                raise QueryFailed('column "category" does not exist')
            return super().run(user_id, sql)

    model = FakeAssistantModel(sql=[wrong, right])
    outcome = service(model, Columns()).run_question(1, "aya mat3am reht eendo ekher mara")
    assert outcome.result is not None
    assert ("receipts has no category column; category is in category_spending and purchases: query "
            "category_spending instead, keeping every other condition") in model.sql_prompts[1]  # fmt: skip


def test_the_prompt_names_carry_the_users_brands_newest_first_with_the_limit():  # 2026-11-30
    ASKED_LIMITS.clear()
    names = service(FakeAssistantModel(), Runner()).prompt_names(1)
    assert names.brands == ["terea", "almarai"] and ASKED_LIMITS == [BRAND_NAMES_LIMIT] == [100]


def test_the_prompt_names_carry_every_subscription_by_name_even_with_no_receipt():  # 2026-12-10
    assert service(FakeAssistantModel(), Runner()).prompt_names(1).subscriptions == ["Anghami", "Claude Max", "netflix"]


def test_the_subscriptions_reach_the_prompt_the_model_is_sent():
    model = FakeAssistantModel(sql=[RICE])
    service(model, Runner()).run_question(1, "aday sarafet 3al roz?")
    assert 'The user\'s subscriptions: "Anghami", "Claude Max", "netflix"' in model.sql_prompts[0]


def test_the_brands_reach_the_prompt_the_model_is_sent():
    model = FakeAssistantModel(sql=[RICE])
    service(model, Runner()).run_question(1, "aday sarafet 3al roz?")
    assert 'The user\'s brands: "terea", "almarai"' in model.sql_prompts[0]


def test_the_prompt_names_carry_the_categories_budgeted_this_month_only():  # her yes of 2026-12-11
    # Groceries was set in October and repeats; Dining starts in January, after this month (TODAY is in November)
    assert service(FakeAssistantModel(), Runner()).prompt_names(1).budgets == ["Groceries"]


def test_the_budgets_reach_the_prompt_the_model_is_sent():
    model = FakeAssistantModel(sql=[RICE])
    service(model, Runner()).run_question(1, "kif saraft 3al groceries hal shaher?")
    assert "The user's budgets this month: \"Groceries\"" in model.sql_prompts[0]
