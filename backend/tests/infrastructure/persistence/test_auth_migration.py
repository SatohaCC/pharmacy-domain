"""Alembic 0004 -> 0005 マイグレーションとスコープ付き一意制約のテスト。"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.domain.auth.primitives import PlainPassword
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_medication_history_api import CareScenario, _create, _import_demo
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def test_migration_0058_care_medications_search_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0057->0058 の concomitant_medications / dispensed_medications 追加と往復移行を検証する。"""
    db_path = tmp_path / "migration_0058.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0057_care_patient_identity_and_schedule")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP58', 'corporation', '移行薬局', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'user1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_profiles "
                    "(tenant_id, patient_id, allergies, adverse_reactions) "
                    "VALUES ('corp-1', 'p1', '[]', '[]')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_events "
                    "(id, tenant_id, patient_id, store_id, event_type_id, event_type_name, "
                    "occurred_at, created_at, created_by, checklist, nsips_change_policy, version, "
                    "reference_at_utc, created_at_utc) "
                    "VALUES ('ev1', 'corp-1', 'p1', 'store-1', 'prescription', '処方箋受付', "
                    "'2026-12-27T10:00:00+09:00', '2026-12-27T10:05:00+09:00', 'u1', "
                    "'[]', 'reopen', 1, "
                    "'2026-12-27T01:00:00.000000Z', '2026-12-27T01:05:00.000000Z')"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0058_care_medications_search")
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.connect() as conn:
            profile_val = conn.execute(
                sa.text(
                    "SELECT concomitant_medications FROM care_patient_profiles "
                    "WHERE tenant_id = 'corp-1' AND patient_id = 'p1'"
                )
            ).scalar_one()
            event_val = conn.execute(
                sa.text("SELECT dispensed_medications FROM care_events WHERE id = 'ev1'")
            ).scalar_one()
            assert profile_val == "[]"
            assert event_val == "[]"
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine_mid.dispose()

    command.downgrade(cfg, "0057_care_patient_identity_and_schedule")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            assert "concomitant_medications" not in {
                col["name"] for col in sa.inspect(conn).get_columns("care_patient_profiles")
            }
            assert "dispensed_medications" not in {
                col["name"] for col in sa.inspect(conn).get_columns("care_events")
            }
    finally:
        engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            assert "concomitant_medications" in {
                col["name"] for col in sa.inspect(conn).get_columns("care_patient_profiles")
            }
            assert "dispensed_medications" in {
                col["name"] for col in sa.inspect(conn).get_columns("care_events")
            }
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine_after.dispose()


def test_migration_0057_care_patient_identity_and_schedule_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """0056->0057 の患者識別6列・性別CHECK制約・scheduled_at 追加と往復移行を検証する。"""
    db_path = tmp_path / "migration_0057.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0056_care_event_receipt")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP57', 'corporation', '移行薬局', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'user1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_profiles "
                    "(tenant_id, patient_id, allergies, adverse_reactions) "
                    "VALUES ('corp-1', 'p1', '[\"ペニシリン\"]', '[]')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_events "
                    "(id, tenant_id, patient_id, store_id, event_type_id, event_type_name, "
                    "occurred_at, created_at, created_by, checklist, nsips_change_policy, version) "
                    "VALUES ('ev1', 'corp-1', 'p1', 'store-1', 'prescription', '処方箋受付', "
                    "'2026-12-27T10:00:00+09:00', '2026-12-27T10:05:00+09:00', 'u1', "
                    "'[]', 'reopen', 1)"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0057_care_patient_identity_and_schedule")
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.begin() as conn:
            profile = (
                conn.execute(
                    sa.text(
                        "SELECT full_name, full_name_kana, birth_date, sex, "
                        "has_ongoing_precaution, updated_at "
                        "FROM care_patient_profiles "
                        "WHERE tenant_id = 'corp-1' AND patient_id = 'p1'"
                    )
                )
                .mappings()
                .one()
            )
            assert profile["full_name"] == ""
            assert profile["full_name_kana"] == ""
            assert profile["birth_date"] is None
            assert profile["sex"] == "unknown"
            assert bool(profile["has_ongoing_precaution"]) is False
            assert profile["updated_at"] is None
            event_row = (
                conn.execute(
                    sa.text(
                        "SELECT id, scheduled_at, is_scheduled_only, "
                        "reference_at_utc, created_at_utc FROM care_events WHERE id = 'ev1'"
                    )
                )
                .mappings()
                .one()
            )
            assert event_row["scheduled_at"] is None
            assert bool(event_row["is_scheduled_only"]) is False
            assert event_row["reference_at_utc"] == "2026-12-27T01:00:00.000000Z"
            assert event_row["created_at_utc"] == "2026-12-27T01:05:00.000000Z"
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO care_patient_profiles "
                        "(tenant_id, patient_id, allergies, adverse_reactions, sex) "
                        "VALUES ('corp-1', 'p-bad', '[]', '[]', 'invalid')"
                    )
                )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine_mid.dispose()

    command.downgrade(cfg, "0056_care_event_receipt")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            profile_cols = {
                col["name"] for col in sa.inspect(conn).get_columns("care_patient_profiles")
            }
            event_cols = {col["name"] for col in sa.inspect(conn).get_columns("care_events")}
            assert "full_name" not in profile_cols
            assert "sex" not in profile_cols
            assert "scheduled_at" not in event_cols
            assert "is_scheduled_only" not in event_cols
            assert "reference_at_utc" not in event_cols
            assert "created_at_utc" not in event_cols
    finally:
        engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            event_indexes = {idx["name"] for idx in sa.inspect(conn).get_indexes("care_events")}
            assert "idx_care_events_store_reference_utc" in event_indexes
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine_after.dispose()


