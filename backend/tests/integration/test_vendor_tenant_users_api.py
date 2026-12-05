"""ベンダー向け法人配下ユーザー検索 API の統合テスト。"""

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
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_vendor_search_tenant_users_filters_and_authorization(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """法人配下限定のユーザー検索・横断検索(corporation_id未指定)の422拒否と403拒否を検証する。"""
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

        # corporation_id 未指定・空文字は 422 拒否（全法人横断検索不可）
        assert vendor.get("/api/vendor/tenant-users").status_code == 422
        assert (
            vendor.get("/api/vendor/tenant-users", params={"corporation_id": ""}).status_code == 422
        )

        # 法人配下での全件検索
        all_res = vendor.get("/api/vendor/tenant-users", params={"corporation_id": "corp-a"})
        assert all_res.status_code == 200
        items = all_res.json()
        target = next((item for item in items if item["login_id"] == "search-target-1"), None)
        assert target is not None
        assert target["corporation_id"] == "corp-a"
        assert set(target["store_ids"]) == {store_a, store_b}

        # キーワード検索（login_id / 氏名）
        q_res = vendor.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "q": "対象者"},
        )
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
        forbidden = tenant_admin.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a"},
        )
        assert forbidden.status_code == 403

        # 未認証は 401
        unauth = stack.enter_context(TestClient(app))
        assert (
            unauth.get("/api/vendor/tenant-users", params={"corporation_id": "corp-a"}).status_code
            == 401
        )

        # 期間外の配属や権限は store_ids・store_id 絞り込みに含まれない（#4810098855）
        today = datetime.now(JAPAN_TIME).date()
        store_ended = app.state.store_commands.register_store(
            RegisterStoreInput("終了配属店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_future = app.state.store_commands.register_store(
            RegisterStoreInput("未来権限店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        ended_staff = tenant_admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "期間外",
                "given_name": "太郎",
                "login_id": "out-of-period-1",
                "password": _PASSWORD,
                "admin_role": "none",
                "initial_permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_future,
                        "valid_from": (today + timedelta(days=10)).isoformat(),
                        "valid_to": (today + timedelta(days=20)).isoformat(),
                    }
                ],
            },
            headers=_HEADERS,
        ).json()
        # 過去で終了済みの店舗配属を登録（2025-01-01 〜 2025-02-01）
        rel_res = tenant_admin.post(
            f"/api/tenant/staff/{ended_staff['id']}/relations",
            headers=_HEADERS,
            json={
                "kind": "assignment",
                "store_id": store_ended,
                "category": "support",
                "role": "薬剤師",
                "valid_from": "2025-01-01",
                "valid_to": "2025-02-01",
            },
        )
        assert rel_res.status_code == 201, rel_res.text

        ended_check = vendor.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "store_id": store_ended},
        )
        assert ended_check.status_code == 200
        assert not any(item["login_id"] == "out-of-period-1" for item in ended_check.json())

        future_check = vendor.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "store_id": store_future},
        )
        assert future_check.status_code == 200
        assert not any(item["login_id"] == "out-of-period-1" for item in future_check.json())
