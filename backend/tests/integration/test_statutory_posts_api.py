"""#288 法定・責任者ポストと管理薬剤師要件アラート・同時付与補助の統合テスト。"""

from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_security_officer_optional_max_one_handover_and_rbac(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-09: 情報セキュリティ責任者の任意・法人管理者外指定・交代・利用停止終了を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin_a = stack.enter_context(TestClient(app))
        store_admin_client = stack.enter_context(TestClient(app))
        viewer_client = stack.enter_context(TestClient(app))
        user_client = stack.enter_context(TestClient(app))
        admin_b = stack.enter_context(TestClient(app))

        today = datetime.now(JAPAN_TIME).date()
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("本店", "corp-a", effective_from=today, business_status="open")
        ).id

        _login_tenant(admin_a, "corp-a", "admin")
        _login_tenant(admin_b, "corp-b", "admin")

        # 店舗管理者・法人一般者・店舗一般者・他法人スタッフを作成
        s_store_admin = admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "店舗",
                "given_name": "管理者",
                "login_id": "sa_user",
                "password": _PASSWORD,
                "managed_store_ids": [store_id],
            },
        ).json()
        s_viewer = admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "法人",
                "given_name": "一般者",
                "login_id": "viewer_user",
                "password": _PASSWORD,
                "admin_role": "corporation_viewer",
            },
        ).json()
        s_plain = admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "店舗",
                "given_name": "一般",
                "login_id": "plain_user",
                "password": _PASSWORD,
            },
        ).json()
        s_foreign = admin_b.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "他法人",
                "given_name": "職員",
                "login_id": "foreign_u",
                "password": _PASSWORD,
            },
        ).json()

        _login_tenant(store_admin_client, "corp-a", "sa_user")
        _login_tenant(viewer_client, "corp-a", "viewer_user")
        _login_tenant(user_client, "corp-a", "plain_user")

        # 1. 初期状態（0名許容）
        init_res = admin_a.get("/api/tenant/statutory-posts/security-officer")
        assert init_res.status_code == 200
        assert init_res.json() is None
        assert admin_a.get("/api/tenant/statutory-posts").json() == []

        # 他法人スタッフ指定は 404
        assert (
            admin_a.put(
                "/api/tenant/statutory-posts/security_officer",
                headers=_HEADERS,
                json={"staff_id": s_foreign["id"]},
            ).status_code
            == 404
        )

        # 2. 法人管理者外の「店舗管理者」を情報セキュリティ責任者に任命
        assigned_1 = admin_a.put(
            "/api/tenant/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": s_store_admin["id"]},
        )
        assert assigned_1.status_code == 200, assigned_1.text
        assert assigned_1.json()["staff_id"] == s_store_admin["id"]
        assert assigned_1.json()["active"] is True
        assert assigned_1.json()["scope_type"] == "corporation"

        # 認可境界: 法人一般者・店舗管理者は GET 可 / PUT・DELETE 403、店舗一般者は GET も 403
        assert viewer_client.get("/api/tenant/statutory-posts/security-officer").status_code == 200
        assert (
            store_admin_client.get("/api/tenant/statutory-posts/security-officer").status_code
            == 200
        )
        assert user_client.get("/api/tenant/statutory-posts/security-officer").status_code == 403
        for non_admin in (viewer_client, store_admin_client, user_client):
            assert (
                non_admin.put(
                    "/api/tenant/statutory-posts/security_officer",
                    headers=_HEADERS,
                    json={"staff_id": s_plain["id"]},
                ).status_code
                == 403
            )
            assert (
                non_admin.delete(
                    "/api/tenant/statutory-posts/security_officer",
                    headers=_HEADERS,
                ).status_code
                == 403
            )

        # 3. 交代（法人一般者へ切替）-> 旧就任は終了し、新就任のみ有効（最大1名）
        handover = admin_a.put(
            "/api/tenant/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": s_viewer["id"]},
        )
        assert handover.status_code == 200, handover.text
        assert handover.json()["staff_id"] == s_viewer["id"]
        assert handover.json()["active"] is True

        active_list = admin_a.get("/api/tenant/statutory-posts").json()
        assert len(active_list) == 1
        assert active_list[0]["staff_id"] == s_viewer["id"]

        history_list = admin_a.get(
            "/api/tenant/statutory-posts",
            params={"include_history": True},
        ).json()
        assert len(history_list) == 2
        closed_items = [item for item in history_list if not item["active"]]
        assert len(closed_items) == 1
        assert closed_items[0]["staff_id"] == s_store_admin["id"]
        assert closed_items[0]["ended_at"] is not None

        # 4. 解除（DELETE）で 0名へ戻せること & 再任命後にスタッフ停止すると自動終了されること
        cleared = admin_a.delete(
            "/api/tenant/statutory-posts/security_officer",
            headers=_HEADERS,
        )
        assert cleared.status_code == 204
        assert admin_a.get("/api/tenant/statutory-posts/security-officer").json() is None

        assert (
            admin_a.put(
                "/api/tenant/statutory-posts/security_officer",
                headers=_HEADERS,
                json={"staff_id": s_plain["id"]},
            ).status_code
            == 200
        )
        assert (
            admin_a.post(
                f"/api/tenant/staff/{s_plain['id']}/deactivate",
                headers=_HEADERS,
            ).status_code
            == 200
        )
        assert admin_a.get("/api/tenant/statutory-posts/security-officer").json() is None


