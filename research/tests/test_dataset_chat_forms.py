"""The chats' spellings, short forms and months in the mix (research/dataset/chat_forms.py), and the forms she ruled
wrong: none may be anywhere in the training data."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from research.dataset import chat_forms as forms

NAMES = ("Kel Shi Market", "Taba3 Shop", "Hibou", "Spinneys", "laban")
DATA = Path(__file__).resolve().parents[1] / "dataset" / "data"
PACK = Path(__file__).resolve().parents[2] / "backend" / "app" / "assistant_assets" / "arabizi" / "forms.json"


def variants(question: str, count: int = 400) -> list[str]:
    """The question as many different rows would spell it (the pick reads the whole text, so a mark is added)."""
    return [forms.chat_spellings(forms.month_spread(f"{question} #{n}"), NAMES).rsplit(" #", 1)[0] for n in range(count)]


def test_a_name_is_never_respelled():
    for text in variants("kel shi sarafto, ma fi fatoura mn Kel Shi Market w taba3 shu 3and Taba3 Shop?"):
        assert "Kel Shi Market" in text and "Taba3 Shop" in text


def test_at_most_two_words_change_and_the_pick_is_stable():
    question = "hala2 badi a3ref kif tole3 masroufe 3and Spinneys mbereh w kamen lezem a3ref wen"
    for text in variants(question, 200):
        assert sum(a != b for a, b in zip(text.split(), question.split())) <= forms.MOST_SWAPS
    assert forms.chat_spellings(question, NAMES) == forms.chat_spellings(question, NAMES)


def test_the_chats_spellings_are_used_but_stay_the_smaller_part():
    seen = Counter(word.strip(",?") for text in variants("kif tole3 masroufe mbereh, wen?") for word in text.split())
    for new, old in (("keef", "kif"), ("toli3", "tole3"), ("mberih", "mbereh"), ("mbrh", "mbereh"), ("wein", "wen")):
        assert seen[new] > 0, new
        assert seen[new] < seen[old], (new, old)  # her rule: no new form becomes the default


def test_months_come_in_english_short_and_her_arabic_spellings():
    seen = Counter(re.sub(r"aday sarafet bi | 3and Spinneys\?", "", text) for text in variants("aday sarafet bi teshreen el awal 3and Spinneys?", 600))
    english, short = seen["october"] + seen["October"], seen["oct"]
    arabic = sum(n for form, n in seen.items() if form not in ("october", "October", "oct"))
    assert english and short and seen["October"] and {"tishreen el awal", "teshrin el awal", "techrin el awal"} <= set(seen)
    assert 0.27 < english / 600 < 0.43 and 0.13 < short / 600 < 0.27 and 0.35 < arabic / 600 < 0.55
    assert max(n for form, n in seen.items() if "awal" in form) / 600 < 0.15  # no one Arabic spelling leads


def test_a_month_named_alone_keeps_an_arabic_name_and_may_has_no_english_one():
    for text in variants("bi teshreen adde tole3 masroufe?", 200):
        assert not re.search(r"oct|nov", text, re.IGNORECASE)
    for text in variants("aday sarafet bi ayyar?", 200):
        assert not re.search(r"\bmay\b", text, re.IGNORECASE)
    assert any("aug" in text.lower() for text in variants("aday sarafet bi ab?", 200))
    assert all("ab" in text for text in variants("ab w emme re7na 3al supermarket", 50))  # "ab" (father) with no "bi"


def test_a_spelling_the_old_data_already_had_is_spread_like_the_others():
    """ "nisen" was in the stored questions before the spread: left alone, it stayed the most common April."""
    seen = Counter(text.split()[3].strip("?") for text in variants("aday sarafet bi nisen?", 600))
    assert seen["april"] and seen["apr"] and seen["nisan"] and seen["nissan"]
    assert seen["nisen"] / 600 < 0.25


def test_english_is_sometimes_texted_and_a_name_never_is():
    """Her point (2026-11-29): people write "u" and "r". About 15 in 100, the three words together, never a name."""
    questions = [f"Are you sure about your total at You Shop #{n}?" for n in range(400)]
    written = [forms.texted(question, ("You Shop",)) for question in questions]
    changed = [new for new, old in zip(written, questions) if new != old]
    assert 0.08 < len(changed) / 400 < 0.23
    assert all(text.startswith("R u sure about ur total at You Shop") for text in changed)
    assert forms.texted(questions[0], ("You Shop",)) == forms.texted(questions[0], ("You Shop",))


def test_letters_as_numbers_and_the_french_ch_are_one_habit_a_question_and_spare_names_and_english():
    """ "5" for kh and "8" for gh, or "ch" for sh: a small share, the whole question, never a name or English."""
    questions = [f"shu el ghrad li jebta mn Khoury Home w adesh ha2 el khebez hal shaher, mish ghale? #{n}" for n in range(600)]
    written = [forms.numbered(question, ("Khoury Home",)).rsplit(" #", 1)[0] for question in questions]
    numbers = [text for text in written if "8rad" in text]
    french = [text for text in written if "chaher" in text]
    assert 0.01 < len(numbers) / 600 < 0.08 and 0.01 < len(french) / 600 < 0.07
    assert all("5ebez" in text and "8ale" in text and "shu" in text for text in numbers)
    assert all("adech" in text and "mich" in text and "khebez" in text for text in french)
    assert all("Khoury Home" in text for text in written)
    for n in range(300):
        text = forms.numbered(f"is the yoghurt enough for tonight w el khebez? #{n}")
        assert "yoghurt" in text and "enough" in text and "tonight" in text


def test_an_emoji_closes_a_small_share_of_questions():
    questions = [f"adde sarafet hal shaher? #{n}" for n in range(800)]
    written = [forms.with_emoji(question) for question in questions]
    changed = [new for new, old in zip(written, questions) if new != old]
    assert 0.02 < len(changed) / 800 < 0.07
    assert all(new.startswith(old + " ") for new, old in zip(written, questions) if new != old)


def wrong_forms() -> list[str]:
    """Every form she ruled wrong, from the one place that holds them (the Arabizi pack, generated from her rulings),
    with today's rulings that are not in the pack yet."""
    spellings = json.loads(PACK.read_text(encoding="utf-8"))["spellings"]
    today = ["zawrate", "zawra", "categoryen", "7otle", "es2alne", "is2alne", "ghili", "aya aan fatra", "em7e", "tfe7",
             "edfa3le", "e7jezle", "ehjezle", "ettesel", "estanna", "djeje", "el3ab", "abssat", "7kitle", "fawe7ish",
             "bi aab", "b aab", "mn aab", "shaher aab", "can you 2ele", "can u 2ele"]  # "aab" for August is not a word (her edit of the months table)
    return sorted({*spellings["rejected_all"], *(entry["form"] for entry in spellings["never_in_rulings"]), *today})


