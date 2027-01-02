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

    # 操作: 0069_nsips_import_files へアップグレードする（0069 時点のスキーマ検証）
    command.upgrade(cfg, "0069_nsips_import_files")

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

    # 操作: 再度 0069 へアップグレードし復元できることを確認する
    command.upgrade(cfg, "0069_nsips_import_files")
    engine_again = create_app_engine(str(db_path))
    try:
        with engine_again.connect() as conn:
            assert sa.inspect(conn).has_table("nsips_import_files")
    finally:
        engine_again.dispose()


def test_migration_0071_to_0072_aligns_nsips_enums_and_is_bulk_and_round_trips(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """0071 -> 0072 の enum 刷新・is_bulk 追加・衝突変換・往復と旧値 CHECK 拒否を検証する。"""
    db_path = tmp_path / "nsips_spec_alignment_migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0071_nsips_import_failure_snapshot")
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
            # 1. register + received
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-reg', 'corp-1', 'store-1', 'A001.json', '001', "
                    "'register', 'received', '2026-02-01T01:00:00+00:00', "
                    "'2026-02-01T01:00:00+00:00', 'raw-reg', '[]', 'user-1')"
                )
            )
            # 2. 単独 bulk + applied
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-bulk-solo', 'corp-1', 'store-1', 'B002.json', '002', "
                    "'bulk', 'applied', '2026-02-01T01:01:00+00:00', "
                    "'2026-02-01T01:01:00+00:00', 'raw-bulk', '[]', 'user-1')"
                )
            )
            # 3. 同一キーの register + bulk 衝突ペア
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-pair-reg', 'corp-1', 'store-1', 'A003.json', '003', "
                    "'register', 'applied', '2026-02-01T01:02:00+00:00', "
                    "'2026-02-01T01:02:00+00:00', 'raw-pair-reg', '[]', 'user-1')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-pair-bulk', 'corp-1', 'store-1', 'B003.json', '003', "
                    "'bulk', 'applied', '2026-02-01T01:03:00+00:00', "
                    "'2026-02-01T01:03:00+00:00', 'raw-pair-bulk', '[]', 'user-1')"
                )
            )
            # 4. 旧規約 file_id（先頭 _）の既存行
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-legacy-fid', 'corp-1', 'store-1', 'A_123.json', '_123', "
                    "'register', 'applied', '2026-02-01T01:03:30+00:00', "
                    "'2026-02-01T01:03:30+00:00', 'raw-legacy-fid', '[]', 'user-1')"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")

    engine_up = create_app_engine(str(db_path))
    try:
        with engine_up.connect() as conn:
            columns = {col["name"] for col in sa.inspect(conn).get_columns("nsips_import_files")}
            assert "is_bulk" in columns
            rows = {
                row.id: (row.operation, row.status, bool(row.is_bulk))
                for row in conn.execute(
                    sa.text("SELECT id, operation, status, is_bulk FROM nsips_import_files")
                )
            }
            assert rows == {
                "imp-reg": ("create", "pending", False),
                "imp-bulk-solo": ("create", "applied", True),
                "imp-pair-reg": ("create", "applied", False),
                "imp-pair-bulk": ("update", "applied", True),
                "imp-legacy-fid": ("create", "applied", False),
            }
            legacy_file_id = conn.execute(
                sa.text("SELECT file_id FROM nsips_import_files WHERE id = 'imp-legacy-fid'")
            ).scalar_one()
            assert legacy_file_id == "_123"
        # 同一 file_id で A_/U_/B_ が共存でき、5列重複のみ IntegrityError で拒否される
        with engine_up.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, is_bulk, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES ('imp-pair-upd', 'corp-1', 'store-1', 'U_003.json', '003', "
                    "'update', 'applied', 0, '2026-02-01T01:04:00+00:00', "
                    "'2026-02-01T01:04:00+00:00', 'raw-pair-upd', '[]', 'user-1')"
                )
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO nsips_import_files "
                        "(id, tenant_id, store_id, file_name, file_id, operation, status, is_bulk, "
                        "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                        "VALUES ('imp-pair-bulk-dup', 'corp-1', 'store-1', 'B_003.json', '003', "
                        "'update', 'applied', 1, '2026-02-01T01:05:00+00:00', "
                        "'2026-02-01T01:05:00+00:00', 'raw-pair-bulk-dup', '[]', 'user-1')"
                    )
                )
            conn.execute(sa.text("DELETE FROM nsips_import_files WHERE id = 'imp-pair-upd'"))
        # 旧値 operation/status は CHECK 制約で拒否される
        for bad_op, bad_status in (
            ("register", "pending"),
            ("bulk", "pending"),
            ("create", "received"),
        ):
            with engine_up.begin() as conn, pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO nsips_import_files "
                        "(id, tenant_id, store_id, file_name, file_id, operation, status, "
                        "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                        "VALUES ('imp-bad', 'corp-1', 'store-1', 'A_999.json', '999', "
                        ":op, :st, '2026-02-01T02:00:00+00:00', "
                        "'2026-02-01T02:00:00+00:00', 'raw', '[]', 'user-1')"
                    ),
                    {"op": bad_op, "st": bad_status},
                )
    finally:
        engine_up.dispose()

    # downgrade -> 0071 で旧値・is_bulk 削除を確認
    command.downgrade(cfg, "0071_nsips_import_failure_snapshot")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            columns_down = {
                col["name"] for col in sa.inspect(conn).get_columns("nsips_import_files")
            }
            assert "is_bulk" not in columns_down
            rows_down = {
                row.id: (row.operation, row.status)
                for row in conn.execute(
                    sa.text("SELECT id, operation, status FROM nsips_import_files")
                )
            }
            assert rows_down == {
                "imp-reg": ("register", "received"),
                "imp-bulk-solo": ("bulk", "applied"),
                "imp-pair-reg": ("register", "applied"),
                "imp-pair-bulk": ("bulk", "applied"),
                "imp-legacy-fid": ("register", "applied"),
            }
    finally:
        engine_down.dispose()

    # 再度 head へ upgrade できること
    command.upgrade(cfg, "head")
    engine_reup = create_app_engine(str(db_path))
    try:
        with engine_reup.connect() as conn:
            columns_reup = {
                col["name"] for col in sa.inspect(conn).get_columns("nsips_import_files")
            }
            assert "is_bulk" in columns_reup
    finally:
        engine_reup.dispose()