def test_migration_0056_retains_care_events_through_downgrade_and_upgrade(
    care: CareScenario, store_access_db: Path
) -> None:
    manual = _create(care.writer, care.store_a)
    imported = _import_demo(care.writer, care.store_a)
    assert manual.status_code == 201 and imported.status_code == 201
    manual_id = manual.json()["id"]
    imported_id = imported.json()["reception_id"]
    imported_patient_id = imported.json()["patient_id"]
    draft = care.writer.put(
        f"/api/tenant/medication-history/stores/{care.store_a}/events/{imported_id}/draft",
        json={"version": 1, "entries": {"SOAP": "移行確認用の下書き"}},
    )
    assert draft.status_code == 200, draft.text

    config = Config(str(_ALEMBIC_INI))
    engine = create_app_engine(str(store_access_db))
    try:
        command.downgrade(config, "0055_group_assessment_evidence")
        with engine.connect() as connection:
            assert "source_receipt_id" not in {
                column["name"] for column in sa.inspect(connection).get_columns("care_events")
            }
        command.upgrade(config, "head")
        with engine.connect() as connection:
            events = connection.execute(
                sa.text("SELECT id, source_receipt_id, version FROM care_events")
            ).all()
            indexes = sa.inspect(connection).get_indexes("care_events")
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert {(row.id, row.source_receipt_id, row.version) for row in events} == {
            (manual_id, None, 1),
            (imported_id, None, 2),
        }
        assert [
            index["column_names"]
            for index in indexes
            if index["name"] == "uq_care_events_source_receipt" and index["unique"]
        ] == [["tenant_id", "store_id", "source_receipt_id"]]
        manual_history = care.writer.post(
            f"/api/tenant/medication-history/stores/{care.store_a}/patient-history",
            json={"patient_id": "synthetic-patient"},
        )
        imported_history = care.writer.post(
            f"/api/tenant/medication-history/stores/{care.store_a}/patient-history",
            json={"patient_id": imported_patient_id},
        )
        assert manual_history.status_code == 200, manual_history.text
        assert imported_history.status_code == 200, imported_history.text
        assert {event["id"]: event["draft"] for event in manual_history.json()["events"]} == {
            manual_id: None
        }
        assert {event["id"]: event["draft"] for event in imported_history.json()["events"]} == {
            imported_id: {"SOAP": "移行確認用の下書き"}
        }
    finally:
        engine.dispose()


