"""ベンダー横断法人ユーザー検索 API の統合テスト。"""

from contextlib import ExitStack
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_vendor_search_tenant_users_filters_and_authorization(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ベンダー横断・法人・店舗検索と法人ユーザーの 403 拒否を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        tenant_admin = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200
        _login_tenant(tenant_admin, "corp-a", "admin")

        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("さくら本店", "corp-a", effective_from=date(2026, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("さくら支店", "corp-a", effective_from=date(2026, 1, 1))
        ).id

        created_staff = tenant_admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "検索",
                "given_name": "対象者",
                "login_id": "search-target-1",
                "password": _PASSWORD,
                "admin_role": "none",
                "managed_store_ids": [store_a],
                "initial_permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_b,
                    }
                ],
            },
            headers=_HEADERS,
        )
        assert created_staff.status_code == 201, created_staff.text

        # 全件検索
        all_res = vendor.get("/api/vendor/tenant-users")
        assert all_res.status_code == 200
        items = all_res.json()
        target = next((item for item in items if item["login_id"] == "search-target-1"), None)
        assert target is not None
        assert target["corporation_id"] == "corp-a"
        assert set(target["store_ids"]) == {store_a, store_b}

        # キーワード検索（login_id / 氏名）
        q_res = vendor.get("/api/vendor/tenant-users", params={"q": "対象者"})
        assert q_res.status_code == 200
        assert [item["login_id"] for item in q_res.json()] == ["search-target-1"]

        # 店舗絞り込み
        store_res = vendor.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "store_id": store_b},
        )
        assert store_res.status_code == 200
        assert any(item["login_id"] == "search-target-1" for item in store_res.json())

        # 法人ユーザーは 403
        forbidden = tenant_admin.get("/api/vendor/tenant-users")
        assert forbidden.status_code == 403

        # 未認証は 401
        unauth = stack.enter_context(TestClient(app))
        assert unauth.get("/api/vendor/tenant-users").status_code == 401
