"""#281 法人一般者（閲覧専用）と法人管理者の最後の1名保護の公開 API 統合テスト（TC-07 / TC-08）。"""

from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import care_patient_profiles_table, create_app_engine
from app.main import create_app
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def _login_tenant(client: TestClient, tenant_id: str, login_id: str) -> None:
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
                    headers=_HEADERS,
                    json={
                        "current_password": pw,
                        "new_password": f"{_PASSWORD}Changed1",
                    },
                )
                assert changed.status_code == 200, changed.text
            return
    assert res.status_code == 200, res.text


def _register_store(
    app_instance: object,
    corp_id: str,
    name: str,
    status: Literal["preparing", "preparation_cancelled", "open", "suspended", "closed"] = "open",
) -> str:
    today = datetime.now(JAPAN_TIME).date()
    store_cmd = app_instance.state.store_commands  # type: ignore[attr-defined]
    created = store_cmd.register_store(
        RegisterStoreInput(
            name,
            corp_id,
            effective_from=today,
            business_status="preparing"
            if status in ("preparing", "preparation_cancelled")
            else "open",
        )
    )
    if status in ("closed", "suspended", "preparation_cancelled"):
        store_cmd.change_business_status(
            created.id,
            ChangeStoreBusinessStatusInput(
                status,
                effective_date=today,
            ),
        )
    return str(created.id)