def test_migration_0004_to_0005_preserves_vendor_users_and_sessions(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    db_path = tmp_path / "migration_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0004_vendor_auth")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO vendor_users "
                    "(id, email, display_name, role, status, password_hash, "
                    "created_by, created_at, updated_at) "
                    "VALUES ('u1', 'admin@example.com', '管理者', 'admin', 'active', "
                    "'scrypt$dummy', NULL, '2026-11-26T00:00:00+00:00', "
                    "'2026-11-26T00:00:00+00:00'), "
                    "('u2', 'member@example.com', '社員', 'member', 'active', "
                    "'scrypt$dummy2', 'u1', '2026-11-26T00:01:00+00:00', "
                    "'2026-11-26T00:01:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO vendor_refresh_sessions "
                    "(id, family_id, vendor_user_id, token_hash, issued_at, expires_at) "
                    "VALUES ('s1', 'f1', 'u1', :token_hash, "
                    "'2026-11-26T00:00:00+00:00', '2026-11-26T08:00:00+00:00')"
                ),
                {"token_hash": "a" * 64},
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            users = (
                conn.execute(
                    sa.text(
                        "SELECT id, email, affiliation_type, tenant_id FROM auth_users ORDER BY id"
                    )
                )
                .mappings()
                .all()
            )
            assert len(users) == 2
            assert users[0]["affiliation_type"] == "vendor"
            assert users[0]["tenant_id"] is None

            roles = (
                conn.execute(
                    sa.text(
                        "SELECT user_id, role, scope_type FROM auth_role_assignments "
                        "ORDER BY user_id"
                    )
                )
                .mappings()
                .all()
            )
            assert [(r["user_id"], r["role"], r["scope_type"]) for r in roles] == [
                ("u1", "vendor_admin", "vendor"),
                ("u2", "vendor_member", "vendor"),
            ]

            sessions = (
                conn.execute(sa.text("SELECT id, user_id, scope_type FROM auth_refresh_sessions"))
                .mappings()
                .all()
            )
            assert [(s["id"], s["user_id"], s["scope_type"]) for s in sessions] == [
                ("s1", "u1", "vendor")
            ]
    finally:
        engine_after.dispose()


def test_migration_0023_to_0024_migrates_tenant_email_to_login_id_and_allows_null_email(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """TC-05: 0023->0024 で既存メールを login_id へ移行し、email=NULL の新規法人も許容する。"""
    db_path = tmp_path / "migration_0024.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0023_staff_work_revisions")
    password = "LegacyUser123!"
    password_hash = ScryptPasswordHasher().hash(PlainPassword(password)).value

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, category, name, representative_name, address, status, usage_status, "
                    "created_at, updated_at) "
                    "VALUES ('corp-1', 'corporation', 'さくら薬局', '代表', '', 'active', "
                    "'active', '2026-11-26T00:00:00+00:00', '2026-11-26T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES "
                    "('v1', 'vendor@example.com', 'ベンダー', 'vendor', NULL, 'active', "
                    ":pw_hash, '2026-11-26T00:00:00+00:00', '2026-11-26T00:00:00+00:00'), "
                    "('t1', 'Legacy.Admin@Example.COM', '法人管理者', 'tenant', 'corp-1', "
                    "'active', :pw_hash, '2026-11-26T00:01:00+00:00', "
                    "'2026-11-26T00:01:00+00:00'), "
                    "('t_bang', 'Alice!billing@Example.COM', '経理担当', 'tenant', 'corp-1', "
                    "'active', :pw_hash, '2026-11-26T00:01:30+00:00', "
                    "'2026-11-26T00:01:30+00:00')"
                ),
                {"pw_hash": password_hash},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) "
                    "VALUES ('r1', 't1', 'tenant_admin', 'tenant', 'corp-1', "
                    "'2026-11-26T00:01:00+00:00', '2026-11-26T00:01:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO staff "
                    "(id, corporation_id, user_id, family_name, given_name, active) "
                    "VALUES ('st1', 'corp-1', 't1', '佐藤', '花子', 1)"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.begin() as conn:
            users = (
                conn.execute(sa.text("SELECT id, email, login_id FROM auth_users ORDER BY id"))
                .mappings()
                .all()
            )
            assert [(u["id"], u["email"], u["login_id"]) for u in users] == [
                ("t1", "Legacy.Admin@Example.COM", "legacy.admin@example.com"),
                ("t_bang", "Alice!billing@Example.COM", "alice!billing@example.com"),
                ("v1", "vendor@example.com", None),
            ]
            # 移行後は email=NULL の法人ユーザーを login_id 付きで追加できる。
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('t2', NULL, 'emp-002', '一般太郎', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-11-26T00:02:00+00:00', '2026-11-26T00:02:00+00:00')"
                )
            )
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()

    app = create_app(Settings(database_path=str(db_path)))
    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": "corp-1",
                "login_id": "Legacy.Admin@Example.COM",
                "password": password,
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["user"]["id"] == "t1"
        assert res.json()["user"]["login_id"] == "legacy.admin@example.com"

        bang_res = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": "corp-1",
                "login_id": "alice!billing@example.com",
                "password": password,
            },
        )
        assert bang_res.status_code == 200, bang_res.text
        assert bang_res.json()["user"]["id"] == "t_bang"
        assert bang_res.json()["user"]["login_id"] == "alice!billing@example.com"


