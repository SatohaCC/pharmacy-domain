"""#307 ベンダーによる資格・免許、職種、情報セキュリティ責任者操作 API の統合テスト。"""

from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_vendor_qualifications_job_titles_and_security_officer(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ベンダーが対象法人の資格・免許、職種、情報セキュリティ責任者を操作できることを検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        tenant_admin_a = stack.enter_context(TestClient(app))
        tenant_admin_b = stack.enter_context(TestClient(app))
        unauth = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200
        _login_tenant(tenant_admin_a, "corp-a", "admin")
        _login_tenant(tenant_admin_b, "corp-b", "admin")

        today = datetime.now(JAPAN_TIME).date()
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("さくら本店", "corp-a", effective_from=today, business_status="open")
        ).id

        staff_a = tenant_admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "資格",
                "given_name": "太郎",
                "login_id": "vendor-op-a",
                "password": _PASSWORD,
                "managed_store_ids": [store_a],
            },
        ).json()
        staff_b = tenant_admin_b.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "他法人",
                "given_name": "花子",
                "login_id": "vendor-op-b",
                "password": _PASSWORD,
            },
        ).json()

        # 1. 資格・免許（登録・一覧・訂正）
        q_create = vendor.post(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
            headers=_HEADERS,
            json={
                "kind": "pharmacist",
                "identifier": "PH-1001",
                "experience_years": "3.5",
                "valid_from": "2026-01-01",
            },
        )
        assert q_create.status_code == 201, q_create.text
        qual_id = q_create.json()["id"]

        q_list = vendor.get(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
            params={"as_of": "2026-06-01"},
        )
        assert q_list.status_code == 200
        assert len(q_list.json()) == 1
        assert q_list.json()[0]["identifier"] == "PH-1001"

        q_correct = vendor.put(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications/{qual_id}",
            headers=_HEADERS,
            json={
                "kind": "pharmacist",
                "identifier": "PH-1002",
                "experience_years": "4.0",
                "valid_from": "2026-01-01",
            },
        )
        assert q_correct.status_code == 200, q_correct.text
        assert q_correct.json()["identifier"] == "PH-1002"

        # 2. 職種（一覧・作成・更新・既定権限反映・アカウント紐付け）
        jt_list = vendor.get("/api/vendor/corporations/corp-a/access/job-titles")
        assert jt_list.status_code == 200
        assert any(item["system_key"] == "pharmacist" for item in jt_list.json())

        jt_create = vendor.post(
            "/api/vendor/corporations/corp-a/access/job-titles",
            headers=_HEADERS,
            json={
                "name": "登録販売者",
                "default_operations": ["medication_history_read"],
            },
        )
        assert jt_create.status_code == 201, jt_create.text
        jt_id = jt_create.json()["id"]

        jt_patch = vendor.patch(
            f"/api/vendor/corporations/corp-a/access/job-titles/{jt_id}",
            headers=_HEADERS,
            json={
                "name": "登録販売者（主任）",
                "default_operations": ["medication_history_read", "personal_settings_manage"],
            },
        )
        assert jt_patch.status_code == 200, jt_patch.text
        assert jt_patch.json()["name"] == "登録販売者（主任）"

        acc_set = vendor.put(
            f"/api/vendor/corporations/corp-a/access/accounts/{staff_a['user_id']}/job-title",
            headers=_HEADERS,
            json={"job_title_id": jt_id},
        )
        assert acc_set.status_code == 200, acc_set.text
        assert acc_set.json()["job_title_id"] == jt_id
        assert acc_set.json()["job_title_name"] == "登録販売者（主任）"

        acc_get = vendor.get(
            f"/api/vendor/corporations/corp-a/access/accounts/{staff_a['user_id']}",
        )
        assert acc_get.status_code == 200
        assert acc_get.json()["job_title_id"] == jt_id

        jt_apply = vendor.post(
            f"/api/vendor/corporations/corp-a/access/job-titles/{jt_id}/apply-defaults",
            headers=_HEADERS,
            json={"target_user_ids": [staff_a["user_id"]], "store_ids": [store_a]},
        )
        assert jt_apply.status_code == 200, jt_apply.text
        assert jt_apply.json()["updated_user_ids"] == [staff_a["user_id"]]

        # 3. 情報セキュリティ責任者（照会・任命・一覧・解除）
        so_init = vendor.get("/api/vendor/corporations/corp-a/statutory-posts/security-officer")
        assert so_init.status_code == 200
        assert so_init.json() is None

        so_assign = vendor.put(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": staff_a["id"], "valid_from": date(2026, 4, 1).isoformat()},
        )
        assert so_assign.status_code == 200, so_assign.text
        assert so_assign.json()["staff_id"] == staff_a["id"]
        assert so_assign.json()["active"] is True

        so_list = vendor.get("/api/vendor/corporations/corp-a/statutory-posts")
        assert so_list.status_code == 200
        assert len(so_list.json()) == 1

        so_clear = vendor.delete(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
        )
        assert so_clear.status_code == 204
        assert (
            vendor.get("/api/vendor/corporations/corp-a/statutory-posts/security-officer").json()
            is None
        )

        # 4. 境界条件（他法人 404・不存在法人 404・法人ユーザー 403・未認証 401）
        assert (
            vendor.get(
                f"/api/vendor/corporations/corp-a/staff/{staff_b['id']}/qualifications",
                params={"as_of": "2026-06-01"},
            ).status_code
            == 404
        )
        assert (
            vendor.get(
                f"/api/vendor/corporations/corp-a/access/accounts/{staff_b['user_id']}"
            ).status_code
            == 404
        )
        assert (
            vendor.put(
                "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
                headers=_HEADERS,
                json={"staff_id": staff_b["id"]},
            ).status_code
            == 404
        )
        assert (
            vendor.get("/api/vendor/corporations/missing-corp/access/job-titles").status_code == 404
        )

        assert (
            tenant_admin_a.get("/api/vendor/corporations/corp-a/access/job-titles").status_code
            == 403
        )
        assert (
            tenant_admin_a.get(
                f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
                params={"as_of": "2026-06-01"},
            ).status_code
            == 403
        )
        assert (
            tenant_admin_a.get(
                "/api/vendor/corporations/corp-a/statutory-posts/security-officer"
            ).status_code
            == 403
        )

        assert unauth.get("/api/vendor/corporations/corp-a/access/job-titles").status_code == 401