def test_corp_viewer_read_only_care_isolation_and_tenant_boundary(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-07: 法人一般者の閲覧専用参照・変更系403拒否・薬歴分離・テナント分離を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        admin_a = stack.enter_context(TestClient(app))
        viewer_a = stack.enter_context(TestClient(app))
        admin_b = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200

        store_open = _register_store(app, "corp-a", "A営業中", "open")
        store_prep = _register_store(app, "corp-a", "A開設準備", "preparing")
        store_closed_on = _register_store(app, "corp-a", "A閉店オプション有効", "closed")
        store_closed_off = _register_store(app, "corp-a", "A閉店オプション無効", "closed")
        store_cancelled = _register_store(app, "corp-a", "A準備中止", "preparation_cancelled")
        store_b = _register_store(app, "corp-b", "B店舗", "open")

        opt_res = vendor.put(
            f"/api/stores/{store_closed_on}/closed-view-option",
            headers=_HEADERS,
            json={"enabled": True},
        )
        assert opt_res.status_code == 200, opt_res.text

        _login_tenant(admin_a, "corp-a", "admin")
        _login_tenant(admin_b, "corp-b", "admin")

        # 法人Aにスタッフ・法人一般者・法人Bにスタッフを作成
        staff_a_res = admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "対象",
                "given_name": "薬剤師",
                "login_id": "target_a",
                "password": _PASSWORD,
            },
        )
        assert staff_a_res.status_code == 201, staff_a_res.text
        staff_a = staff_a_res.json()

        viewer_res = admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "エリア",
                "given_name": "閲覧者",
                "login_id": "viewer_a",
                "password": _PASSWORD,
                "admin_role": "corporation_viewer",
            },
        )
        assert viewer_res.status_code == 201, viewer_res.text
        viewer_staff = viewer_res.json()

        # 法人一般者に店舗管理者権限を付与しようとしても拒否されること
        assert (
            admin_a.put(
                f"/api/tenant/access/accounts/{viewer_staff['user_id']}/store-admins/{store_open}",
                headers=_HEADERS,
            ).status_code
            == 422
        )

        # 対象スタッフに資格・所属を1件ずつ登録して参照系で確認できるようにする
        assert (
            admin_a.post(
                f"/api/tenant/staff/{staff_a['id']}/qualifications",
                headers=_HEADERS,
                json={
                    "kind": "薬剤師",
                    "identifier": "PH-100",
                    "experience_years": "3",
                    "valid_from": "2020-01-01",
                },
            ).status_code
            == 201
        )
        assert (
            admin_a.post(
                f"/api/tenant/staff/{staff_a['id']}/relations",
                headers=_HEADERS,
                json={
                    "kind": "contract",
                    "category": "正社員",
                    "valid_from": "2025-01-01",
                },
            ).status_code
            == 201
        )

        staff_b_res = admin_b.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "他法人",
                "given_name": "スタッフ",
                "login_id": "staff_b",
                "password": _PASSWORD,
            },
        )
        assert staff_b_res.status_code == 201, staff_b_res.text
        staff_b = staff_b_res.json()

        # 患者プロファイルを法人A・法人Bに登録
        engine = create_app_engine(str(store_access_db))
        try:
            with engine.begin() as conn:
                conn.execute(
                    care_patient_profiles_table.insert(),
                    [
                        {
                            "tenant_id": "corp-a",
                            "patient_id": "patient-a",
                            "allergies": ["ペニシリン"],
                            "adverse_reactions": [],
                        },
                        {
                            "tenant_id": "corp-b",
                            "patient_id": "patient-b",
                            "allergies": [],
                            "adverse_reactions": [],
                        },
                    ],
                )
        finally:
            engine.dispose()

        # 法人一般者としてログイン
        _login_tenant(viewer_a, "corp-a", "viewer_a")

        # 1. 店舗一覧・詳細の可視性と閲覧専用モード検証
        landing_res = viewer_a.get("/api/tenant/stores")
        assert landing_res.status_code == 200, landing_res.text
        landing = landing_res.json()
        assert landing["admin_tier"] == "corporation_viewer"
        assert landing["is_corporation_admin"] is False
        assert landing["is_corporation_viewer"] is True
        assert landing["recommended_route"] == "/tenant"
        visible_ids = {item["id"] for item in landing["stores"]}
        assert visible_ids == {store_open, store_prep, store_closed_on}
        assert all(item["access_mode"] == "read_only" for item in landing["stores"])

        for allowed_sid in (store_open, store_prep, store_closed_on):
            detail = viewer_a.get(f"/api/tenant/stores/{allowed_sid}")
            assert detail.status_code == 200, detail.text
            djson = detail.json()
            assert djson["access_mode"] == "read_only"
            assert djson["can_edit"] is False
            assert djson["is_corporation_viewer"] is True

        for denied_sid in (store_closed_off, store_cancelled, store_b):
            assert viewer_a.get(f"/api/tenant/stores/{denied_sid}").status_code == 403

        # 2. 自法人管理情報の参照系 API が許可されること
        assert viewer_a.get("/api/tenant/staff").status_code == 200
        today = datetime.now(JAPAN_TIME).date().isoformat()
        assert viewer_a.get("/api/tenant/staff/appointment-stores").status_code == 200
        assert (
            viewer_a.get(
                f"/api/tenant/staff/{staff_a['id']}/relations",
                params={"as_of": today},
            ).status_code
            == 200
        )
        assert (
            viewer_a.get(
                f"/api/tenant/staff/{staff_a['id']}/qualifications",
                params={"as_of": today},
            ).status_code
            == 200
        )
        assert (
            viewer_a.get(
                f"/api/tenant/staff/{staff_a['id']}/appointments",
                params={"as_of": today},
            ).status_code
            == 200
        )
        assert (
            viewer_a.get(
                f"/api/tenant/staff/{staff_a['id']}/appointments/assessment",
                params={
                    "store_id": store_open,
                    "as_of": today,
                    "notification_status": "not_notified",
                },
            ).status_code
            == 200
        )
        assert viewer_a.get(f"/api/tenant/staff/{staff_a['id']}/work-records").status_code == 200
        me_access = viewer_a.get("/api/tenant/access/me")
        assert me_access.status_code == 200
        assert me_access.json()["admin_tier"] == "corporation_viewer"
        assert me_access.json()["is_corporation_viewer"] is True
        assert viewer_a.get("/api/tenant/access/accounts").status_code == 200
        assert viewer_a.get(f"/api/tenant/access/accounts/{staff_a['user_id']}").status_code == 200
        assert viewer_a.get("/api/tenant/access/job-titles").status_code == 200
        assert viewer_a.get("/api/tenant/access/audit-logs").status_code == 200
        assert (
            viewer_a.get("/api/tenant/medication-history/settings/corporation").status_code == 200
        )
        assert (
            viewer_a.get(f"/api/tenant/medication-history/settings/stores/{store_open}").status_code
            == 200
        )
        assert (
            viewer_a.get(
                f"/api/tenant/medication-history/settings/stores/{store_closed_off}"
            ).status_code
            == 403
        )

        # 他法人データは非開示
        assert viewer_a.get(f"/api/tenant/access/accounts/{staff_b['user_id']}").status_code == 404
        assert (
            viewer_a.get(
                f"/api/tenant/staff/{staff_b['id']}/qualifications",
                params={"as_of": today},
            ).status_code
            == 404
        )
        assert (
            viewer_a.get(f"/api/tenant/medication-history/settings/stores/{store_b}").status_code
            == 403
        )

        # 3. 変更系 API はすべて 403 で拒否されること
        mutation_checks = [
            viewer_a.post(
                "/api/tenant/staff",
                headers=_HEADERS,
                json={
                    "family_name": "不可",
                    "given_name": "登録",
                    "login_id": "ng_user",
                    "password": _PASSWORD,
                },
            ),
            viewer_a.patch(
                f"/api/tenant/staff/{staff_a['id']}",
                headers=_HEADERS,
                json={"family_name": "変更", "given_name": "不可"},
            ),
            viewer_a.post(f"/api/tenant/staff/{staff_a['id']}/deactivate", headers=_HEADERS),
            viewer_a.post(
                f"/api/tenant/staff/{staff_a['id']}/reset-password",
                headers=_HEADERS,
                json={"password": _PASSWORD},
            ),
            viewer_a.post(
                f"/api/tenant/staff/{staff_a['id']}/qualifications",
                headers=_HEADERS,
                json={
                    "kind": "薬剤師",
                    "identifier": "NG-1",
                    "experience_years": "1",
                    "valid_from": "2026-01-01",
                },
            ),
            viewer_a.post(
                "/api/tenant/access/job-titles",
                headers=_HEADERS,
                json={"name": "新職種", "default_operations": []},
            ),
            viewer_a.put(
                f"/api/tenant/access/accounts/{staff_a['user_id']}/corporation-role",
                headers=_HEADERS,
                json={"role": "corporation_admin"},
            ),
            viewer_a.put(
                f"/api/tenant/access/accounts/{staff_a['user_id']}/store-admins/{store_open}",
                headers=_HEADERS,
            ),
            viewer_a.post(
                f"/api/tenant/access/accounts/{staff_a['user_id']}/permissions/grant",
                headers=_HEADERS,
                json={
                    "operation": "medication_history_read",
                    "target_scope": "store",
                    "store_id": store_open,
                },
            ),
            viewer_a.put(
                "/api/tenant/medication-history/settings/corporation",
                headers=_HEADERS,
                json={"version": None, "checklists": {}, "nsips_change_policy": None},
            ),
            viewer_a.put(
                f"/api/tenant/medication-history/settings/stores/{store_open}",
                headers=_HEADERS,
                json={"version": None, "checklists": {}, "nsips_change_policy": None},
            ),
            viewer_a.post(
                "/api/tenant/medication-history/settings/event-types",
                headers=_HEADERS,
                json={"name": "禁止イベント"},
            ),
        ]
        for resp in mutation_checks:
            assert resp.status_code == 403, f"expected 403, got {resp.status_code}: {resp.text}"

        # 4. 薬歴閲覧権限の分離: medication_history_read なしでは 403、付与店舗のみ 200
        assert (
            viewer_a.post(
                f"/api/tenant/medication-history/stores/{store_open}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-a"},
            ).status_code
            == 403
        )
        grant_read = admin_a.post(
            f"/api/tenant/access/accounts/{viewer_staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": store_open,
            },
        )
        assert grant_read.status_code == 200, grant_read.text

        assert (
            viewer_a.post(
                f"/api/tenant/medication-history/stores/{store_open}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-a"},
            ).status_code
            == 200
        )
        # 未付与の別店舗・他法人患者・記載は引き続き 403
        assert (
            viewer_a.post(
                f"/api/tenant/medication-history/stores/{store_prep}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-a"},
            ).status_code
            == 403
        )
        assert (
            viewer_a.post(
                f"/api/tenant/medication-history/stores/{store_open}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-b"},
            ).status_code
            == 404
        )
        assert (
            viewer_a.post(
                f"/api/tenant/medication-history/stores/{store_open}/events",
                headers=_HEADERS,
                json={
                    "patient_id": "patient-a",
                    "event_type_id": "dispensing",
                    "occurred_at": f"{today}T10:00:00+09:00",
                },
            ).status_code
            == 403
        )