def test_migration_0028_to_0029_adds_nullable_valid_until_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0028->0029 で auth_users.valid_until を追加し、既存行が NULL で往復できることを検証する。"""
    db_path = tmp_path / "migration_0029.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    # Arrange: 0028 時点で既存ユーザーを作成
    command.upgrade(cfg, "0028_corporation_key")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('v1', 'vendor@example.com', NULL, 'ベンダー', 'vendor', NULL, "
                    "'active', 'scrypt$dummy', '2026-11-26T00:00:00+00:00', "
                    "'2026-11-26T00:00:00+00:00')"
                )
            )
    finally:
        engine.dispose()

    # Act: 0029 へアップグレード
    command.upgrade(cfg, "0029_auth_user_valid_until")

    # Assert: 既存レコードは valid_until IS NULL で FK 整合性を保つ
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.connect() as conn:
            row = (
                conn.execute(sa.text("SELECT id, valid_until FROM auth_users WHERE id = 'v1'"))
                .mappings()
                .one()
            )
            assert row["valid_until"] is None
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_mid.dispose()

    # Act: downgrade -> head 往復
    command.downgrade(cfg, "0028_corporation_key")
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(auth_users)").mappings().all()
            }
            assert "valid_until" in cols
            assert "must_change_password" in cols
            assert "token_version" in cols
    finally:
        engine_after.dispose()


def test_migration_0029_to_0030_adds_must_change_password_default_false_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0029->0030 で must_change_password を追加し、既存行が False で往復できることを検証する。"""
    db_path = tmp_path / "migration_0030.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    # Arrange: 0029 時点で既存ユーザーを作成
    command.upgrade(cfg, "0029_auth_user_valid_until")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('v1', 'vendor@example.com', NULL, 'ベンダー', 'vendor', NULL, "
                    "'active', 'scrypt$dummy', '2026-11-26T00:00:00+00:00', "
                    "'2026-11-26T00:00:00+00:00')"
                )
            )
    finally:
        engine.dispose()

    # Act: 0030 へアップグレード
    command.upgrade(cfg, "0030_must_change_password")

    # Assert: 既存レコードは must_change_password == 0 (False) で FK 整合性を保つ
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.connect() as conn:
            row = (
                conn.execute(
                    sa.text(
                        "SELECT id, must_change_password, token_version "
                        "FROM auth_users WHERE id = 'v1'"
                    )
                )
                .mappings()
                .one()
            )
            assert bool(row["must_change_password"]) is False
            assert int(row["token_version"]) == 0
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_mid.dispose()

    # Act: downgrade -> head 往復
    command.downgrade(cfg, "0029_auth_user_valid_until")
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(auth_users)").mappings().all()
            }
            assert "must_change_password" in cols
            assert "token_version" in cols
    finally:
        engine_after.dispose()


def test_migration_0030_to_0031_adds_corp_viewer_checks_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0030->0031 の CHECK 制約更新と往復マイグレーションを検証する。"""
    db_path = tmp_path / "migration_0031.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0030_must_change_password")
    command.upgrade(cfg, "0031_corp_viewer_role")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP01', 'corporation', '法人1', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'viewer1', '閲覧者', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, valid_to, "
                    "revoked_at, granted_by, granted_at) "
                    "VALUES ('ra-1', 'u1', 'tenant_viewer', 'tenant', 'corp-1', "
                    "'2026-12-01T00:00:00+00:00', NULL, NULL, NULL, '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO tenant_permission_audit_logs "
                    "(id, tenant_id, actor_user_id, target_user_id, action, permission, "
                    "target_scope, store_id, conditions, reason, occurred_at) "
                    "VALUES ('log-1', 'corp-1', 'u1', 'u1', 'grant', 'corporation_viewer', "
                    "'corporation', NULL, '{}', 'test', '2026-12-01T00:00:00+00:00')"
                )
            )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine.dispose()

    command.downgrade(cfg, "0030_must_change_password")
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            assert (
                conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM auth_role_assignments WHERE role = 'tenant_viewer'"
                    )
                ).scalar_one()
                == 0
            )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()


def test_migration_0031_to_0032_statutory_posts_unique_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0031->0032 で tenant_statutory_posts の部分一意制約と往復マイグレーションを検証する。"""
    db_path = tmp_path / "migration_0032.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0031_corp_viewer_role")
    command.upgrade(cfg, "0032_statutory_posts")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP01', 'corporation', '法人1', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'user1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO staff (id, corporation_id, user_id, family_name, given_name, "
                    "contact, active) VALUES ('s1', 'corp-1', 'u1', '職員', '一', NULL, 1)"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO tenant_statutory_posts "
                    "(id, tenant_id, post_type, scope_type, store_id, staff_id, user_id, "
                    "valid_from, valid_to, appointed_by, appointed_at, ended_by, ended_at) "
                    "VALUES ('p1', 'corp-1', 'security_officer', 'corporation', NULL, 's1', 'u1', "
                    "'2026-12-01', NULL, 'u1', '2026-12-01T00:00:00+00:00', NULL, NULL)"
                )
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO tenant_statutory_posts "
                        "(id, tenant_id, post_type, scope_type, store_id, staff_id, user_id, "
                        "valid_from, valid_to, appointed_by, appointed_at, ended_by, ended_at) "
                        "VALUES ('p2', 'corp-1', 'security_officer', 'corporation', NULL, "
                        "'s1', 'u1', '2026-12-02', NULL, 'u1', '2026-12-02T00:00:00+00:00', "
                        "NULL, NULL)"
                    )
                )
    finally:
        engine.dispose()

    command.downgrade(cfg, "0031_corp_viewer_role")
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            assert (
                conn.execute(sa.text("SELECT COUNT(*) FROM tenant_statutory_posts")).scalar_one()
                == 0
            )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()


