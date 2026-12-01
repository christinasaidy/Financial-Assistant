"""New categories from a Standard chat (2026-12-01, D068), without a database: propose_category checks a name and
creates nothing; confirm_category creates only the exact name the previous answer asked about, once. The same rules
against PostgreSQL are in tests/integration/test_standard_category_flow.py."""

import json
from datetime import date

import pytest

from app.application.assistant.dtos import (
    CategoryProposal,
    ToolCall,
    TurnRequest,
    category_proposals,
)
from app.application.assistant.standard_tools import (
    SPECS,
    StandardTools,
    ToolContext,
    ToolOutcome,
)
from app.application.assistant.standard_workflow import StandardWorkflow
from app.domain.assistant import answer as answers
from app.domain.categories.category import Category
from app.domain.categories.errors import CategoryAlreadyExists, InvalidCategory
from tests.application.assistant.test_standard_tools import Untouchable
from tests.fakes import ScriptedChatModel, calls, says

TODAY = date(2026, 12, 1)
PETS = CategoryProposal("Pets")


class FakeCategories:
    """The two CategoryService methods the tools use; the real rules are tested with the category service."""

    def __init__(self, existing: tuple[str, ...] = ("Groceries", "Transport")) -> None:
        self.names = list(existing)
        self.created: list[str] = []

    def check_new(self, user_id: int, name: str) -> str:
        name = " ".join(name.split())
        if not name:
            raise InvalidCategory("The category needs a name")
        if len(name) > 40:
            raise InvalidCategory("A category name can have at most 40 characters")
        if any(name.casefold() == taken.casefold() for taken in self.names):
            raise CategoryAlreadyExists(f"There is already a category called {name}")
        return name

    def create(self, user_id: int, name: str) -> Category:
        self.check_new(user_id, name)
        self.names.append(name)
        self.created.append(name)
        return Category(len(self.names), name, False)


def make_tools(categories: FakeCategories | None = None) -> StandardTools:
    nothing = Untouchable()
    return StandardTools(nothing, nothing, nothing, nothing, nothing, nothing, nothing, categories=categories)


def run(tools, name, args, proposals=()):
    context = ToolContext(TODAY, "make a pets category", category_proposals=tuple(proposals))
    outcome = tools.run(1, ToolCall("toolu_1", name, args), context)
    return outcome, json.loads(outcome.content)


def test_propose_category_checks_the_name_and_creates_nothing():
    categories = FakeCategories()
    outcome, body = run(make_tools(categories), "propose_category", {"name": "  Pets   and  vets "})
    assert not outcome.is_error
    assert body["proposed"] == {"name": "Pets and vets"}  # cleaned as the category rules clean it
    assert outcome.category_proposal == CategoryProposal("Pets and vets")
    assert outcome.record["proposal"] == {"name": "Pets and vets"}
    assert not outcome.category_written and categories.created == []


@pytest.mark.parametrize("name", ["transport", "TRANSPORT ", "Groceries"])
def test_a_name_that_is_already_a_category_cannot_be_proposed(name):
    outcome, body = run(make_tools(FakeCategories()), "propose_category", {"name": name})
    assert outcome.is_error and "There is already a category called" in body["error"]
    assert outcome.category_proposal is None


@pytest.mark.parametrize(("name", "problem"), [("  ", "needs a name"), ("x" * 41, "at most 40 characters")])
def test_an_empty_or_too_long_name_cannot_be_proposed(name, problem):
    outcome, body = run(make_tools(FakeCategories()), "propose_category", {"name": name})
    assert outcome.is_error and problem in body["error"]


def test_confirm_category_creates_exactly_what_was_proposed():
    categories = FakeCategories()
    outcome, body = run(make_tools(categories), "confirm_category", {"name": "Pets"}, [PETS])
    assert not outcome.is_error and outcome.category_written
    assert body == {"created": {"name": "Pets"}}
    assert categories.created == ["Pets"]


@pytest.mark.parametrize("name", ["pets", "Pet", "Pets and vets", "Transport"])
def test_confirm_category_refuses_any_other_name_even_in_other_capitals(name):
    categories = FakeCategories()
    outcome, body = run(make_tools(categories), "confirm_category", {"name": name}, [PETS])
    assert outcome.is_error and "not the name the user was asked to confirm" in body["error"]
    assert "waiting: 'Pets'" in body["error"]
    assert categories.created == []


