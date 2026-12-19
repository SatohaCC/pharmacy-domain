"""#261 店舗一覧・直接アクセス・営業状態・閉店休止閲覧オプションの統合テスト。"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    RegisterStoreInput,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
_PASSWORD = "TenantExample123!"
_VENDOR_PASSWORD = "VendorExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


@pytest.fixture
def store_access_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "store_access.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    engine = create_app_engine(str(db_path))
    stamp = AwareDatetime(datetime.now(UTC))
    try:
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            vendor = User.create_vendor_user(
                actor_id=UserId("vendor-admin-1"),
                user_id=UserId("vendor-admin-1"),
                email=UserEmail("vendor@example.com"),
                display_name=UserDisplayName("ベンダー管理者"),
                password_hash=ScryptPasswordHasher().hash(PlainPassword(_VENDOR_PASSWORD)),
                now=stamp,
                must_change_password=False,
            )
            uow.users.add(vendor)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-vendor-1"),
                    user=vendor,
                    role=RoleName.VENDOR_ADMIN,
                    scope=vendor.affiliation,
                    valid_from=stamp,
                    valid_to=None,
                    granted_at=stamp,
                    granted_by=None,
                )
            )
            uow.commit()
    finally:
        engine.dispose()
    return db_path


def _login_tenant(client: TestClient, tenant_id: str, login_id: str) -> int:
    for pw in (_PASSWORD, f"{_PASSWORD}Changed1"):
        res = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": tenant_id,
                "login_id": login_id,
                "password": pw,
            },
        )
        if res.status_code == 200:
            if res.json()["user"].get("must_change_password"):
                changed = client.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": pw,
                        "new_password": f"{_PASSWORD}Changed1",
                    },
                )
                assert changed.status_code == 200, changed.text
            return 200
    return cast(int, res.status_code)


def _login_vendor(client: TestClient) -> int:
    return cast(
        int,
        client.post(
            "/api/auth/login",
            json={
                "scope_type": "vendor",
                "email": "vendor@example.com",
                "password": _VENDOR_PASSWORD,
            },
        ).status_code,
    )


def test_migration_0025_to_0026_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mig_0026.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0025_tenant_permissions_and_job_titles")
    command.upgrade(cfg, "head")

    with closing(sqlite3.connect(db_path)) as db:
        row = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='tenant_store_view_options'"
        ).fetchone()
        assert row == ("tenant_store_view_options",)

    command.downgrade(cfg, "0025_tenant_permissions_and_job_titles")
    with closing(sqlite3.connect(db_path)) as db:
        row = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='tenant_store_view_options'"
        ).fetchone()
        assert row is None


def test_tc01_and_tc03_store_list_filtering_and_direct_access_denial(
    store_access_db: Path,
) -> None:
    """TC-01 / TC-03: ロール別・状態別の店舗一覧、配属分離、権限外・準備中止の拒否。"""
    app = create_app(Settings(database_path=str(store_access_db)))
    today = datetime.now(JAPAN_TIME).date()

    with TestClient(app, headers=_HEADERS) as client:
        # 法人Aに各営業状態の店舗を作成
        open_store = app.state.store_commands.register_store(
            RegisterStoreInput("営業店舗", "corp-a", effective_from=today, business_status="open")
        ).id
        prep_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "開設準備店舗", "corp-a", effective_from=today, business_status="preparing"
            )
        ).id
        closed_opt_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "閉店オプション有店舗", "corp-a", effective_from=today, business_status="closed"
            )
        ).id
        suspended_noopt_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "休止未契約店舗", "corp-a", effective_from=today, business_status="open"
            )
        ).id
        app.state.store_commands.change_business_status(
            suspended_noopt_store,
            ChangeStoreBusinessStatusInput("suspended", effective_date=today),
        )
        cancelled_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "準備中止店舗", "corp-a", effective_from=today, business_status="preparing"
            )
        ).id
        app.state.store_commands.change_business_status(
            cancelled_store,
            ChangeStoreBusinessStatusInput("preparation_cancelled", effective_date=today),
        )
        assigned_only_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "配属のみ店舗", "corp-a", effective_from=today, business_status="open"
            )
        ).id
        corp_b_store = app.state.store_commands.register_store(
            RegisterStoreInput("法人B店舗", "corp-b", effective_from=today, business_status="open")
        ).id

        # ベンダーで closed_opt_store に閲覧オプションを有効化
        assert _login_vendor(client) == 200
        opt_res = client.put(
            f"/api/stores/{closed_opt_store}/closed-view-option",
            json={"enabled": True},
        )
        assert opt_res.status_code == 200
        assert opt_res.json()["access_mode"] == "read_only"

        # 法人管理者でスタッフ・権限をセットアップ
        assert _login_tenant(client, "corp-a", "admin") == 200
        store_admin_staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "店舗",
                "given_name": "管理者",
                "login_id": "store-admin-01",
                "password": _PASSWORD,
            },
        ).json()
        store_user_staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "店舗",
                "given_name": "一般",
                "login_id": "store-user-01",
                "password": _PASSWORD,
            },
        ).json()
        client.post(
            "/api/tenant/staff",
            json={
                "family_name": "店舗",
                "given_name": "ゼロ",
                "login_id": "store-user-zero",
                "password": _PASSWORD,
            },
        )

        # 配属のみ店舗へは配属 (assignment) のみ行い、操作権限・店舗管理者権限は付与しない
        app_res = client.post(
            f"/api/tenant/staff/{store_user_staff['id']}/relations",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": assigned_only_store,
                "valid_from": today.isoformat(),
            },
        )
        assert app_res.status_code == 201

        # 店舗管理者に open_store の店舗管理者権限のみ付与
        assert (
            client.put(
                f"/api/tenant/access/accounts/{store_admin_staff['user_id']}/store-admins/{open_store}"
            ).status_code
            == 200
        )

        # 一般利用者に closed_opt_store の閲覧権限のみ付与（1件のみのケース）
        assert (
            client.post(
                f"/api/tenant/access/accounts/{store_user_staff['user_id']}/permissions/grant",
                json={
                    "operation": "medication_history_read",
                    "target_scope": "store",
                    "store_id": closed_opt_store,
                },
            ).status_code
            == 200
        )

        # 法人管理者: 条件充足の全自法人店舗のみ返り、準備中止・未契約休止・別法人は除外される
        corp_landing = client.get("/api/tenant/stores")
        assert corp_landing.status_code == 200
        corp_ids = {s["id"] for s in corp_landing.json()["stores"]}
        assert corp_ids == {open_store, prep_store, closed_opt_store, assigned_only_store}
        assert corp_landing.json()["recommended_route"] == "/tenant"

        # 店舗管理者: open_store 1件のみ → 自動遷移先が設定される
        assert _login_tenant(client, "corp-a", "store-admin-01") == 200
        sa_landing = client.get("/api/tenant/stores")
        assert sa_landing.status_code == 200
        assert [s["id"] for s in sa_landing.json()["stores"]] == [open_store]
        assert sa_landing.json()["recommended_route"] == f"/tenant/stores/{open_store}"

        # 一般利用者: 配属のみ店舗は含まれず、closed_opt_store (read_only) のみ
        assert _login_tenant(client, "corp-a", "store-user-01") == 200
        su_landing = client.get("/api/tenant/stores")
        assert su_landing.status_code == 200
        assert [s["id"] for s in su_landing.json()["stores"]] == [closed_opt_store]
        assert su_landing.json()["stores"][0]["access_mode"] == "read_only"
        assert su_landing.json()["recommended_route"] == f"/tenant/stores/{closed_opt_store}"

        # TC-03: 権限外・配属のみ・別法人・準備中止・未契約店舗への直接アクセスはすべて 403
        for denied_id in (
            open_store,
            assigned_only_store,
            corp_b_store,
            cancelled_store,
            suspended_noopt_store,
            "non-existent-store",
        ):
            res = client.get(f"/api/tenant/stores/{denied_id}")
            assert res.status_code == 403
            assert res.json()["code"] == "STORE_ACCESS_DENIED"
            assert "店舗" not in res.json()["detail"] or "営業店舗" not in res.text
            assert "法人B店舗" not in res.text
            assert "準備中止店舗" not in res.text

        # 0件の一般利用者
        assert _login_tenant(client, "corp-a", "store-user-zero") == 200
        zero_landing = client.get("/api/tenant/stores")
        assert zero_landing.status_code == 200
        assert zero_landing.json()["stores"] == []
        assert zero_landing.json()["empty_state_kind"] == "store_user_no_stores"


def test_tc04_and_tc05_closed_suspended_option_constraints_and_schedule_guards(
    store_access_db: Path,
) -> None:
    """TC-04 / TC-05: 閉店・休止店舗オプションの閲覧限定と編集系・未契約時の完全拒否。"""
    app = create_app(Settings(database_path=str(store_access_db)))
    today = datetime.now(JAPAN_TIME).date()

    with TestClient(app, headers=_HEADERS) as client:
        open_store = app.state.store_commands.register_store(
            RegisterStoreInput("営業店舗", "corp-a", effective_from=today, business_status="open")
        ).id
        closed_store = app.state.store_commands.register_store(
            RegisterStoreInput("閉店店舗", "corp-a", effective_from=today, business_status="closed")
        ).id
        cancelled_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "準備中止店舗", "corp-a", effective_from=today, business_status="preparing"
            )
        ).id
        app.state.store_commands.change_business_status(
            cancelled_store,
            ChangeStoreBusinessStatusInput("preparation_cancelled", effective_date=today),
        )

        # 営業中に営業時間更新権限と事前データを登録し、後続で閉店にする店舗も用意する
        closing_store = app.state.store_commands.register_store(
            RegisterStoreInput(
                "後日閉店店舗", "corp-a", effective_from=today, business_status="open"
            )
        ).id

        assert _login_tenant(client, "corp-a", "admin") == 200
        admin_staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "対象",
                "given_name": "薬剤師",
                "login_id": "target-pharm",
                "password": _PASSWORD,
            },
        ).json()
        target_uid = admin_staff["user_id"]

        # 営業中に店舗管理者権限・営業時間権限を付与し、1件保存しておく
        assert (
            client.put(
                f"/api/tenant/access/accounts/{target_uid}/store-admins/{closing_store}"
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
                json={
                    "operation": "store_settings_manage",
                    "target_scope": "store",
                    "store_id": closing_store,
                },
            ).status_code
            == 200
        )
        assert _login_tenant(client, "corp-a", "target-pharm") == 200
        assert (
            client.post(
                f"/api/tenant/stores/{closing_store}/schedule",
                json={
                    "data": {
                        "weekly": [
                            {"weekday": 1, "intervals": [{"start": "09:00", "end": "18:00"}]}
                        ]
                    }
                },
            ).status_code
            == 201
        )

        # closing_store を閉店に遷移し、両閉店店舗に閲覧オプションを有効化
        app.state.store_commands.change_business_status(
            closing_store, ChangeStoreBusinessStatusInput("closed", effective_date=today)
        )
        assert _login_vendor(client) == 200
        # 準備中止店舗へオプション有効化は 422 拒否
        bad_opt = client.put(
            f"/api/stores/{cancelled_store}/closed-view-option", json={"enabled": True}
        )
        assert bad_opt.status_code == 422
        assert bad_opt.json()["code"] == "INVALID_STORE_OPTION"

        for sid in (closed_store, closing_store):
            assert (
                client.put(
                    f"/api/stores/{sid}/closed-view-option", json={"enabled": True}
                ).status_code
                == 200
            )

        # TC-04: オプション有効の閉店店舗では閲覧権限のみ付与可能（編集系・店舗管理者は拒否）
        assert _login_tenant(client, "corp-a", "admin") == 200
        grant_read = client.post(
            f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": closed_store,
            },
        )
        assert grant_read.status_code == 200

        for forbidden_op in (
            "medication_history_write",
            "medication_history_confirm",
            "store_settings_manage",
        ):
            res = client.post(
                f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
                json={
                    "operation": forbidden_op,
                    "target_scope": "store",
                    "store_id": closed_store,
                },
            )
            assert res.status_code == 403
            assert res.json()["code"] == "STORE_READ_ONLY"

        sync_res = client.post(
            f"/api/tenant/access/accounts/{target_uid}/permissions/sync",
            json={
                "permissions": [
                    {
                        "operation": "medication_history_write",
                        "target_scope": "store",
                        "store_id": closed_store,
                    }
                ],
                "scope_store_id": closed_store,
            },
        )
        assert sync_res.status_code == 403

        sa_res = client.put(f"/api/tenant/access/accounts/{target_uid}/store-admins/{closed_store}")
        assert sa_res.status_code == 403
        assert sa_res.json()["code"] == "STORE_READ_ONLY"

        # 既存権限が変更されていないこと
        acc = client.get(f"/api/tenant/access/accounts/{target_uid}").json()
        assert {(p["operation"], p["store_id"]) for p in acc["permissions"]} == {
            ("store_settings_manage", closing_store),
            ("medication_history_read", closed_store),
        }

        # target-pharm で閉店店舗閲覧は許可（read_only）、営業時間保存は拒否
        assert _login_tenant(client, "corp-a", "target-pharm") == 200
        detail = client.get(f"/api/tenant/stores/{closed_store}")
        assert detail.status_code == 200
        assert detail.json()["access_mode"] == "read_only"
        assert detail.json()["can_edit"] is False

        assert client.get(f"/api/tenant/stores/{closing_store}/schedule").status_code == 200
        save_denied = client.post(
            f"/api/tenant/stores/{closing_store}/schedule",
            json={
                "data": {
                    "weekly": [{"weekday": 2, "intervals": [{"start": "10:00", "end": "17:00"}]}]
                }
            },
        )
        assert save_denied.status_code == 403
        assert save_denied.json()["code"] == "STORE_READ_ONLY"

        # TC-05: オプションを無効化すると一覧除外・直接アクセス・スケジュール閲覧すべて拒否
        assert _login_vendor(client) == 200
        for sid in (closed_store, closing_store):
            assert (
                client.put(
                    f"/api/stores/{sid}/closed-view-option", json={"enabled": False}
                ).status_code
                == 200
            )

        assert _login_tenant(client, "corp-a", "target-pharm") == 200
        assert client.get("/api/tenant/stores").json()["stores"] == []
        assert client.get(f"/api/tenant/stores/{closed_store}").status_code == 403
        assert client.get(f"/api/tenant/stores/{closing_store}/schedule").status_code == 403

        # 法人管理者でも未契約閉店店舗は一覧除外・直接アクセス拒否、オプション有効店舗でも編集は拒否
        # ただし閉店・未契約状態であっても既存の店舗管理者権限の取消は許可されること
        assert _login_tenant(client, "corp-a", "admin") == 200
        revoke_sa = client.delete(
            f"/api/tenant/access/accounts/{target_uid}/store-admins/{closing_store}"
        )
        assert revoke_sa.status_code == 200
        assert closing_store not in revoke_sa.json()["managed_store_ids"]

        corp_store_ids = [s["id"] for s in client.get("/api/tenant/stores").json()["stores"]]
        assert corp_store_ids == [open_store]
        assert client.get(f"/api/tenant/stores/{closed_store}").status_code == 403
        assert (
            client.post(
                f"/api/tenant/stores/{closing_store}/schedule",
                json={
                    "data": {
                        "weekly": [
                            {"weekday": 3, "intervals": [{"start": "09:00", "end": "18:00"}]}
                        ]
                    }
                },
            ).status_code
            == 403
        )


def test_open_store_with_read_only_system_input_status_blocks_writes(
    store_access_db: Path,
) -> None:
    app = create_app(Settings(database_path=str(store_access_db)))
    with TestClient(app, headers=_HEADERS) as client:
        store_commands = app.state.store_commands
        today = datetime.now(JAPAN_TIME).date()
        open_store = store_commands.register_store(
            RegisterStoreInput("入力制限テスト店", "corp-a", effective_from=today)
        ).id
        store_commands.change_business_status(
            open_store,
            ChangeStoreBusinessStatusInput(business_status="open", effective_date=today),
        )
        store_commands.change_system_input_status(
            open_store,
            ChangeStoreSystemInputStatusInput(
                system_input_status="read_only",
                effective_date=today,
            ),
        )

        # 法人管理者であっても read_only 店舗のアクセスモードは read_only になり、
        # 書き込み系操作が 403 拒否される。
        assert _login_tenant(client, "corp-a", "admin") == 200
        stores_res = client.get("/api/tenant/stores")
        assert stores_res.status_code == 200
        assert stores_res.json()["stores"][0]["access_mode"] == "read_only"

        detail_res = client.get(f"/api/tenant/stores/{open_store}")
        assert detail_res.status_code == 200
        assert detail_res.json()["access_mode"] == "read_only"
        assert detail_res.json()["can_edit"] is False

        accounts_res = client.get("/api/tenant/access/accounts")
        assert accounts_res.status_code == 200
        target_uid = accounts_res.json()[0]["user_id"]

        grant_read = client.post(
            f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": open_store,
            },
        )
        assert grant_read.status_code == 200

        grant_write = client.post(
            f"/api/tenant/access/accounts/{target_uid}/permissions/grant",
            json={
                "operation": "store_settings_manage",
                "target_scope": "store",
                "store_id": open_store,
            },
        )
        assert grant_write.status_code == 403
        assert grant_write.json()["code"] == "STORE_READ_ONLY"

        sa_res = client.put(f"/api/tenant/access/accounts/{target_uid}/store-admins/{open_store}")
        assert sa_res.status_code == 403
        assert sa_res.json()["code"] == "STORE_READ_ONLY"


def test_last_store_visit_is_account_specific_and_rechecks_access(store_access_db: Path) -> None:
    app = create_app(Settings(database_path=str(store_access_db)))
    today = datetime.now(JAPAN_TIME).date()
    landing = "/api/tenant/stores"

    with TestClient(app, headers=_HEADERS) as client:
        stores = [
            app.state.store_commands.register_store(
                RegisterStoreInput(name, "corp-a", effective_from=today, business_status="open")
            ).id
            for name in ("一号店", "二号店", "三号店")
        ]
        other_store = app.state.store_commands.register_store(
            RegisterStoreInput("他法人店", "corp-b", effective_from=today, business_status="open")
        ).id
        assert _login_tenant(client, "corp-a", "admin") == 200
        user_ids: dict[str, str] = {}
        for login in ("preferred", "no-preference"):
            staff = client.post(
                "/api/tenant/staff",
                json={
                    "family_name": "店舗",
                    "given_name": "担当者",
                    "login_id": login,
                    "password": _PASSWORD,
                },
            )
            assert staff.status_code == 201, staff.text
            user_id = staff.json()["user_id"]
            user_ids[login] = user_id
            for store in stores:
                grant = client.post(
                    f"/api/tenant/access/accounts/{user_id}/permissions/grant",
                    json={
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store,
                    },
                )
                assert grant.status_code == 200, grant.text

        assert _login_tenant(client, "corp-a", "preferred") == 200
        first, second, _ = stores
        assert client.get(landing).json()["recommended_route"] == "/tenant"
        assert client.get(f"{landing}/{first}").status_code == 200
        assert client.get(landing).json()["recommended_route"] == "/tenant"
        for store in (first, second, second):
            assert client.put(f"{landing}/{store}/last-visit").status_code == 204
        assert client.put(f"{landing}/{other_store}/last-visit").status_code == 403
        with TestClient(app, cookies=client.cookies) as no_csrf:
            assert no_csrf.put(f"{landing}/{first}/last-visit").status_code == 403
        assert client.post("/api/auth/logout").status_code == 204

    with TestClient(app, headers=_HEADERS) as new_session:
        assert _login_tenant(new_session, "corp-a", "no-preference") == 200
        assert new_session.get(landing).json()["recommended_route"] == "/tenant"
        assert _login_tenant(new_session, "corp-a", "preferred") == 200
        assert new_session.get(landing).json()["recommended_route"] == f"/tenant/stores/{second}"

        app.state.store_commands.change_business_status(
            second, ChangeStoreBusinessStatusInput("suspended", effective_date=today)
        )
        result = new_session.get(landing).json()
        assert {row["id"] for row in result["stores"]} == set(stores) - {second}
        assert result["recommended_route"] == "/tenant"
        assert new_session.put(f"{landing}/{second}/last-visit").status_code == 403
        assert _login_tenant(new_session, "corp-a", "admin") == 200
        assert new_session.get(landing).json()["recommended_route"] == "/tenant"
        preferred = user_ids["preferred"]
        revoked = new_session.post(
            f"/api/tenant/access/accounts/{preferred}/permissions/revoke",
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": stores[2],
            },
        )
        assert revoked.status_code == 200, revoked.text
        assert _login_tenant(new_session, "corp-a", "preferred") == 200
        assert new_session.get(landing).json()["recommended_route"] == f"/tenant/stores/{first}"
        assert new_session.put(f"{landing}/{stores[2]}/last-visit").status_code == 403