def texts(row: dict) -> list[str]:
    """What a row teaches in words: its question, its earlier turns and its reply when that is not a query."""
    prompt, reply = row["messages"][0]["content"], row["messages"][1]["content"]
    found = re.findall(r"^Question: (.*)$", prompt, re.MULTILINE)
    found += [r for r in re.findall(r"^Reply: (.*)$", prompt, re.MULTILINE) if not r.startswith(("SELECT", "WITH"))]
    if not reply.startswith(("SELECT", "WITH")):
        found.append(reply)
    return found


@pytest.mark.parametrize("split", ["train", "validation"])
def test_no_form_she_ruled_wrong_is_anywhere_in_the_mix(split):
    path = DATA / "mix" / f"{split}.jsonl"
    if not path.exists():
        pytest.skip("No training mix here (research/dataset/data/mix)")
    patterns = {form: re.compile(rf"(?<![\w'-]){re.escape(form)}(?![\w'-])", re.IGNORECASE) for form in wrong_forms()}
    # Her rule is "kam 3elbe X" before a thing (kam 3elbet X): "mish kam 3elbe" at the end of a sentence stands.
    patterns["kam 3elbe"] = re.compile(r"(?<![\w'-])kam 3elbe (?!(?:jebt|jebet|jibt|shtrit|shtarayt|3am|aam)(?!\w))(?=\w)",
                                       re.IGNORECASE)  # fmt: skip
    # "jem3at" is the one exception (her, 2026-11-29, on the ruling: "its fine not too much tho ... jme3 is most common,
    # jema3 is common, jem3at not sure if it is used, wouldn't mind a few examples of it just to be on the safe side"):
    # a few lines may have it, counted below, and never more than jme3 or jema3.
    patterns.pop("jem3at", None)
    # "shteret" is the second exception (2026-12-01): her list's "shteret / ma shteret" was ruled wrong, but she edited the gap
    # word g-209 herself to "ma shteret/shtrit/shtarayt wala gharad", so it stays in the gap-word lines and in the rows that
    # carry them as an earlier turn (user-side text only). To be confirmed with her; it is nowhere else.
    patterns.pop("shteret", None)
    shteret = re.compile(r"(?<![\w'-])shteret(?![\w'-])", re.IGNORECASE)
    weeks = {w: re.compile(rf"(?<![\w'-]){w}(?![\w'-])", re.IGNORECASE) for w in ("jem3at", "jme3", "jema3")}
    found, counted = Counter(), Counter()
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            if row["labels"].get("repair"):  # a second attempt quotes its wrong first reply on purpose
                continue
            for text in texts(row):
                for form, pattern in patterns.items():
                    if pattern.search(text):
                        found[form] += 1
                for form, pattern in weeks.items():
                    if pattern.search(text):
                        counted[form] += 1
                counted["shteret"] += bool(shteret.search(text))
    assert not found, f"forms she ruled wrong, in the {split} mix: {dict(found)}"
    assert counted["shteret"] <= 12, f"shteret, in the {split} mix: {counted['shteret']} (only the g-209 family)"
    assert counted["jem3at"] <= 6, f"jem3at, in the {split} mix: {counted['jem3at']} lines (at most 6: one of her gap lines, 2026-12-01)"
    assert counted["jem3at"] <= min(counted["jme3"], counted["jema3"]), dict(counted)
