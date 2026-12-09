"""追記専用テーブルに対する UPDATE / DELETE 禁止ガードの検証テスト。"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from app.infrastructure.persistence.database import (
    APPEND_ONLY_TABLES,
    create_app_engine,
    migration_connection,
)
from tests.sqlite_template import prepare_head_sqlite_db


def test_append_only_guard_blocks_update_and_delete_on_normal_connection(tmp_path: Path) -> None:
    """通常接続で追記専用テーブルへ UPDATE / DELETE を実行すると RuntimeError で拒否されること。"""
    db_path = prepare_head_sqlite_db(tmp_path / "append_only_guard.db")
    engine = create_app_engine(str(db_path))
    try:
        assert "corporation_history" in APPEND_ONLY_TABLES
        with engine.begin() as connection:
            rows = connection.execute(text("SELECT count(*) FROM corporation_history")).scalar_one()
            assert rows == 0

            with pytest.raises(RuntimeError, match="追記専用テーブル 'corporation_history'"):
                connection.execute(text("UPDATE corporation_history SET evidence = 'tamper'"))

            with pytest.raises(RuntimeError, match="追記専用テーブル 'corporation_history'"):
                connection.execute(text("DELETE FROM corporation_history"))
    finally:
        engine.dispose()


def test_migration_connection_allows_append_only_mutation_for_alembic(tmp_path: Path) -> None:
    """migration_connection 配下ではマイグレーション向け操作が許可されること。"""
    db_path = prepare_head_sqlite_db(tmp_path / "migration_guard.db")
    engine = create_app_engine(str(db_path))
    try:
        with migration_connection(engine) as connection:
            connection.execute(text("DELETE FROM corporation_history"))
    finally:
        engine.dispose()