def test_managing_pharmacist_qualification_guard_warnings_and_store_admin_assist(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-10: 管理薬剤師の資格必須・重複ブロック・要件警告・店舗管理者同時付与を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app))
        today = datetime.now(JAPAN_TIME).date()
        store1 = app.state.store_commands.register_store(
            RegisterStoreInput("1号店", "corp-a", effective_from=date(2024, 1, 1))
        ).id
        store2 = app.state.store_commands.register_store(
            RegisterStoreInput("2号店", "corp-a", effective_from=date(2024, 1, 1))
        ).id

        _login_tenant(admin, "corp-a", "admin")

        staff = admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "管理",
                "given_name": "薬剤師",
                "login_id": "mpharm",
                "password": _PASSWORD,
            },
        ).json()
        appt_url = f"/api/tenant/staff/{staff['id']}/appointments"
        qual_url = f"/api/tenant/staff/{staff['id']}/qualifications"

        base_payload = {
            "store_id": store1,
            "valid_from": today.isoformat(),
            "tenure_from": today.isoformat(),
            "weekly_hours": "24",
            "grant_store_admin": True,
        }

        # 1. 薬剤師資格なし -> 422 PHARMACIST_QUALIFICATION_REQUIRED で自動ブロック
        no_qual = admin.post(appt_url, headers=_HEADERS, json=base_payload)
        assert no_qual.status_code == 422, no_qual.text
        assert no_qual.json()["code"] == "PHARMACIST_QUALIFICATION_REQUIRED"

        # 期限切れの薬剤師資格のみ -> 422 PHARMACIST_QUALIFICATION_REQUIRED
        yesterday = (today - timedelta(days=1)).isoformat()
        assert (
            admin.post(
                qual_url,
                headers=_HEADERS,
                json={
                    "kind": "薬剤師",
                    "identifier": "PH-OLD",
                    "experience_years": "2",
                    "valid_from": "2020-01-01",
                    "valid_to": yesterday,
                },
            ).status_code
            == 201
        )
        expired_qual = admin.post(appt_url, headers=_HEADERS, json=base_payload)
        assert expired_qual.status_code == 422
        assert expired_qual.json()["code"] == "PHARMACIST_QUALIFICATION_REQUIRED"

        # 2. 有効な薬剤師資格を登録（ただし施設基準要件は経験5年未満・週24h・在籍1年未満で未充足）
        assert (
            admin.post(
                qual_url,
                headers=_HEADERS,
                json={
                    "kind": "薬剤師",
                    "identifier": "PH-VALID",
                    "experience_years": "2",
                    "valid_from": "2024-01-01",
                },
            ).status_code
            == 201
        )

        # 要件不足でも警告アラート付きで登録成功し、store_admin が同時付与されること
        created = admin.post(appt_url, headers=_HEADERS, json=base_payload)
        assert created.status_code == 201, created.text
        cjson = created.json()
        assert set(cjson["requirement_warnings"]) == {
            "pharmacy_experience",
            "weekly_hours",
            "continuous_tenure",
        }
        assert len(cjson["requirement_warning_messages"]) == 3
        assert cjson["store_admin_granted"] is True

        # StoreAdminGrant と監査ログが作成されていること
        access = admin.get(f"/api/tenant/access/accounts/{staff['user_id']}").json()
        assert access["admin_tier"] == "store_admin"
        assert store1 in access["managed_store_ids"]
        logs = admin.get(
            "/api/tenant/access/audit-logs",
            params={"target_user_id": staff["user_id"]},
        ).json()
        assert any(
            log["permission"] == "store_admin"
            and log["store_id"] == store1
            and log["reason"] == "managing_pharmacist_appointment"
            for log in logs
        )

        # 3. 同期間の別店舗（store2）への重複登録は 409 でブロックされ、権限は付与されないこと
        overlap = admin.post(
            appt_url,
            headers=_HEADERS,
            json={**base_payload, "store_id": store2},
        )
        assert overlap.status_code == 409, overlap.text
        access_after = admin.get(f"/api/tenant/access/accounts/{staff['user_id']}").json()
        assert store2 not in access_after["managed_store_ids"]

        # 4. list_appointments の as_of に応じて要件警告が評価されること（#4809931000）
        at_start = admin.get(appt_url, params={"as_of": today.isoformat()}).json()
        assert len(at_start) == 1
        assert "continuous_tenure" in at_start[0]["requirement_warnings"]

        at_later = admin.get(
            appt_url, params={"as_of": (today + timedelta(days=400)).isoformat()}
        ).json()
        assert len(at_later) == 1
        assert "continuous_tenure" not in at_later[0]["requirement_warnings"]