def test_migration_0072_downgrade_fails_explicitly_when_bulk_create_and_update_coexist(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """0072 で同一 file_id に is_bulk=TRUE の create/update が共存時は downgrade を拒否する。"""
    db_path = tmp_path / "nsips_0072_coexist_downgrade.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "head")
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
                    "INSERT INTO nsips_import_files "
                    "(id, tenant_id, store_id, file_name, file_id, operation, status, is_bulk, "
                    "received_at, received_at_utc, raw_payload, target_event_ids, recorded_by) "
                    "VALUES "
                    "('imp-bc', 'corp-1', 'store-1', 'B_500.json', '500', "
                    "'create', 'applied', 1, '2026-02-01T01:00:00+00:00', "
                    "'2026-02-01T01:00:00+00:00', 'raw-bc', '[]', 'user-1'), "
                    "('imp-bu', 'corp-1', 'store-1', 'B_500.json', '500', "
                    "'update', 'applied', 1, '2026-02-01T01:01:00+00:00', "
                    "'2026-02-01T01:01:00+00:00', 'raw-bu', '[]', 'user-1')"
                )
            )
    finally:
        engine.dispose()

    with pytest.raises(RuntimeError, match="無損失復元できません"):
        command.downgrade(cfg, "0071_nsips_import_failure_snapshot")

    # 失敗後も is_bulk 列と両行が壊れずに維持されていること
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            columns = {col["name"] for col in sa.inspect(conn).get_columns("nsips_import_files")}
            assert "is_bulk" in columns
            rows = {
                row.id: (row.operation, bool(row.is_bulk))
                for row in conn.execute(
                    sa.text("SELECT id, operation, is_bulk FROM nsips_import_files")
                )
            }
            assert rows == {
                "imp-bc": ("create", True),
                "imp-bu": ("update", True),
            }
    finally:
        engine_after.dispose()
