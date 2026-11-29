"""Migration 0016 adds `deleted_accounts.sign_in_pending` (docs/auth-migration-notes.md).

This test downgrades the database to 0015 and upgrades it again, so it only runs on a throwaway database, when
ALLOW_MIGRATION_TESTS=1 is set, as test_migration_0010.
"""

import os

import pytest
from sqlalchemy import text

from tests.integration.test_migration_0010 import _alembic

pytestmark = pytest.mark.skipif(
    os.environ.get("ALLOW_MIGRATION_TESTS") != "1",
    reason="downgrades the schema: set ALLOW_MIGRATION_TESTS=1 on a throwaway database only",
)

EXISTS = text(
    "SELECT count(*) = 1 FROM information_schema.columns"
    " WHERE table_name = 'deleted_accounts' AND column_name = 'sign_in_pending'"
)


def test_the_column_goes_and_comes_back_false_for_earlier_deletions(engine):
    try:
        _alembic("downgrade", "0015")
        with engine.connect() as conn:
            assert conn.execute(EXISTS).scalar_one() is False
        with engine.begin() as conn:  # deleted before 0016: told their Microsoft sign-in is kept
            conn.execute(text("INSERT INTO deleted_accounts (entra_oid) VALUES (gen_random_uuid())"))
    finally:
        _alembic("upgrade", "head")
    with engine.connect() as conn:
        assert conn.execute(EXISTS).scalar_one() is True
        assert conn.execute(text("SELECT count(*) FROM deleted_accounts WHERE sign_in_pending")).scalar_one() == 0