def test_security_officer_rejects_future_valid_from(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR #295 レビュー対応 (#4809930995): 未来日の交代指定を 422 で拒否し現任者を維持する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app))
        _login_tenant(admin, "corp-a", "admin")

        staff_a = admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "現任",
                "given_name": "責任者",
                "login_id": "officer-current",
                "password": _PASSWORD,
                "admin_role": "none",
            },
        ).json()
        staff_b = admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "未来",
                "given_name": "候補者",
                "login_id": "officer-future",
                "password": _PASSWORD,
                "admin_role": "none",
            },
        ).json()

        first = admin.put(
            "/api/tenant/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": staff_a["id"]},
        )
        assert first.status_code == 200, first.text

        future_day = (datetime.now(tz=JAPAN_TIME).date() + timedelta(days=30)).isoformat()
        rejected = admin.put(
            "/api/tenant/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": staff_b["id"], "valid_from": future_day},
        )
        assert rejected.status_code == 422, rejected.text

        current = admin.get("/api/tenant/statutory-posts/security-officer")
        assert current.status_code == 200
        assert current.json()["staff_id"] == staff_a["id"]


def test_vendor_statutory_post_requires_vendor_admin(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#461: 法定ポストのベンダー更新はベンダー管理者に限定する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor_admin = stack.enter_context(TestClient(app))
        vendor_member = stack.enter_context(TestClient(app))

        tenant_admin = stack.enter_context(TestClient(app))
        _login_tenant(tenant_admin, "corp-a", "admin")
        first = tenant_admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "責任",
                "given_name": "前任",
                "login_id": "vendor-officer-first",
                "password": _PASSWORD,
            },
        ).json()
        second = tenant_admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "責任",
                "given_name": "後任",
                "login_id": "vendor-officer-second",
                "password": _PASSWORD,
            },
        ).json()

        assert (
            vendor_admin.post(
                "/api/auth/login",
                json={
                    "scope_type": "vendor",
                    "email": "vendor@example.com",
                    "password": "VendorExample123!",
                },
            ).status_code
            == 200
        )
        assigned = vendor_admin.put(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": first["id"]},
        )
        assert assigned.status_code == 200, assigned.text

        member_password = "StaffUser1234!"
        assert (
            vendor_admin.post(
                "/api/vendor/users",
                headers=_HEADERS,
                json={
                    "email": "statutory-member@example.com",
                    "display_name": "一般 社員",
                    "roles": ["vendor_member"],
                    "password": member_password,
                },
            ).status_code
            == 201
        )
        assert (
            vendor_member.post(
                "/api/auth/login",
                json={"email": "statutory-member@example.com", "password": member_password},
            ).status_code
            == 200
        )
        assert (
            vendor_member.post(
                "/api/auth/change-password",
                headers=_HEADERS,
                json={
                    "current_password": member_password,
                    "new_password": f"{member_password}New",
                },
            ).status_code
            == 200
        )

        rejected_put = vendor_member.put(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": second["id"]},
        )
        assert rejected_put.status_code == 403, rejected_put.text
        current = vendor_member.get(
            "/api/vendor/corporations/corp-a/statutory-posts/security-officer"
        )
        assert current.status_code == 200
        assert current.json()["staff_id"] == first["id"]

        rejected_delete = vendor_member.delete(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
        )
        assert rejected_delete.status_code == 403, rejected_delete.text
        assert (
            vendor_member.get(
                "/api/vendor/corporations/corp-a/statutory-posts/security-officer"
            ).json()["staff_id"]
            == first["id"]
        )

        cleared = vendor_admin.delete(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
        )
        assert cleared.status_code == 204, cleared.text
        assert (
            vendor_admin.get(
                "/api/vendor/corporations/corp-a/statutory-posts/security-officer"
            ).json()
            is None
        )