def test_last_corporation_admin_protection_on_demote_revoke_and_deactivate(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-08: 複数管理者からの1名降格・停止と最後の有効な1名保護を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin1 = stack.enter_context(TestClient(app))
        _login_tenant(admin1, "corp-a", "admin")
        me_res = admin1.get("/api/tenant/access/me")
        assert me_res.status_code == 200
        admin1_uid = me_res.json()["user_id"]
        admin1_staff_id = me_res.json()["staff_id"]

        # 2人目の法人管理者を作成
        admin2_res = admin1.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "第二",
                "given_name": "管理者",
                "login_id": "admin2",
                "password": _PASSWORD,
                "admin_role": "corporation_admin",
            },
        )
        assert admin2_res.status_code == 201, admin2_res.text
        admin2_staff = admin2_res.json()

        # 2人目を corporation_viewer へ降格 -> 成功
        demote2 = admin1.put(
            f"/api/tenant/access/accounts/{admin2_staff['user_id']}/corporation-role",
            headers=_HEADERS,
            json={"role": "corporation_viewer"},
        )
        assert demote2.status_code == 200, demote2.text
        assert demote2.json()["admin_tier"] == "corporation_viewer"

        # 2人目を none へ変更 -> 成功
        clear2 = admin1.put(
            f"/api/tenant/access/accounts/{admin2_staff['user_id']}/corporation-role",
            headers=_HEADERS,
            json={"role": "none"},
        )
        assert clear2.status_code == 200, clear2.text
        assert clear2.json()["admin_tier"] == "store_user"

        # 最後の1人目 (admin1) の降格・剥奪 -> 409 LAST_CORPORATION_ADMIN_PROTECTED
        for payload in ({"role": "corporation_viewer"}, {"role": "none"}):
            res = admin1.put(
                f"/api/tenant/access/accounts/{admin1_uid}/corporation-role",
                headers=_HEADERS,
                json=payload,
            )
            assert res.status_code == 409, res.text
            assert res.json()["code"] == "LAST_CORPORATION_ADMIN_PROTECTED"

        # 2人目を再昇格し、admin1 を剥奪して admin2 を最後の1名にする
        regrant2 = admin1.put(
            f"/api/tenant/access/accounts/{admin2_staff['user_id']}/corporation-role",
            headers=_HEADERS,
            json={"role": "corporation_admin"},
        )
        assert regrant2.status_code == 200
        assert regrant2.json()["is_corporation_admin"] is True

        admin2_client = stack.enter_context(TestClient(app))
        _login_tenant(admin2_client, "corp-a", "admin2")
        revoke1 = admin2_client.put(
            f"/api/tenant/access/accounts/{admin1_uid}/corporation-role",
            headers=_HEADERS,
            json={"role": "none"},
        )
        assert revoke1.status_code == 200, revoke1.text

        # 最後の1名 (admin2) の利用停止も 409 LAST_CORPORATION_ADMIN_PROTECTED で拒否されること
        deact_last = admin2_client.post(
            f"/api/tenant/staff/{admin2_staff['id']}/deactivate",
            headers=_HEADERS,
        )
        assert deact_last.status_code == 409, deact_last.text
        assert deact_last.json()["code"] == "LAST_CORPORATION_ADMIN_PROTECTED"

        # admin1 を再昇格後、2名状態なら admin2 を利用停止でき、その後 admin1 は剥奪不可
        assert (
            admin2_client.put(
                f"/api/tenant/access/accounts/{admin1_uid}/corporation-role",
                headers=_HEADERS,
                json={"role": "corporation_admin"},
            ).status_code
            == 200
        )
        deact2 = admin1.post(
            f"/api/tenant/staff/{admin2_staff['id']}/deactivate",
            headers=_HEADERS,
        )
        assert deact2.status_code == 200, deact2.text

        assert admin1_staff_id is None  # seeded admin はスタッフ未紐付のため権限剥奪経路で確認

        # 期限切れの3人目の法人管理者を追加しても、有効人数に含まれないため最後の1名保護が働くこと
        yesterday = (datetime.now(JAPAN_TIME).date() - timedelta(days=1)).isoformat()
        expired_admin_res = admin1.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "期限切",
                "given_name": "管理者",
                "login_id": "expired_admin",
                "password": _PASSWORD,
                "valid_until": yesterday,
                "admin_role": "corporation_admin",
            },
        )
        assert expired_admin_res.status_code == 201, expired_admin_res.text

        still_protected = admin1.put(
            f"/api/tenant/access/accounts/{admin1_uid}/corporation-role",
            headers=_HEADERS,
            json={"role": "corporation_viewer"},
        )
        assert still_protected.status_code == 409
        assert still_protected.json()["code"] == "LAST_CORPORATION_ADMIN_PROTECTED"

        # admin1 が依然として有効な法人管理者であることを確認
        me_after = admin1.get("/api/tenant/access/me")
        assert me_after.status_code == 200
        assert me_after.json()["is_corporation_admin"] is True

        # 監査ログに法人権限の変更履歴が残っていること
        logs = admin1.get("/api/tenant/access/audit-logs").json()
        corp_perms = {(item["action"], item["permission"]) for item in logs}
        assert ("grant", "corporation_admin") in corp_perms
        assert ("revoke", "corporation_admin") in corp_perms
        assert ("grant", "corporation_viewer") in corp_perms
        assert ("revoke", "corporation_viewer") in corp_perms
