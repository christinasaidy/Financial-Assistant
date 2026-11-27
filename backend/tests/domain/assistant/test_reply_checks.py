"""The checks on the assistant's own text (C1, 2026-11-25), on her fine-tune 5 chat (reports/ft5_chat_review.md) and the
pod run's questions back. Do not change an expected value to make a test pass."""

import json

import pytest

from app.domain.assistant import reply_checks as rc
from app.domain.assistant.prompt import Exchange
from app.infrastructure.sql.query_rules import REPLY_FORMS_FILE

FORMS = rc.ReplyForms.from_dict(json.loads(REPLY_FORMS_FILE.read_text(encoding="utf-8")))


@pytest.mark.parametrize("line, neutral", [
    ("CLARIFY: azdak Pharmacie Mazloum aw Pharmacie Nassar?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?"),
    ("CLARIFY: ma la2ayt fatoura mn Spinneys, 2asdak Bou Khalil?",
     "CLARIFY: ma la2ayt fatoura mn Spinneys, ya3ne Bou Khalil?"),
    ("CLARIFY: azdak akel barra aw ghrad el supermarket?", "CLARIFY: akel barra aw ghrad el supermarket?"),  # item 45
    ("REPLY: Marhaba! fiye se3dak b shi?", "REPLY: Marhaba! fi shi fiye se3ed fi?"),
])  # fmt: skip
def test_a_known_masculine_line_becomes_her_neutral_form(line, neutral):
    assert rc.neutral_form(line, FORMS) == neutral


@pytest.mark.parametrize("text, words", [
    ("Ma3ley! Badak sheflak 3a shu sarafet aktar shi?", ["badak", "sheflak"]),  # item 14
    ("Meshe el 7al, w enta? Badak tshuf adesh sarafet?", ["enta", "badak"]),  # item 15
    ("Sorry, ma betzakkar el chats el adime. Bas fiye shuflak fawatirak.", ["shuflak", "fawatirak"]),  # item 29
])  # fmt: skip
def test_masculine_words_are_found(text, words):
    assert rc.masculine_words(text, FORMS) == words


@pytest.mark.parametrize("text", ["Walaw", "shu el ma2soud bel zabt?", "Yala maaley, ntebhe tene mara.",
                                  "Mnih, merci! fi shi fiye se3ed fi?", "Kel shi tamam"])
def test_neutral_and_womans_text_is_left_alone(text):
    assert rc.masculine_words(text, FORMS) == []


def test_a_reply_the_same_as_an_earlier_one_repeats():  # items 30-35
    earlier = [Exchange("btetzakar shu hkina mn 5 jme3", "REPLY: Sorry, ma betzakkar el chats el adime."),
               Exchange("aday sarafet?", "SELECT 1")]
    assert rc.repeats("sorry, ma betzakkar el chats el adime!", earlier)
    assert not rc.repeats("Hahaha, ma fiye ghanne!", earlier)
    assert not rc.repeats("SELECT 1", earlier)  # only replies count


# --- a reply that says it did something the assistant cannot do (2026-11-26) ---


@pytest.mark.parametrize("text, words", [
    ("Tamam, zedta la fwatirak!", ["zedta"]),
    ("Done! I've added your receipt.", ["added"]),
    ("Ok, sajalta.", ["sajalta"]),
    ("7atayta, shu kamen?", ["7atayta"]),
    ("Your receipt was scanned and saved.", ["scanned", "saved"]),
    ("ma7ayta.", ["ma7ayta"]),
])  # fmt: skip
def test_a_reply_claiming_an_action_is_found(text, words):
    assert rc.claimed_actions(text) == words


@pytest.mark.parametrize("text", ["hahaha, fi shi tene fie se3ed fi?", "Sorry, ma fiye zid fwatir. Bas fiye shuf el fwatir.",
                                  "Hi! I can look things up in your receipts.", "ahla w sahla!"])  # fmt: skip
def test_a_reply_claiming_nothing_is_left_alone(text):
    assert rc.claimed_actions(text) == []


def test_a_question_back_may_say_recorded():  # training: "sajalto bi esem tene?" = did you record it under another name
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules

    text = "Ma la2ayt ajar, sajalto bi esem tene?"
    assert SqlGlotQueryRules().check_reply("clarify", text, "adesh dafa3et ajar?", ()) == text


# --- the user's gender from sign-up (2026-11-27) ---


@pytest.mark.parametrize("line, woman", [
    ("CLARIFY: azdak Pharmacie Mazloum aw Pharmacie Nassar?", "CLARIFY: azdik Pharmacie Mazloum aw Pharmacie Nassar?"),
    ("REPLY: hahaha, fie se3dak b shi tene?", "REPLY: hahaha, fie se3dik b shi tene?"),
])  # fmt: skip
def test_a_known_masculine_line_becomes_her_womans_form(line, woman):
    assert rc.woman_form(line, FORMS) == woman


def test_the_reply_check_follows_the_users_gender():
    from app.domain.assistant.checks import AppAsks
    from app.domain.assistant.prompt import Gender
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules

    rules, asked = SqlGlotQueryRules(), "aday sarafet bel saydaliye?"
    line = "azdak Pharmacie Mazloum aw Pharmacie Nassar?"
    assert rules.check_reply("clarify", line, asked, (), Gender.MAN) == line  # right for a man
    assert rules.check_reply("clarify", line, asked, (), Gender.WOMAN) == "azdik Pharmacie Mazloum aw Pharmacie Nassar?"
    assert rules.check_reply("clarify", line, asked, (), Gender.NOT_GIVEN) == "Pharmacie Mazloum aw Pharmacie Nassar?"
    unknown = "badak tshuf adesh sarafet bel saydaliye?"  # masculine, in none of her lines
    assert rules.check_reply("clarify", unknown, asked, (), Gender.MAN) == unknown
    for gender in (Gender.WOMAN, Gender.NOT_GIVEN):
        with pytest.raises(AppAsks):
            rules.check_reply("clarify", unknown, asked, (), gender)
