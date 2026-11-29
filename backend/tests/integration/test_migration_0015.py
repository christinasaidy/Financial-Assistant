"""Migration 0015 adds `deleted_accounts` (docs/auth-migration-notes.md).

This test downgrades the database to 0014 and upgrades it again, so it only runs on a throwaway database, when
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

EXISTS = text("SELECT to_regclass('public.deleted_accounts') IS NOT NULL")


def test_the_table_goes_and_comes_back(engine):
    try:
        _alembic("downgrade", "0014")
        with engine.connect() as conn:
            assert conn.execute(EXISTS).scalar_one() is False
    finally:
        _alembic("upgrade", "head")
    with engine.connect() as conn:
        assert conn.execute(EXISTS).scalar_one() is True
