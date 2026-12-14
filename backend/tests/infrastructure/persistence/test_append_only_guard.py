"""追記専用テーブルに対する UPDATE / DELETE 禁止ガードの検証テスト。"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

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


def test_append_only_guard_blocks_comprehensive_audit_tables(tmp_path: Path) -> None:
    """AC-03 / TC-03: 包括監査ログとレビュー記録がランタイム追記専用ガード対象であること。"""
    db_path = prepare_head_sqlite_db(tmp_path / "append_only_audit.db")
    engine = create_app_engine(str(db_path))
    try:
        assert "tenant_audit_logs" in APPEND_ONLY_TABLES
        assert "tenant_audit_review_records" in APPEND_ONLY_TABLES
        with engine.begin() as connection:
            with pytest.raises(RuntimeError, match="追記専用テーブル 'tenant_audit_logs'"):
                connection.execute(text("UPDATE tenant_audit_logs SET outcome = 'tamper'"))

            with pytest.raises(RuntimeError, match="追記専用テーブル 'tenant_audit_logs'"):
                connection.execute(text("DELETE FROM tenant_audit_logs"))

            with pytest.raises(
                RuntimeError, match="追記専用テーブル 'tenant_audit_review_records'"
            ):
                connection.execute(
                    text("UPDATE tenant_audit_review_records SET reviewer_user_id = 'tamper'")
                )

            with pytest.raises(
                RuntimeError, match="追記専用テーブル 'tenant_audit_review_records'"
            ):
                connection.execute(text("DELETE FROM tenant_audit_review_records"))
    finally:
        engine.dispose()


def test_db_trigger_blocks_audit_log_mutation_bypassing_runtime_guard(tmp_path: Path) -> None:
    """PR #526 Blocking対応: ランタイムガードを通らない接続でもDBトリガーが監査ログを守ること。"""
    db_path = prepare_head_sqlite_db(tmp_path / "append_only_trigger.db")
    engine = create_app_engine(str(db_path))
    try:
        with migration_connection(engine) as connection:
            connection.execute(
                text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, address, status, "
                    "created_at, updated_at) "
                    "VALUES ('corp-x', 'corp-key-x', 'corporation', 'テスト法人', '東京都', "
                    "'active', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('user-1', 'user-1@example.com', NULL, 'テストユーザー', 'vendor', "
                    "NULL, 'active', 'hash', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO tenant_audit_logs "
                    "(id, tenant_id, actor_user_id, operation_type, resource_type, outcome, "
                    "anomaly_flags, occurred_at) "
                    "VALUES ('audit-1', 'corp-x', 'user-1', 'login', 'auth', 'success', "
                    "'[]', '2026-01-01T00:00:00Z')"
                )
            )

        with (
            pytest.raises(DatabaseError, match="tenant_audit_logs is append-only"),
            migration_connection(engine) as connection,
        ):
            connection.execute(text("UPDATE tenant_audit_logs SET outcome = 'tamper'"))

        with (
            pytest.raises(DatabaseError, match="tenant_audit_logs is append-only"),
            migration_connection(engine) as connection,
        ):
            connection.execute(text("DELETE FROM tenant_audit_logs"))

        with engine.connect() as connection:
            rows = connection.execute(
                text("SELECT outcome FROM tenant_audit_logs WHERE id = 'audit-1'")
            ).scalar_one()
            assert rows == "success"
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


def test_append_only_guard_blocks_cte_mutations_and_allows_literals(tmp_path: Path) -> None:
    """CTE 経由の UPDATE / DELETE は遮断され、文字列リテラル内の類似語句は許可されること。"""
    db_path = prepare_head_sqlite_db(tmp_path / "append_only_cte.db")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, address, status, "
                    "created_at, updated_at) "
                    "VALUES ('corp-1', 'corp-key-1', 'corporation', 'テスト法人', '東京都', "
                    "'active', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO corporation_history "
                    "(sequence, corporation_id, valid_from, name, address, status, "
                    "recorded_at, kind, evidence) "
                    "VALUES (1, 'corp-1', '2026-01-01', 'テスト法人', '東京都', "
                    "'active', '2026-01-01T00:00:00Z', 'established', 'initial')"
                )
            )

            with pytest.raises(RuntimeError, match="追記専用テーブル 'corporation_history'"):
                connection.execute(
                    text(
                        "WITH target AS (SELECT 1) "
                        "UPDATE corporation_history SET evidence = 'tamper'"
                    )
                )

            with pytest.raises(RuntimeError, match="追記専用テーブル 'corporation_history'"):
                connection.execute(
                    text("WITH target AS (SELECT 1) DELETE FROM corporation_history")
                )

            rows = connection.execute(text("SELECT count(*) FROM corporation_history")).scalar_one()
            assert rows == 1

            literal_result = connection.execute(
                text("SELECT 'DELETE FROM corporation_history'")
            ).scalar_one()
            assert literal_result == "DELETE FROM corporation_history"
    finally:
        engine.dispose()
