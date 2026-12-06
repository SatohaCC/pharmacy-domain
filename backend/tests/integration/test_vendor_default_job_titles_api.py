"""#320 ベンダー管理のデフォルト職種・既定権限 API と法人作成時自動反映の統合テスト。"""

from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_vendor_default_job_titles_crud_and_auto_apply_on_corporation_create(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ベンダーがデフォルト職種を管理でき、新規法人作成時に自動反映されることを検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor_client = stack.enter_context(TestClient(app))
        _login_vendor(vendor_client)

        # 初期状態で標準4職種が登録されている
        res_initial = vendor_client.get("/api/vendor/default-job-titles")
        assert res_initial.status_code == 200
        assert {item["name"] for item in res_initial.json()} == {
            "事務",
            "薬剤師",
            "調剤アシスタント",
            "栄養士",
        }

        # デフォルト職種を作成
        res_create = vendor_client.post(
            "/api/vendor/default-job-titles",
            headers=_HEADERS,
            json={
                "name": "標準薬剤師",
                "default_operations": ["medication_history_read", "medication_history_write"],
            },
        )
        assert res_create.status_code == 201
        created = res_create.json()
        assert created["name"] == "標準薬剤師"
        assert set(created["default_operations"]) == {
            "medication_history_read",
            "medication_history_write",
        }

        # 更新
        res_patch = vendor_client.patch(
            f"/api/vendor/default-job-titles/{created['id']}",
            headers=_HEADERS,
            json={
                "name": "標準薬剤師（更新）",
                "default_operations": ["medication_history_read"],
            },
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["name"] == "標準薬剤師（更新）"

        # 新規法人を作成するとデフォルト職種が自動反映される
        res_corp = vendor_client.post(
            "/api/corporations",
            headers=_HEADERS,
            json={
                "category": "corporation",
                "name": "株式会社デフォルト検証",
                "representative_name": "代表 太郎",
                "address": "東京都千代田区1-1",
                "usage_status": "active",
            },
        )
        assert res_corp.status_code == 201
        new_corp_id = res_corp.json()["id"]

        res_corp_titles = vendor_client.get(
            f"/api/vendor/corporations/{new_corp_id}/access/job-titles"
        )
        assert res_corp_titles.status_code == 200
        titles = res_corp_titles.json()
        assert any(
            t["name"] == "標準薬剤師（更新）"
            and t["default_operations"] == ["medication_history_read"]
            for t in titles
        )

        # 削除
        res_del = vendor_client.delete(
            f"/api/vendor/default-job-titles/{created['id']}",
            headers=_HEADERS,
        )
        assert res_del.status_code == 204
        assert all(
            item["id"] != created["id"]
            for item in vendor_client.get("/api/vendor/default-job-titles").json()
        )

        # 法人アカウントからは 403 になる
        res_admin = vendor_client.post(
            f"/api/vendor/corporations/{new_corp_id}/initial-admin",
            headers=_HEADERS,
            json={
                "family_name": "法人",
                "given_name": "太郎",
                "login_id": "corp-admin-1",
                "password": _PASSWORD,
            },
        )
        assert res_admin.status_code == 201
        tenant_client = stack.enter_context(TestClient(app))
        _login_tenant(tenant_client, new_corp_id, "corp-admin-1")
        assert tenant_client.get("/api/vendor/default-job-titles").status_code == 403
