"""#260 法人職種・既定権限・直接操作権限・監査記録および旧ロール非自動付与の統合テスト。"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.auth.primitives import PlainPassword
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


@pytest.fixture
def access_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "tenant_access.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    return db_path


def _login(client: TestClient, tenant_id: str, login_id: str = "admin") -> int:
    res = client.post(
        "/api/auth/login",
        json={
            "scope_type": "tenant",
            "tenant_id": tenant_id,
            "login_id": login_id,
            "password": _PASSWORD,
        },
    )
    if res.status_code == 200 and res.json()["user"].get("must_change_password"):
        changed = client.post(
            "/api/auth/change-password",
            json={
                "current_password": _PASSWORD,
                "new_password": f"{_PASSWORD}Changed1",
            },
        )
        assert changed.status_code == 200, changed.text
    return cast(int, res.status_code)


def test_tc01_job_titles_defaults_and_staff_registration_confirmation(access_db: Path) -> None:
    """TC-01: 初期職種（薬剤師・事務）確認、新規職種（栄養士）追加、確認後の個人権限保存。"""
    app = create_app(Settings(database_path=str(access_db)))
    today = datetime.now(JAPAN_TIME).date()
    with TestClient(app, headers=_HEADERS) as client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店", "corp-a", effective_from=today)
        ).id
        assert _login(client, "corp-a") == 200

        titles_res = client.get("/api/tenant/access/job-titles")
        assert titles_res.status_code == 200
        by_key = {item["system_key"]: item for item in titles_res.json()}
        assert by_key["pharmacist"]["name"] == "薬剤師"
        assert by_key["pharmacist"]["default_operations"] == [
            "medication_history_read",
            "medication_history_write",
            "personal_settings_manage",
        ]
        assert by_key["clerk"]["name"] == "事務"
        assert by_key["clerk"]["default_operations"] == ["medication_history_read"]
        assert by_key["dietitian"]["name"] == "栄養士"
        assert by_key["dispensing_assistant"]["name"] == "調剤アシスタント"

        created_jt = client.post(
            "/api/tenant/access/job-titles",
            json={
                "name": "登録販売者",
                "default_operations": ["medication_history_read", "personal_settings_manage"],
            },
        )
        assert created_jt.status_code == 201, created_jt.text
        jt_id = created_jt.json()["id"]

        # 同名職種は重複エラー。
        dup = client.post(
            "/api/tenant/access/job-titles",
            json={"name": "登録販売者", "default_operations": ["medication_history_read"]},
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == "DUPLICATE_JOB_TITLE_NAME"

        # 管理者確認後の個人操作権限付きでスタッフを登録する。
        staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "高橋",
                "given_name": "美咲",
                "login_id": "seller-01",
                "password": _PASSWORD,
                "admin_role": "none",
                "job_title_id": jt_id,
                "initial_permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                    },
                    {
                        "operation": "personal_settings_manage",
                        "target_scope": "self",
                    },
                ],
            },
        )
        assert staff.status_code == 201, staff.text
        user_id = staff.json()["user_id"]

        account = client.get(f"/api/tenant/access/accounts/{user_id}")
        assert account.status_code == 200
        body = account.json()
        assert body["job_title_id"] == jt_id
        assert body["job_title_name"] == "登録販売者"
        perm_tuples = {
            (p["operation"], p["target_scope"], p["store_id"]) for p in body["permissions"]
        }
        assert perm_tuples == {
            ("medication_history_read", "store", store_a),
            ("personal_settings_manage", "self", None),
        }


def test_tc02_job_title_default_update_preserves_saved_permissions_and_applies_explicitly(
    access_db: Path,
) -> None:
    """TC-02: 職種既定値変更だけでは既存権限を維持し、明示的な別操作後にのみ更新される。"""
    app = create_app(Settings(database_path=str(access_db)))
    today = datetime.now(JAPAN_TIME).date()
    with TestClient(app, headers=_HEADERS) as client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店", "corp-a", effective_from=today)
        ).id
        assert _login(client, "corp-a") == 200

        titles = client.get("/api/tenant/access/job-titles").json()
        clerk_jt = next(item for item in titles if item["system_key"] == "clerk")
        staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "鈴木",
                "given_name": "一郎",
                "login_id": "clerk-01",
                "password": _PASSWORD,
                "job_title_id": clerk_jt["id"],
                "initial_permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                    }
                ],
            },
        )
        assert staff.status_code == 201
        user_id = staff.json()["user_id"]
        assert (
            client.post(
                f"/api/tenant/staff/{staff.json()['id']}/qualifications",
                json={
                    "kind": "保険薬剤師",
                    "identifier": "INS-SYNC",
                    "experience_years": "3",
                    "valid_from": "2020-01-01",
                },
            ).status_code
            == 201
        )

        # 職種の既定権限を変更する。
        updated_jt = client.patch(
            f"/api/tenant/access/job-titles/{clerk_jt['id']}",
            json={
                "name": "事務",
                "default_operations": ["medication_history_read", "medication_history_write"],
            },
        )
        assert updated_jt.status_code == 200

        # 既存スタッフの保存済み権限はまだ変わらない。
        before_apply = client.get(f"/api/tenant/access/accounts/{user_id}").json()
        assert [p["operation"] for p in before_apply["permissions"]] == ["medication_history_read"]

        # 明示的な別操作で既存アカウントへ反映する。
        applied = client.post(
            f"/api/tenant/access/job-titles/{clerk_jt['id']}/apply-defaults",
            json={"target_user_ids": [user_id], "store_ids": [store_a]},
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["updated_user_ids"] == [user_id]
        assert applied.json()["granted_count"] == 1

        after_apply = client.get(f"/api/tenant/access/accounts/{user_id}").json()
        assert {(p["operation"], p["store_id"]) for p in after_apply["permissions"]} == {
            ("medication_history_read", store_a),
            ("medication_history_write", store_a),
        }


def test_tc03_corp_and_store_admin_grant_revoke_and_audit_logs(access_db: Path) -> None:
    """TC-03: 法人管理者・店舗管理者による付与・取消と監査記録照会。"""
    app = create_app(Settings(database_path=str(access_db)))
    today = datetime.now(JAPAN_TIME).date()
    with (
        TestClient(app, headers=_HEADERS) as corp_admin,
        TestClient(app, headers=_HEADERS) as store_admin,
    ):
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店", "corp-a", effective_from=today)
        ).id
        assert _login(corp_admin, "corp-a") == 200

        sa_res = corp_admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "店舗",
                "given_name": "管理者",
                "login_id": "store-admin-a",
                "password": _PASSWORD,
            },
        )
        assert sa_res.status_code == 201
        sa_uid = sa_res.json()["user_id"]

        user_res = corp_admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "一般",
                "given_name": "太郎",
                "login_id": "general-a",
                "password": _PASSWORD,
            },
        )
        assert user_res.status_code == 201
        general_uid = user_res.json()["user_id"]
        general_sid = user_res.json()["id"]
        assert (
            corp_admin.post(
                f"/api/tenant/staff/{general_sid}/qualifications",
                json={
                    "kind": "保険薬剤師",
                    "identifier": "INS-TC03",
                    "experience_years": "3",
                    "valid_from": "2020-01-01",
                },
            ).status_code
            == 201
        )

        grant_sa = corp_admin.put(f"/api/tenant/access/accounts/{sa_uid}/store-admins/{store_a}")
        assert grant_sa.status_code == 200
        assert grant_sa.json()["admin_tier"] == "store_admin"

        # 店舗管理者が A 店内の操作権限を付与・取消する。
        assert _login(store_admin, "corp-a", "store-admin-a") == 200
        granted = store_admin.post(
            f"/api/tenant/access/accounts/{general_uid}/permissions/grant",
            json={
                "operation": "medication_history_confirm",
                "target_scope": "store",
                "store_id": store_a,
            },
        )
        assert granted.status_code == 200, granted.text
        assert granted.json()["permissions"][0]["conditions"] == {
            "requires_valid_insurance_pharmacist": True
        }

        revoked = store_admin.post(
            f"/api/tenant/access/accounts/{general_uid}/permissions/revoke",
            json={
                "operation": "medication_history_confirm",
                "target_scope": "store",
                "store_id": store_a,
            },
        )
        assert revoked.status_code == 200
        assert revoked.json()["permissions"] == []

        logs = store_admin.get(
            "/api/tenant/access/audit-logs",
            params={"target_user_id": general_uid},
        )
        assert logs.status_code == 200
        entries = logs.json()
        entry_tuples = [
            (e["action"], e["permission"], e["target_scope"], e["store_id"]) for e in entries
        ]
        assert entry_tuples == [
            ("revoke", "medication_history_confirm", "store", store_a),
            ("grant", "medication_history_confirm", "store", store_a),
        ]
        assert all(e["actor_user_id"] == sa_uid and e["occurred_at"] for e in entries)


def test_tc04_out_of_scope_general_user_and_cross_tenant_rejected_without_disclosure(
    access_db: Path,
) -> None:
    """TC-04: 範囲外・店舗一般利用者・別法人による権限操作を拒否し状態不変・非開示を保つ。"""
    app = create_app(Settings(database_path=str(access_db)))
    today = datetime.now(JAPAN_TIME).date()
    with (
        TestClient(app, headers=_HEADERS) as admin_a,
        TestClient(app, headers=_HEADERS) as store_admin_a,
        TestClient(app, headers=_HEADERS) as general_a,
        TestClient(app, headers=_HEADERS) as admin_b,
    ):
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店", "corp-a", effective_from=today)
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("B店", "corp-a", effective_from=today)
        ).id
        assert _login(admin_a, "corp-a") == 200

        sa_uid = admin_a.post(
            "/api/tenant/staff",
            json={
                "family_name": "A店",
                "given_name": "管理者",
                "login_id": "store-admin-only-a",
                "password": _PASSWORD,
                "managed_store_ids": [store_a],
            },
        ).json()["user_id"]
        target_uid = admin_a.post(
            "/api/tenant/staff",
            json={
                "family_name": "対象",
                "given_name": "花子",
                "login_id": "target-a",
                "password": _PASSWORD,
            },
        ).json()["user_id"]

        assert _login(store_admin_a, "corp-a", "store-admin-only-a") == 200
        assert _login(general_a, "corp-a", "target-a") == 200
        assert _login(admin_b, "corp-b") == 200

        # A店店舗管理者がB店の操作・店舗設定変更・個人設定変更・職種追加を試行 -> すべて 403。
        assert (
            store_admin_a.post(
                f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
                json={
                    "operation": "medication_history_read",
                    "target_scope": "store",
                    "store_id": store_b,
                },
            ).status_code
            == 403
        )
        assert (
            store_admin_a.post(
                f"/api/tenant/access/accounts/{sa_uid}/permissions/grant",
                json={
                    "operation": "store_settings_manage",
                    "target_scope": "store",
                    "store_id": store_a,
                },
            ).status_code
            == 403
        )
        assert (
            store_admin_a.post(
                f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
                json={"operation": "personal_settings_manage", "target_scope": "self"},
            ).status_code
            == 403
        )
        assert (
            store_admin_a.post(
                "/api/tenant/access/job-titles",
                json={"name": "勝手職種", "default_operations": []},
            ).status_code
            == 403
        )
        audit_b = store_admin_a.get("/api/tenant/access/audit-logs", params={"store_id": store_b})
        assert audit_b.status_code == 403

        # 店舗一般利用者による権限操作・一覧照会 -> 403。
        assert (
            general_a.post(
                f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
                json={
                    "operation": "medication_history_read",
                    "target_scope": "store",
                    "store_id": store_a,
                },
            ).status_code
            == 403
        )
        assert general_a.get("/api/tenant/access/accounts").status_code == 403
        assert general_a.get("/api/tenant/access/audit-logs").status_code == 403

        # 法人B管理者による法人A対象ユーザー・店舗への操作 -> 404（非開示）。
        cross_get = admin_b.get(f"/api/tenant/access/accounts/{target_uid}")
        assert cross_get.status_code == 404
        cross_grant = admin_b.post(
            f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": store_a,
            },
        )
        assert cross_grant.status_code == 404

        # 保存状態が変化していないことを確認する。
        target_state = admin_a.get(f"/api/tenant/access/accounts/{target_uid}").json()
        assert target_state["permissions"] == []
        assert target_state["managed_store_ids"] == []


def test_tc05_legacy_pharmacist_and_clerk_roles_not_auto_converted_on_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-05: 0024->0025 移行時に旧 pharmacist/clerk ロールをリセットし新権限を自動付与しない。"""
    db_path = tmp_path / "migration_0025.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0024_tenant_login_id")
    password_hash = ScryptPasswordHasher().hash(PlainPassword(_PASSWORD)).value
    stamp = datetime(2026, 11, 26, 0, 0, tzinfo=UTC).isoformat()

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, category, name, representative_name, address, status, usage_status, "
                    "created_at, updated_at) "
                    "VALUES ('corp-legacy', 'corporation', '移行薬局', '代表', '', 'active', "
                    "'active', :ts, :ts)"
                ),
                {"ts": stamp},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at) "
                    "VALUES "
                    "('u-admin', NULL, 'legacy-admin', '法人管理者', 'tenant', 'corp-legacy', "
                    "'active', :pw, :ts, :ts), "
                    "('u-pharm', NULL, 'legacy-pharm', '旧薬剤師', 'tenant', 'corp-legacy', "
                    "'active', :pw, :ts, :ts), "
                    "('u-clerk', NULL, 'legacy-clerk', '旧事務', 'tenant', 'corp-legacy', "
                    "'active', :pw, :ts, :ts)"
                ),
                {"pw": password_hash, "ts": stamp},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_role_assignments "
                    "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) "
                    "VALUES "
                    "('r-admin', 'u-admin', 'tenant_admin', 'tenant', 'corp-legacy', :ts, :ts), "
                    "('r-pharm', 'u-pharm', 'pharmacist', 'tenant', 'corp-legacy', :ts, :ts), "
                    "('r-clerk', 'u-clerk', 'clerk', 'tenant', 'corp-legacy', :ts, :ts)"
                ),
                {"ts": stamp},
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")

    with closing(sqlite3.connect(db_path)) as db:
        roles = db.execute("SELECT user_id, role FROM auth_role_assignments").fetchall()
        assert roles == [("u-admin", "tenant_admin")]
        assert db.execute("SELECT count(*) FROM tenant_operation_permissions").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM tenant_store_admins").fetchone() == (0,)

    app = create_app(Settings(database_path=str(db_path)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-legacy", "legacy-pharm") == 200
        pharm_access = client.get("/api/tenant/access/me")
        assert pharm_access.status_code == 200
        assert pharm_access.json()["admin_tier"] == "store_user"
        assert pharm_access.json()["permissions"] == []

        assert _login(client, "corp-legacy", "legacy-clerk") == 200
        clerk_access = client.get("/api/tenant/access/me")
        assert clerk_access.status_code == 200
        assert clerk_access.json()["admin_tier"] == "store_user"
        assert clerk_access.json()["permissions"] == []


def test_sync_account_permissions_persists_condition_changes_with_audit(
    access_db: Path,
) -> None:
    app = create_app(Settings(database_path=str(access_db)))
    today = datetime.now(JAPAN_TIME).date()
    with TestClient(app, headers=_HEADERS) as client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店", "corp-a", effective_from=today)
        ).id
        assert _login(client, "corp-a") == 200
        staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "条件",
                "given_name": "変更",
                "login_id": "cond-sync-user",
                "password": _PASSWORD,
            },
        )
        assert staff.status_code == 201
        user_id = staff.json()["user_id"]
        assert (
            client.post(
                f"/api/tenant/staff/{staff.json()['id']}/qualifications",
                json={
                    "kind": "保険薬剤師",
                    "identifier": "INS-SYNC",
                    "experience_years": "3",
                    "valid_from": "2020-01-01",
                },
            ).status_code
            == 201
        )

        first_sync = client.post(
            f"/api/tenant/access/accounts/{user_id}/permissions/sync",
            json={
                "permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                        "conditions": {"channel": "web"},
                    },
                    {
                        "operation": "medication_history_confirm",
                        "target_scope": "store",
                        "store_id": store_a,
                    },
                ]
            },
        )
        assert first_sync.status_code == 200
        perms_before = {p["operation"]: p["conditions"] for p in first_sync.json()["permissions"]}
        assert perms_before["medication_history_read"] == {"channel": "web"}
        assert perms_before["medication_history_confirm"] == {
            "requires_valid_insurance_pharmacist": True
        }

        # 同一の正規化済み条件で再同期した場合は監査ログが増えないこと
        logs_before = client.get(f"/api/tenant/access/audit-logs?target_user_id={user_id}").json()
        noop_sync = client.post(
            f"/api/tenant/access/accounts/{user_id}/permissions/sync",
            json={
                "permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                        "conditions": {"channel": "web"},
                    },
                    {
                        "operation": "medication_history_confirm",
                        "target_scope": "store",
                        "store_id": store_a,
                        "conditions": {"requires_valid_insurance_pharmacist": True},
                    },
                ]
            },
        )
        assert noop_sync.status_code == 200
        logs_after_noop = client.get(
            f"/api/tenant/access/audit-logs?target_user_id={user_id}"
        ).json()
        assert len(logs_after_noop) == len(logs_before)

        # (operation, store_id) を保持したまま conditions を変更した場合は永続化・監査記録されること
        updated_sync = client.post(
            f"/api/tenant/access/accounts/{user_id}/permissions/sync",
            json={
                "permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                        "conditions": {"channel": "mobile"},
                    },
                    {
                        "operation": "medication_history_confirm",
                        "target_scope": "store",
                        "store_id": store_a,
                    },
                ]
            },
        )
        assert updated_sync.status_code == 200
        perms_after = {p["operation"]: p["conditions"] for p in updated_sync.json()["permissions"]}
        assert perms_after["medication_history_read"] == {"channel": "mobile"}

        fetched = client.get(f"/api/tenant/access/accounts/{user_id}")
        assert fetched.status_code == 200
        assert "email" in fetched.json()
        assert "valid_until" in fetched.json()
        fetched_perms = {p["operation"]: p["conditions"] for p in fetched.json()["permissions"]}
        assert fetched_perms["medication_history_read"] == {"channel": "mobile"}

        logs_after_update = client.get(
            f"/api/tenant/access/audit-logs?target_user_id={user_id}"
        ).json()
        read_logs = [
            log for log in logs_after_update if log["permission"] == "medication_history_read"
        ]
        assert len(read_logs) == 3
        latest_pair = {(log["action"], log["conditions"]["channel"]) for log in read_logs[:2]}
        assert latest_pair == {("revoke", "web"), ("grant", "mobile")}
        assert (read_logs[2]["action"], read_logs[2]["conditions"]["channel"]) == ("grant", "web")
