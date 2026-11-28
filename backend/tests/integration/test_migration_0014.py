"""Migration 0014 drops `users.password_hash` (docs/auth-migration-plan.md, Phase 4).

This test downgrades the database to 0012 and upgrades it again, so it only runs on a throwaway database, when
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


def test_an_account_from_before_entra_survives_going_back_and_forth(engine, make_user):
    """Going back cannot restore the hashes: old accounts get one that matches no password, so 0013, which requires
    a hash, can be downgraded too."""
    user_id = make_user()
    hash_of = text("SELECT password_hash FROM users WHERE id = :id")
    try:
        _alembic("downgrade", "0013")
        with engine.connect() as conn:
            assert conn.execute(hash_of, {"id": user_id}).scalar_one() == "!"
        _alembic("downgrade", "0012")
        with engine.connect() as conn:
            assert conn.execute(hash_of, {"id": user_id}).scalar_one() == "!"
    finally:
        _alembic("upgrade", "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM users WHERE id = :id"), {"id": user_id}).scalar_one() == 1