def test_migration_0032_to_0033_perm_dates_and_templates_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0032->0033 で権限日付期間と拡張職種キー制約の往復マイグレーションを検証する。"""
    db_path = tmp_path / "migration_0033.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0032_statutory_posts")
    command.upgrade(cfg, "0033_perm_dates_and_templates")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP01', 'corporation', '法人1', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO tenant_job_titles "
                    "(id, tenant_id, name, system_key, default_operations, created_at, updated_at) "
                    "VALUES ('jt-1', 'corp-1', '栄養士', 'dietitian', "
                    "'[\"medication_history_read\"]', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00'), "
                    "('jt-2', 'corp-1', '調剤アシスタント', 'dispensing_assistant', "
                    "'[\"medication_history_read\"]', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(tenant_operation_permissions)")
                .mappings()
                .all()
            }
            assert {"valid_from", "valid_to"} <= cols
    finally:
        engine.dispose()

    command.downgrade(cfg, "0032_statutory_posts")
    command.upgrade(cfg, "head")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()


def test_migration_0033_to_0034_removes_staff_relation_role_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0033->0034 で staff_relation_revisions.role 削除と往復マイグレーションを検証する。"""
    db_path = tmp_path / "migration_0034.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0033_perm_dates_and_templates")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP01', 'corporation', '法人1', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u-1', NULL, 'staff1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO staff "
                    "(id, user_id, corporation_id, family_name, given_name, active) "
                    "VALUES ('st-1', 'u-1', 'corp-1', '山田', '太郎', 1)"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            # store_id IS NOT NULL（店舗配属）と store_id IS NULL（所属契約）の両方を挿入
            conn.execute(
                sa.text(
                    "INSERT INTO staff_relation_revisions "
                    "(relation_id, recorded_at, staff_id, category, valid_from, valid_to, "
                    "store_id, role, recorded_by) "
                    "VALUES "
                    "('rel-assign', '2026-12-01T00:00:00+00:00', 'st-1', 'regular', '2026-12-01', "
                    "NULL, 'store-1', '薬剤師', 'u-1'), "
                    "('rel-contract', '2026-12-01T00:00:00+00:00', 'st-1', 'full_time', "
                    "'2026-12-01', NULL, NULL, NULL, 'u-1')"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0034_remove_staff_relation_role")
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(staff_relation_revisions)")
                .mappings()
                .all()
            }
            assert "role" not in cols
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_mid.dispose()

    # downgrade -> upgrade 往復（store_id IS NOT NULL 行があっても失敗しないこと）
    command.downgrade(cfg, "0033_perm_dates_and_templates")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(staff_relation_revisions)")
                .mappings()
                .all()
            }
            assert "role" in cols
            roles = {
                str(row[0]): row[1]
                for row in conn.execute(
                    sa.text("SELECT relation_id, role FROM staff_relation_revisions")
                ).all()
            }
            assert roles["rel-assign"] == "未設定"
            assert roles["rel-contract"] is None
    finally:
        engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(staff_relation_revisions)")
                .mappings()
                .all()
            }
            assert "role" not in cols
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()


