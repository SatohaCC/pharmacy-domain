"""#289 応援・一時アクセス期限・資格ガード・法人作成時テンプレート・店舗管理者可視範囲のテスト。"""

from contextlib import ExitStack
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import care_patient_profiles_table, create_app_engine
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class _MutableClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


def test_support_temporary_permission_date_boundaries_and_intern_category(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-11: 応援一時権限の開始日前日・期間内・終了日翌日境界と intern 区分を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app))
        helper = stack.enter_context(TestClient(app))
        vendor = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("応援先店舗", "corp-a", effective_from=date(2026, 1, 1))
        ).id

        engine = create_app_engine(str(store_access_db))
        try:
            with engine.begin() as conn:
                conn.execute(
                    care_patient_profiles_table.insert(),
                    {
                        "tenant_id": "corp-a",
                        "patient_id": "patient-1",
                        "allergies": [],
                        "adverse_reactions": [],
                    },
                )
        finally:
            engine.dispose()

        _login_tenant(admin, "corp-a", "admin")
        helper_staff = admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "応援",
                "given_name": "実習生",
                "login_id": "intern_helper",
                "password": _PASSWORD,
            },
        ).json()

        # 雇用区分・配属区分 intern での登録が通ること
        assert (
            admin.post(
                f"/api/tenant/staff/{helper_staff['id']}/relations",
                headers=_HEADERS,
                json={"kind": "contract", "category": "intern", "valid_from": "2026-12-01"},
            ).status_code
            == 201
        )
        assert (
            admin.post(
                f"/api/tenant/staff/{helper_staff['id']}/relations",
                headers=_HEADERS,
                json={
                    "kind": "assignment",
                    "category": "intern",
                    "store_id": store_id,
                    "role": "実習生",
                    "valid_from": "2026-12-01",
                },
            ).status_code
            == 201
        )

        # 2026-12-10 ~ 2026-12-12 の一時権限を付与
        grant = admin.post(
            f"/api/tenant/access/accounts/{helper_staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": store_id,
                "valid_from": "2026-12-10",
                "valid_to": "2026-12-12",
            },
        )
        assert grant.status_code == 200, grant.text
        assert grant.json()["permissions"][0]["valid_from"] == "2026-12-10"
        assert grant.json()["permissions"][0]["valid_to"] == "2026-12-12"

        _login_tenant(helper, "corp-a", "intern_helper")

        clock = _MutableClock(datetime(2026, 12, 9, 12, 0, tzinfo=JAPAN_TIME).astimezone(UTC))
        monkeypatch.setattr(app.state.tenant_access_service, "_clock", clock)
        monkeypatch.setattr(app.state.medication_history_service, "_clock", clock)

        # 開始日前日: 自動拒否
        assert (
            app.state.tenant_access_service.list_accessible_stores(
                helper_staff["user_id"], "corp-a"
            ).stores
            == ()
        )
        assert helper.get(f"/api/tenant/stores/{store_id}").status_code == 403
        assert (
            helper.post(
                f"/api/tenant/medication-history/stores/{store_id}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-1"},
            ).status_code
            == 403
        )

        # 開始日当日 (2026-12-10) & 終了日当日 (2026-12-12): 許可
        for day in (10, 12):
            clock.current = datetime(2026, 12, day, 12, 0, tzinfo=JAPAN_TIME).astimezone(UTC)
            assert helper.get(f"/api/tenant/stores/{store_id}").status_code == 200
            assert (
                helper.post(
                    f"/api/tenant/medication-history/stores/{store_id}/patient-history",
                    headers=_HEADERS,
                    json={"patient_id": "patient-1"},
                ).status_code
                == 200
            )

        # 終了日翌日 (2026-12-13): 自動拒否
        clock.current = datetime(2026, 12, 13, 0, 1, tzinfo=JAPAN_TIME).astimezone(UTC)
        assert helper.get(f"/api/tenant/stores/{store_id}").status_code == 403
        assert (
            helper.post(
                f"/api/tenant/medication-history/stores/{store_id}/patient-history",
                headers=_HEADERS,
                json={"patient_id": "patient-1"},
            ).status_code
            == 403
        )