def test_confirm_category_without_a_proposal_creates_nothing():
    categories = FakeCategories()
    outcome, body = run(make_tools(categories), "confirm_category", {"name": "Pets"})
    assert outcome.is_error and "did not ask the user to confirm a new category" in body["error"]
    assert categories.created == []


def test_a_confirmed_category_is_not_created_a_second_time():
    categories = FakeCategories()
    tools = make_tools(categories)
    assert not run(tools, "confirm_category", {"name": "Pets"}, [PETS])[0].is_error
    outcome, body = run(tools, "confirm_category", {"name": "Pets"}, [PETS])
    assert outcome.is_error and "There is already a category called Pets" in body["error"]
    assert categories.created == ["Pets"]


def test_without_the_service_the_tools_say_creating_is_not_available():
    outcome, body = run(make_tools(), "propose_category", {"name": "Pets"})
    assert outcome.is_error and body == {"error": "Creating a category is not available"}


def test_a_proposal_survives_the_execution_record_and_bad_records_are_dropped():
    record = {"category_proposals": [PETS.to_record(), {"name": ""}, {"name": 5}, "x", {}]}
    assert category_proposals(record) == (PETS,)
    assert category_proposals(None) == () and category_proposals({}) == ()


# --- the workflow around the tools ---


class StubTools:
    specs = SPECS

    def __init__(self, outcome: ToolOutcome) -> None:
        self.outcome = outcome

    def run(self, user_id, call, context):
        return self.outcome


def _proposed() -> ToolOutcome:
    payload = {"proposed": {"name": "Pets"}}
    return ToolOutcome(json.dumps(payload), False, (payload,), (), None, {"name": "propose_category"},
                       category_proposal=PETS)  # fmt: skip


def _workflow(model, outcome: ToolOutcome | None = None) -> StandardWorkflow:
    ticks = iter(range(10_000))
    return StandardWorkflow(model, StubTools(outcome or _proposed()), lambda: TODAY,
                            clock=lambda: next(ticks) * 0.001)  # fmt: skip


def _request(question="make a pets category", **changes) -> TurnRequest:
    return TurnRequest(11, 5, 3, question, (), 0, **changes)


def test_an_answer_asking_to_confirm_a_category_must_show_its_name_and_is_saved_as_waiting():
    model = ScriptedChatModel(calls(("t1", "propose_category", {})), says("Should I create a new category?"),
                              says("Should I create a new category called Pets?"))  # fmt: skip
    answer = _workflow(model).answer(_request())
    assert "without showing its name ('Pets')" in model.requests[2].messages[-1].parts[0].text
    assert answer.content == "Should I create a new category called Pets?"
    assert answer.execution["category_proposals"] == [{"name": "Pets"}]
    assert answer.execution["budget_proposals"] == []


def test_saying_a_category_is_created_after_only_proposing_it_is_not_shown():
    model = ScriptedChatModel(calls(("t1", "propose_category", {})), says("I've created Pets for you."),
                              says("I've created Pets for you."))  # fmt: skip
    answer = _workflow(model).answer(_request())
    assert answer.content == answers.FAILURE
    assert "confirm_category did not succeed" in answer.execution["problem"]
    assert answer.execution["category_proposals"] == []  # an answer never shown asks nothing


def test_a_created_category_may_be_called_created():
    payload = {"created": {"name": "Pets"}}
    done = ToolOutcome(json.dumps(payload), False, (payload,), (), None, {"name": "confirm_category"},
                       category_written=True)  # fmt: skip
    model = ScriptedChatModel(calls(("t1", "confirm_category", {})), says("I've created the category Pets."))
    answer = _workflow(model, done).answer(_request("yes", category_proposals=(PETS,)))
    assert answer.content == "I've created the category Pets."
    assert answer.execution["category_proposals"] == []


def test_the_categories_waiting_for_an_answer_are_in_the_question_context():
    model = ScriptedChatModel(says("Okay."))
    _workflow(model).answer(_request("yes", category_proposals=(PETS,)))
    context = model.requests[0].messages[-1].parts[0].text
    assert context.endswith("[New categories your previous answer asked the user to confirm]\n- new category 'Pets'")