def test_migration_0035_to_0036_upgrade_and_downgrade(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    db_path = tmp_path / "migration_0036.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0035_vendor_default_job_titles")
    engine_before = create_app_engine(str(db_path))
    try:
        with engine_before.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, address, status, usage_status, "
                    "created_at, updated_at) "
                    "VALUES ('c1', 'corp-c1', 'corporation', '法人A', '東京都', "
                    "'active', 'active', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at) VALUES "
                    "('u-vendor', 'v@example.com', NULL, 'V', 'vendor', NULL, "
                    "'active', 'scrypt$d', '2026-12-01T00:00:00+00:00', "
                    "'2026-12-01T00:00:00+00:00'), "
                    "('u-tenant', NULL, 't1', 'T', 'tenant', 'c1', "
                    "'active', 'scrypt$d', '2026-12-01T00:00:00+00:00', "
                    "'2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) VALUES "
                    "('r1', 'u-vendor', 'vendor_admin', 'vendor', NULL, "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00'), "
                    "('r2', 'u-tenant', 'tenant_admin', 'tenant', 'c1', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
    finally:
        engine_before.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
            rows = conn.execute(
                sa.text("SELECT id FROM auth_role_assignments ORDER BY id")
            ).fetchall()
            assert [r[0] for r in rows] == ["r1", "r2"]
    finally:
        engine_after.dispose()

    command.downgrade(cfg, "0035_vendor_default_job_titles")
    command.upgrade(cfg, "head")


def test_auth_role_assignments_enforces_single_affiliation_composite_fk(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """TC-04: DB 直接 INSERT でも所属スコープ・所属テナント不一致のロール付与を拒否する。"""
    db_path = tmp_path / "composite_fk.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))
    command.upgrade(cfg, "head")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, address, status, usage_status, "
                    "created_at, updated_at) VALUES "
                    "('c1', 'corp-c1', 'corporation', '法人A', '東京都', 'active', 'active', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00'), "
                    "('c2', 'corp-c2', 'corporation', '法人B', '大阪府', 'active', 'active', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at) VALUES "
                    "('u-vendor', 'v@example.com', NULL, 'V', 'vendor', NULL, "
                    "'active', 'scrypt$d', '2026-12-01T00:00:00+00:00', "
                    "'2026-12-01T00:00:00+00:00'), "
                    "('u-tenant', NULL, 't1', 'T', 'tenant', 'c1', "
                    "'active', 'scrypt$d', '2026-12-01T00:00:00+00:00', "
                    "'2026-12-01T00:00:00+00:00')"
                )
            )

        # 1. vendor ユーザーへ tenant ロール付与は拒否される
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) VALUES "
                    "('bad-1', 'u-vendor', 'tenant_admin', 'tenant', 'c1', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )

        # 2. tenant ユーザーへ vendor ロール付与は拒否される
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) VALUES "
                    "('bad-2', 'u-tenant', 'vendor_member', 'vendor', NULL, "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )

        # 3. 別テナントのロール付与は拒否される
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) VALUES "
                    "('bad-3', 'u-tenant', 'tenant_viewer', 'tenant', 'c2', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )

        # 4. 所属一致のロール付与は成功する
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) VALUES "
                    "('ok-1', 'u-vendor', 'vendor_admin', 'vendor', NULL, "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00'), "
                    "('ok-2', 'u-tenant', 'tenant_admin', 'tenant', 'c1', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
    finally:
        engine.dispose()