def test_qualification_guards_block_confirm_permission_and_appointment(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-12: 資格未登録・期限切れによる薬歴確定権限と管理薬剤師就任のブロックを検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app))
        today = datetime.now(JAPAN_TIME).date()
        yesterday = (today - timedelta(days=1)).isoformat()
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("資格店舗", "corp-a", effective_from=date(2024, 1, 1))
        ).id
        _login_tenant(admin, "corp-a", "admin")

        staff = admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "無資格",
                "given_name": "太郎",
                "login_id": "no_qual_user",
                "password": _PASSWORD,
            },
        ).json()

        # 保険薬剤師資格なしで medication_history_confirm 付与・同期 -> 422 ブロック
        grant_ng = admin.post(
            f"/api/tenant/access/accounts/{staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_confirm",
                "target_scope": "store",
                "store_id": store_id,
            },
        )
        assert grant_ng.status_code == 422
        assert grant_ng.json()["code"] == "INSURANCE_PHARMACIST_QUALIFICATION_REQUIRED"

        sync_ng = admin.post(
            f"/api/tenant/access/accounts/{staff['user_id']}/permissions/sync",
            headers=_HEADERS,
            json={
                "permissions": [
                    {
                        "operation": "medication_history_confirm",
                        "target_scope": "store",
                        "store_id": store_id,
                    }
                ]
            },
        )
        assert sync_ng.status_code == 422
        assert sync_ng.json()["code"] == "INSURANCE_PHARMACIST_QUALIFICATION_REQUIRED"

        # 期限切れの保険薬剤師資格でも 422 ブロック
        assert (
            admin.post(
                f"/api/tenant/staff/{staff['id']}/qualifications",
                headers=_HEADERS,
                json={
                    "kind": "保険薬剤師",
                    "identifier": "INS-EXPIRED",
                    "experience_years": "5",
                    "valid_from": "2020-01-01",
                    "valid_to": yesterday,
                },
            ).status_code
            == 201
        )
        grant_expired = admin.post(
            f"/api/tenant/access/accounts/{staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_confirm",
                "target_scope": "store",
                "store_id": store_id,
            },
        )
        assert grant_expired.status_code == 422
        assert grant_expired.json()["code"] == "INSURANCE_PHARMACIST_QUALIFICATION_REQUIRED"

        # 有効な保険薬剤師資格を登録すると付与成功（確認時点は保存済み0件から増加）
        assert (
            admin.post(
                f"/api/tenant/staff/{staff['id']}/qualifications",
                headers=_HEADERS,
                json={
                    "kind": "保険薬剤師",
                    "identifier": "INS-VALID",
                    "experience_years": "5",
                    "valid_from": "2024-01-01",
                },
            ).status_code
            == 201
        )
        grant_ok = admin.post(
            f"/api/tenant/access/accounts/{staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_confirm",
                "target_scope": "store",
                "store_id": store_id,
            },
        )
        assert grant_ok.status_code == 200

        # 薬剤師資格がないため管理薬剤師就任は 422 ブロック
        appt_ng = admin.post(
            f"/api/tenant/staff/{staff['id']}/appointments",
            headers=_HEADERS,
            json={
                "store_id": store_id,
                "valid_from": today.isoformat(),
                "tenure_from": today.isoformat(),
                "weekly_hours": "40",
            },
        )
        assert appt_ng.status_code == 422
        assert appt_ng.json()["code"] == "PHARMACIST_QUALIFICATION_REQUIRED"


