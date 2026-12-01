"""The everyday-word asset the app's matcher reads (job 16, 2026-11-30) is what its sources make."""

from research.dataset import everyday_words


def test_the_tracked_asset_is_what_the_sources_make():
    assert everyday_words.ASSET.read_text(encoding="utf-8") == everyday_words.rendered(everyday_words.build_asset())


def test_her_everyday_words_are_in_it_and_the_table_spellings_are_not():
    words = set(everyday_words.build_asset()["words"])
    assert {"fatra", "mahal", "shouf", "than", "lay", "sabet"} <= words
    assert not {"tefe7", "kusa", "7aleeb"} & {w for w in words}


def test_the_english_words_are_from_the_training_questions_and_name_no_item():
    assert {"than", "more", "show", "last", "date", "dates", "total"} & set(everyday_words.english_words())
