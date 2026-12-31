"""Alembic 0068 -> 0069（NSIPS 取込台帳テーブル）の往復検証（AC-01 / INV-E1 / INV-S1）。"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from app.infrastructure.persistence.database import create_app_engine

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def test_migration_0068_to_0069_creates_nsips_import_files_and_round_trips(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NSIPS 取込台帳テーブル・一意制約・CHECK 制約の往復と既存 care_events 非破壊を検証する。"""
    db_path = tmp_path / "nsips_import_files_migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    # 準備: 0068 時点の既存法人・店舗・ユーザー・患者・既存 care_event を投入する
    command.upgrade(cfg, "0068_remaining_medications_and_footer")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, "
                    "status, usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'ABC123', 'corporation', 'テスト法人', '', '', "
                    "'active', 'active', "
                    "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', 'テスト店舗', 'open', 'enabled', "
                    "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at, "
                    "must_change_password, token_version) "
                    "VALUES ('user-1', NULL, 'tester-1', 'テスト職員', 'tenant', 'corp-1', "
                    "'active', 'hash', "
                    "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00', 0, 0)"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_profiles "
                    "(tenant_id, patient_id, allergies, adverse_reactions, public_ref) "
                    "VALUES ('corp-1', 'patient-1', '[]', '[]', 'pat_0123456789ab')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_events "
                    "(id, tenant_id, patient_id, store_id, event_type_id, event_type_name, "
                    "occurred_at, created_at, created_by, checklist, nsips_change_policy, "
                    "version, source_receipt_id, public_ref, reference_at_utc, created_at_utc) "
                    "VALUES ('event-existing', 'corp-1', 'patient-1', 'store-1', "
                    "'prescription', '処方箋受付', '2026-02-01T01:00:00+00:00', "
                    "'2026-02-01T01:00:00+00:00', 'user-1', '[]', 'reopen', 1, "
                    "'RCPT-EXISTING', 'cev_0123456789ab', "
                    "'2026-02-01T01:00:00+00:00', '2026-02-01T01:00:00+00:00')"
                )
            )
    finally:
        engine.dispose()

    # 操作: head（0069_nsips_import_files）へアップグレードする
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            inspector = sa.inspect(conn)
            assert inspector.has_table("nsips_import_files")
            columns = {col["name"] for col in inspector.get_columns("nsips_import_files")}
            assert {
                "id",
                "tenant_id",
                "store_id",
                "file_name",
                "file_id",
                "operation",
                "status",
                "received_at",
                "received_at_utc",
                "raw_payload",
                "target_event_id",
                "target_event_ids",
                "processed_at",
                "failure_reason",
                "retention_until",
                "recorded_by",
            } <= columns

        # 適用済み行の挿入と (tenant_id, store_id, file_id, operation) 一意制約（INV-S1）の検証
        with engine_after.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_id, "
                    "target_event_ids, processed_at, failure_reason, retention_until, recorded_by) "
                    "VALUES ('imp-1', 'corp-1', 'store-1', 'A20260201001.csv', '20260201001', "
                    "'register', 'applied', '2026-02-01T01:00:00+00:00', "
                    "'2026-02-01T01:00:00+00:00', 'raw-csv', 'event-existing', "
                    "'[\"event-existing\"]', '2026-02-01T01:00:01+00:00', NULL, NULL, 'user-1')"
                )
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO nsips_import_files "
                        "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                        "received_at, received_at_utc, raw_payload, target_event_id, "
                        "target_event_ids, processed_at, failure_reason, retention_until, "
                        "recorded_by) "
                        "VALUES ('imp-dup', 'corp-1', 'store-1', 'A20260201001.csv', "
                        "'20260201001', 'register', 'received', '2026-02-01T01:00:02+00:00', "
                        "'2026-02-01T01:00:02+00:00', 'raw-csv', NULL, '[]', NULL, NULL, "
                        "NULL, 'user-1')"
                    )
                )

        # 不正な operation は CHECK 制約で拒否される
        with engine_after.begin() as conn, pytest.raises(IntegrityError):
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_id, "
                    "target_event_ids, processed_at, failure_reason, retention_until, recorded_by) "
                    "VALUES ('imp-bad-op', 'corp-1', 'store-1', 'X001.csv', '001', "
                    "'unknown', 'received', '2026-02-01T01:00:02+00:00', "
                    "'2026-02-01T01:00:02+00:00', 'raw', NULL, '[]', NULL, NULL, NULL, 'user-1')"
                )
            )
    finally:
        engine_after.dispose()

    # 操作: 0068 へダウングレードし、テーブル削除と既存 care_events 非破壊を確認する
    command.downgrade(cfg, "0068_remaining_medications_and_footer")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            inspector_down = sa.inspect(conn)
            assert not inspector_down.has_table("nsips_import_files")
            preserved = conn.execute(
                sa.text("SELECT id, source_receipt_id FROM care_events WHERE id = 'event-existing'")
            ).one()
            assert (preserved.id, preserved.source_receipt_id) == (
                "event-existing",
                "RCPT-EXISTING",
            )
    finally:
        engine_down.dispose()

    # 操作: 再度 head へアップグレードし復元できることを確認する
    command.upgrade(cfg, "head")
    engine_again = create_app_engine(str(db_path))
    try:
        with engine_again.connect() as conn:
            assert sa.inspect(conn).has_table("nsips_import_files")
    finally:
        engine_again.dispose()
