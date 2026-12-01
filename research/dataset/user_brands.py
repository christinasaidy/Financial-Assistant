"""The brands line of a training user's prompt (2026-11-30): the brands on the user's own receipts, as the app lists them.

The app's names port (`SqlNameRepository.brands`) reads the brands printed on the user's confirmed receipt lines,
stored lower case with spaces collapsed (`normalize_brand`), and orders them by the date each was last used, newest
first, then by name. A synthetic user's receipts are in the catalogue plan (`ft6_words.user_data`, which gives users
1-51 their batch's catalogue and today; the short-history users 60-67 are `make_short_user`), so the same rule is
applied to them here, and every row of one user gets the same line.
"""

from functools import lru_cache

from app.domain.receipts.normalization import normalize_brand


def ordered_brands(receipts) -> tuple[str, ...]:
    """Brands of planned receipts: lower case, most recently used first, ties by name (the app's query)."""
    last: dict[str, object] = {}
    for receipt in receipts:
        for line in receipt.lines:
            brand = normalize_brand(line.brand)
            if brand is not None and (brand not in last or receipt.day > last[brand]):
                last[brand] = receipt.day
    return tuple(sorted(last, key=lambda brand: (-last[brand].toordinal(), brand)))


@lru_cache(maxsize=None)
def _user(number: int):
    from research.dataset import short_lists, users  # noqa: PLC0415
    from research.dataset.ft6_words import user_data  # noqa: PLC0415

    if number in users.SHORT_USERS:
        return users.make_short_user(short_lists.load_batch4_catalogue(), number)
    return user_data(number).user


def brands_of(number: int) -> tuple[str, ...]:
    return ordered_brands(_user(number).receipts)
