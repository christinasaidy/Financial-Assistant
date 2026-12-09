"""Tests that seed the evaluation data need the real database, like the backend's integration tests."""

import contextlib
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from research.evaluation.wiring import load_settings


@pytest.fixture(scope="session")
def settings():
    settings = load_settings()
    try:
        with create_engine(settings.database_url).connect():
            pass
    except OperationalError:
        pytest.skip("PostgreSQL is not reachable with DATABASE_URL; skipping the evaluation's database tests")
    if not settings.readonly_database_url:
        pytest.skip("READONLY_DATABASE_URL is not set")
    return settings


@contextlib.contextmanager
def ft6_chats_restored():
    """Import later chat batches (ft10_chats and those built on it) and put ft6_chats back afterwards: they rebind its
    functions when imported (test_copies, period_sql, period_words) and extend BUILDERS and WHAT, so without this the
    tests of ft6_chats' own functions depend on which file ran first."""
    from research.dataset import ft6_chats as c

    saved = {name: getattr(c, name) for name in ("test_copies", "period_sql", "period_words")}
    extended = {name: dict(getattr(c, name)) for name in ("BUILDERS", "WHAT")}
    loaded = set(sys.modules)
    try:
        yield c
    finally:
        for name, value in saved.items():
            setattr(c, name, value)
        for name, value in extended.items():
            getattr(c, name).clear()
            getattr(c, name).update(value)
        for name in set(sys.modules) - loaded:  # the next import runs them again (and rebinds), as in a fresh process
            del sys.modules[name]
            parent, _, child = name.rpartition(".")
            if parent in sys.modules and getattr(sys.modules[parent], child, None) is not None:
                delattr(sys.modules[parent], child)  # "from package import module" reads this attribute first


@pytest.fixture(scope="module")
def ft6_restored():
    """ft6_chats_restored for a test module: import the later batches inside it."""
    with ft6_chats_restored() as c:
        yield c