def test_migration_0036_to_0037_drops_staff_schedule_grants(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0037 マイグレーションで staff_schedule_grants / revocations が削除されること。"""
    db_path = tmp_path / "migration_0037.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0036_auth_role_assignments_composite_fk")
    engine_before = create_app_engine(str(db_path))
    try:
        with engine_before.connect() as conn:
            tables_before = set(sa.inspect(conn).get_table_names())
            assert "staff_schedule_grants" in tables_before
            assert "staff_schedule_revocations" in tables_before
    finally:
        engine_before.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            tables_after = set(sa.inspect(conn).get_table_names())
            assert "staff_schedule_grants" not in tables_after
            assert "staff_schedule_revocations" not in tables_after
    finally:
        engine_after.dispose()


def test_migration_0037_to_0038_adds_cancelled_default_false_and_roundtrips(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    """0037->0038 で cancelled が既定 false で追加され、旧データが有効扱いとなることを検証する。"""
    db_path = tmp_path / "migration_0038.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))  # type: ignore[attr-defined]
    monkeypatch.delenv("DATABASE_URL", raising=False)  # type: ignore[attr-defined]
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0037_drop_staff_schedule_grants")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP01', 'corporation', '法人1', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u-1', NULL, 'staff1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO staff "
                    "(id, user_id, corporation_id, family_name, given_name, active) "
                    "VALUES ('st-1', 'u-1', 'corp-1', '山田', '太郎', 1)"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO staff_relation_revisions "
                    "(relation_id, recorded_at, staff_id, category, valid_from, valid_to, "
                    "store_id, recorded_by) "
                    "VALUES "
                    "('rel-assign', '2026-12-01T00:00:00+00:00', 'st-1', 'regular', '2026-12-01', "
                    "NULL, 'store-1', 'u-1'), "
                    "('rel-contract', '2026-12-01T00:00:00+00:00', 'st-1', 'full_time', "
                    "'2026-12-01', NULL, NULL, 'u-1')"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0038_staff_relation_cancellation")
    engine_mid = create_app_engine(str(db_path))
    try:
        with engine_mid.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(staff_relation_revisions)")
                .mappings()
                .all()
            }
            assert "cancelled" in cols
            rows = conn.execute(
                sa.text("SELECT relation_id, cancelled FROM staff_relation_revisions")
            ).all()
            assert {str(row[0]): bool(row[1]) for row in rows} == {
                "rel-assign": False,
                "rel-contract": False,
            }
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_mid.dispose()

    command.downgrade(cfg, "0037_drop_staff_schedule_grants")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            cols = {
                row["name"]
                for row in conn.exec_driver_sql("PRAGMA table_info(staff_relation_revisions)")
                .mappings()
                .all()
            }
            assert "cancelled" not in cols
    finally:
        engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            rows = conn.execute(sa.text("SELECT cancelled FROM staff_relation_revisions")).all()
            assert {bool(row[0]) for row in rows} == {False}
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    finally:
        engine_after.dispose()


def test_migration_0059_care_patient_status_filters_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """患者頭書きの既存行、追加列の保存、往復移行を検証する。"""
    db_path = tmp_path / "migration_0059.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))
    before = "0058_care_medications_search"
    after = "0059_care_patient_status_filters"
    values = {
        "primary_pharmacist_consent_store_id": "store-1",
        "primary_pharmacist_consent_from": "2027-01-01",
        "primary_pharmacist_consent_to": "2027-01-15",
        "specific_management_target": True,
        "specific_management_valid_from": "2027-01-15",
        "specific_management_valid_to": "2027-01-16",
    }
    defaults = (None, None, None, False, None, None)

    command.upgrade(cfg, before)
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP59', 'corporation', '移行薬局', '代表', '東京都', "
                    "'active', 'active', '2027-01-15T00:00:00Z', '2027-01-15T00:00:00Z')"
                )
            )
            profiles = sa.Table("care_patient_profiles", sa.MetaData(), autoload_with=conn)
            conn.execute(
                profiles.insert().values(
                    tenant_id="corp-1", patient_id="patient-1", allergies=[], adverse_reactions=[]
                )
            )
            assert set(values).isdisjoint(profiles.c.keys())
        command.upgrade(cfg, after)
        with engine.begin() as conn:
            profiles = sa.Table("care_patient_profiles", sa.MetaData(), autoload_with=conn)
            query = sa.select(*(profiles.c[name] for name in values))
            assert tuple(conn.execute(query).one()) == defaults
            conn.execute(profiles.update().values(**values))
            assert tuple(conn.execute(query).one()) == tuple(values.values())
        command.downgrade(cfg, before)
        with engine.connect() as conn:
            profiles = sa.Table("care_patient_profiles", sa.MetaData(), autoload_with=conn)
            assert set(values).isdisjoint(profiles.c.keys())
            assert conn.execute(sa.select(profiles.c.patient_id)).scalar_one() == "patient-1"
        command.upgrade(cfg, after)
        with engine.connect() as conn:
            assert tuple(conn.execute(query).one()) == defaults
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()


def test_migration_0060_care_event_profile_snapshot_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """既存行の維持と頭書きスナップショット列の追加・削除を検証する。"""
    db_path = tmp_path / "migration_0060.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))
    before = "0059_care_patient_status_filters"
    after = "0060_care_event_profile_snapshot"
    snapshot = {
        "allergies": ["花粉"],
        "adverse_reactions": ["眠気"],
        "concomitant_medications": [{"brand_name": "併用薬"}],
        "has_ongoing_precaution": True,
        "captured_at": "2026-12-27T01:10:00Z",
    }
    command.upgrade(cfg, before)
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP58', 'corporation', '移行薬局', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'user1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_profiles "
                    "(tenant_id, patient_id, allergies, adverse_reactions) "
                    "VALUES ('corp-1', 'p1', '[]', '[]')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_events "
                    "(id, tenant_id, patient_id, store_id, event_type_id, event_type_name, "
                    "occurred_at, created_at, created_by, checklist, nsips_change_policy, version, "
                    "reference_at_utc, created_at_utc) "
                    "VALUES ('ev1', 'corp-1', 'p1', 'store-1', 'prescription', '処方箋受付', "
                    "'2026-12-27T10:00:00+09:00', '2026-12-27T10:05:00+09:00', 'u1', "
                    "'[]', 'reopen', 1, "
                    "'2026-12-27T01:00:00.000000Z', '2026-12-27T01:05:00.000000Z')"
                )
            )
        for revision in (after, before, after):
            if revision == before:
                command.downgrade(cfg, before)
            else:
                command.upgrade(cfg, after)
            with engine.begin() as conn:
                events = sa.Table("care_events", sa.MetaData(), autoload_with=conn)
                assert conn.execute(sa.select(events.c.id)).scalar_one() == "ev1"
                if revision == before:
                    assert "clinical_profile_snapshot" not in events.c
                else:
                    column = events.c.clinical_profile_snapshot
                    assert conn.execute(sa.select(column.is_(None))).scalar_one()
                    conn.execute(events.update().values(clinical_profile_snapshot=snapshot))
                    assert conn.execute(sa.select(column)).scalar_one() == snapshot
                assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()


def test_migration_0061_nsips_csv_import_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """既存行への公開キー採番・外部ID表の追加・削除と一意制約を検証する。"""
    db_path = tmp_path / "migration_0061.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))
    before = "0060_care_event_profile_snapshot"
    after = "0061_nsips_csv_import"
    command.upgrade(cfg, before)
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, status, "
                    "usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'CORP61', 'corporation', '移行薬局', '代表', '東京都', "
                    "'active', 'active', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES ('u1', NULL, 'user1', '職員1', 'tenant', 'corp-1', 'active', "
                    "'scrypt$dummy', '2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO stores "
                    "(id, corporation_id, name, business_status, system_input_status, "
                    "created_at, updated_at) "
                    "VALUES ('store-1', 'corp-1', '本店', 'open', 'enabled', "
                    "'2026-12-01T00:00:00+00:00', '2026-12-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_profiles "
                    "(tenant_id, patient_id, allergies, adverse_reactions) "
                    "VALUES ('corp-1', 'p1', '[]', '[]')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_events "
                    "(id, tenant_id, patient_id, store_id, event_type_id, event_type_name, "
                    "occurred_at, created_at, created_by, checklist, nsips_change_policy, version, "
                    "reference_at_utc, created_at_utc) "
                    "VALUES ('ev1', 'corp-1', 'p1', 'store-1', 'prescription', '処方箋受付', "
                    "'2026-12-27T10:00:00+09:00', '2026-12-27T10:05:00+09:00', 'u1', "
                    "'[]', 'reopen', 1, "
                    "'2026-12-27T01:00:00.000000Z', '2026-12-27T01:05:00.000000Z')"
                )
            )
        command.upgrade(cfg, after)
        with engine.begin() as conn:
            events = sa.Table("care_events", sa.MetaData(), autoload_with=conn)
            assert "public_ref" in events.c
            assert "source_content_hash" in events.c
            public_ref = conn.execute(
                sa.select(events.c.public_ref).where(events.c.id == "ev1")
            ).scalar_one()
            assert isinstance(public_ref, str) and public_ref.startswith("cev_")
            assert (
                conn.execute(
                    sa.select(events.c.source_content_hash).where(events.c.id == "ev1")
                ).scalar_one()
                is None
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-1', 'store-1', 'insurance', '123456', '78901234', 'p1', "
                    "'2026-12-27T01:00:00+00:00')"
                )
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO care_patient_external_ids "
                        "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                        "VALUES ('corp-1', 'store-1', 'insurance', '123456', '78901234', 'p1', "
                        "'2026-12-27T01:00:00+00:00')"
                    )
                )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO care_patient_external_ids "
                        "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                        "VALUES ('corp-1', 'store-1', 'unknown', 'x', 'y', 'p1', "
                        "'2026-12-27T01:00:00+00:00')"
                    )
                )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        command.downgrade(cfg, before)
        with engine.begin() as conn:
            events = sa.Table("care_events", sa.MetaData(), autoload_with=conn)
            assert "public_ref" not in events.c
            assert "source_content_hash" not in events.c
            remaining = conn.execute(
                sa.text("SELECT name FROM sqlite_master WHERE name = 'care_patient_external_ids'")
            ).all()
            assert remaining == []
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        command.upgrade(cfg, after)
        with engine.begin() as conn:
            events = sa.Table("care_events", sa.MetaData(), autoload_with=conn)
            assert (
                conn.execute(
                    sa.select(events.c.public_ref).where(events.c.id == "ev1")
                ).scalar_one()
                is not None
            )
            assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        engine.dispose()