def test_corporation_creation_templates_and_store_admin_affiliated_stores_view(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-13: 法人作成時の初期テンプレート適用と店舗管理者の他店舗所属閲覧を検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        new_corp_admin = stack.enter_context(TestClient(app))
        store_admin = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200
        created_corp = vendor.post(
            "/api/corporations",
            headers=_HEADERS,
            json={
                "category": "corporation",
                "name": "テンプレート検証薬局株式会社",
                "representative_name": "検証代表",
                "corporate_number": "9988776655443",
                "address": "東京都千代田区1-1",
            },
        )
        assert created_corp.status_code == 201, created_corp.text
        corp_id = created_corp.json()["id"]

        # ベンダーが初期管理者を発行してログイン
        init_admin = vendor.post(
            f"/api/vendor/corporations/{corp_id}/initial-admin",
            headers=_HEADERS,
            json={
                "family_name": "初期",
                "given_name": "管理者",
                "login_id": "init_admin",
                "password": _PASSWORD,
            },
        )
        assert init_admin.status_code == 201, init_admin.text

        _login_tenant(new_corp_admin, corp_id, "init_admin")

        # 作成直後から4種類の初期職種テンプレートが自動適用されていること
        titles = new_corp_admin.get("/api/tenant/access/job-titles")
        assert titles.status_code == 200
        by_key = {item["system_key"]: item for item in titles.json()}
        assert set(by_key.keys()) == {
            "pharmacist",
            "clerk",
            "dietitian",
            "dispensing_assistant",
        }

        # 法人側で調整可能（既存職種編集 + 新規職種追加）
        patch_clerk = new_corp_admin.patch(
            f"/api/tenant/access/job-titles/{by_key['clerk']['id']}",
            headers=_HEADERS,
            json={
                "name": "医療事務",
                "default_operations": ["medication_history_read", "personal_settings_manage"],
            },
        )
        assert patch_clerk.status_code == 200
        assert patch_clerk.json()["name"] == "医療事務"

        # 2店舗を作成し、店舗管理者の他店舗所属メタデータ閲覧＆編集制限を検証
        today = datetime.now(JAPAN_TIME).date()
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("A店舗", corp_id, effective_from=today)
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("B店舗", corp_id, effective_from=today)
        ).id

        sa_staff = new_corp_admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "A店",
                "given_name": "店長",
                "login_id": "sa_a",
                "password": _PASSWORD,
                "managed_store_ids": [store_a],
            },
        ).json()
        multi_staff = new_corp_admin.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "兼務",
                "given_name": "スタッフ",
                "login_id": "multi_staff",
                "password": _PASSWORD,
                "initial_permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_a,
                    },
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_b,
                    },
                ],
            },
        ).json()
        assert (
            new_corp_admin.post(
                f"/api/tenant/staff/{multi_staff['id']}/relations",
                headers=_HEADERS,
                json={
                    "kind": "assignment",
                    "category": "support",
                    "store_id": store_b,
                    "role": "応援薬剤師",
                    "valid_from": today.isoformat(),
                },
            ).status_code
            == 201
        )

        _login_tenant(store_admin, corp_id, "sa_a")
        detail = store_admin.get(f"/api/tenant/access/accounts/{multi_staff['user_id']}")
        assert detail.status_code == 200
        affiliated = {item["id"]: item for item in detail.json()["affiliated_stores"]}
        assert set(affiliated.keys()) == {store_a, store_b}
        assert affiliated[store_a]["editable"] is True
        assert affiliated[store_b]["editable"] is False
        assert affiliated[store_b]["name"] == "B店舗"
        assert "support" in affiliated[store_b]["assignment_categories"]

        # B店舗に対する権限変更は 403 拒否
        assert (
            store_admin.post(
                f"/api/tenant/access/accounts/{multi_staff['user_id']}/permissions/grant",
                headers=_HEADERS,
                json={
                    "operation": "medication_history_write",
                    "target_scope": "store",
                    "store_id": store_b,
                },
            ).status_code
            == 403
        )
        # 自身が管理する A店舗に対する変更は 200 許可
        assert (
            store_admin.post(
                f"/api/tenant/access/accounts/{multi_staff['user_id']}/permissions/grant",
                headers=_HEADERS,
                json={
                    "operation": "medication_history_write",
                    "target_scope": "store",
                    "store_id": store_a,
                },
            ).status_code
            == 200
        )
        assert sa_staff["id"]

        # sync_permissions で valid_from / valid_to を省略した場合は既存の期間限定権限を保持し、
        # 明示的に null を渡した場合のみ無期限化する（#4810002002）
        future_from = "2027-01-10"
        future_to = "2027-01-20"
        granted = new_corp_admin.post(
            f"/api/tenant/access/accounts/{multi_staff['user_id']}/permissions/grant",
            headers=_HEADERS,
            json={
                "operation": "medication_history_read",
                "target_scope": "store",
                "store_id": store_b,
                "valid_from": future_from,
                "valid_to": future_to,
            },
        )
        assert granted.status_code == 200, granted.text

        synced_omit = new_corp_admin.post(
            f"/api/tenant/access/accounts/{multi_staff['user_id']}/permissions/sync",
            headers=_HEADERS,
            json={
                "scope_store_id": store_b,
                "permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_b,
                    }
                ],
            },
        )
        assert synced_omit.status_code == 200, synced_omit.text
        b_perms = [
            p
            for p in synced_omit.json()["permissions"]
            if p["store_id"] == store_b and p["operation"] == "medication_history_read"
        ]
        assert len(b_perms) == 1
        assert b_perms[0]["valid_from"] == future_from
        assert b_perms[0]["valid_to"] == future_to

        synced_clear = new_corp_admin.post(
            f"/api/tenant/access/accounts/{multi_staff['user_id']}/permissions/sync",
            headers=_HEADERS,
            json={
                "scope_store_id": store_b,
                "permissions": [
                    {
                        "operation": "medication_history_read",
                        "target_scope": "store",
                        "store_id": store_b,
                        "valid_from": None,
                        "valid_to": None,
                    }
                ],
            },
        )
        assert synced_clear.status_code == 200, synced_clear.text
        b_perms_cleared = [
            p
            for p in synced_clear.json()["permissions"]
            if p["store_id"] == store_b and p["operation"] == "medication_history_read"
        ]
        assert len(b_perms_cleared) == 1
        assert b_perms_cleared[0]["valid_from"] is None
        assert b_perms_cleared[0]["valid_to"] is None
