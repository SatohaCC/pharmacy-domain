"""薬剤師異動届出と認可境界の統合テスト。"""

import io
from datetime import date
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_CHANGED_PASSWORD = "TenantChanged123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

# 対応ユースケース: track-pharmacist-regulatory-notices.md (AC-01)


def _login(client: TestClient, tenant_id: str, login_id: str) -> None:
    """法人ユーザーでログインする。初回はパスワード変更を済ませる。"""
    for password in (_PASSWORD, _CHANGED_PASSWORD):
        response = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": tenant_id,
                "login_id": login_id,
                "password": password,
            },
            headers=_HEADERS,
        )
        if response.status_code != 200:
            continue
        if response.json()["user"].get("must_change_password"):
            changed = client.post(
                "/api/auth/change-password",
                json={"current_password": password, "new_password": _CHANGED_PASSWORD},
                headers=_HEADERS,
            )
            assert changed.status_code == 200, changed.text
        return
    raise AssertionError(f"ログインできません: {tenant_id}/{login_id}")


def _setup_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    db_path = tmp_path / "pharmacist-notices.db"
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-pharmacist-notices",
        )
    )
    return app, TestClient(app)


def _register_staff(client: TestClient, login_id: str, **extra: object) -> dict:
    """法人管理者としてスタッフを登録する。"""
    response = client.post(
        "/api/tenant/staff",
        json={
            "family_name": "山田",
            "given_name": login_id,
            "login_id": login_id,
            "password": _PASSWORD,
            **extra,
        },
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text
    return cast(dict[Any, Any], response.json())


def _audit_count(db_path: str, resource_type: str) -> int:
    """包括監査ログの対象リソース件数を数える。"""
    from sqlalchemy import text as _text

    engine = create_app_engine(db_path)
    try:
        with engine.connect() as connection:
            return int(
                connection.execute(
                    _text(
                        "SELECT COUNT(*) FROM tenant_audit_logs "
                        "WHERE resource_type = :resource_type"
                    ),
                    {"resource_type": resource_type},
                ).scalar_one()
            )
    finally:
        engine.dispose()


def _draft_body(staff_id: str, store_id: str, recipient_kind: str, recipient: str) -> dict:
    return {
        "staff_id": staff_id,
        "store_id": store_id,
        "movement_kind": "transfer",
        "recipient_kind": recipient_kind,
        "recipient": recipient,
        "effective_date": "2026-04-01",
        "submission_deadline": "2026-04-30",
        "submission_copy_refs": ["copy-draft-1"],
    }


def test_multiple_recipients_independent_transitions_and_authorization(tmp_path: Path) -> None:
    """AC-01: 一つの異動に複数提出先を登録し、提出・受理・差戻しを独立して追跡できる。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "pharmacist-notices.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_other_tenant = app.state.store_commands.register_store(
            RegisterStoreInput("店舗C", "corp-b", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        target_staff = _register_staff(client, "pharm-1")
        staff_id = target_staff["id"]
        _register_staff(client, "staff-1")
        _register_staff(client, "mgr-a", managed_store_ids=[store_a])

        # 一つの異動（異動・2026-04-01）に地方厚生局と保健所の2件を登録する。
        bureau = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(staff_id, store_a, "regional_bureau", "地方厚生局"),
            headers=_HEADERS,
        )
        assert bureau.status_code == 201, bureau.text
        assert bureau.json()["status"] == "preparing"
        assert bureau.json()["is_accepted"] is False
        bureau_id = bureau.json()["id"]

        center = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(staff_id, store_a, "health_center", "保健所"),
            headers=_HEADERS,
        )
        assert center.status_code == 201, center.text
        center_id = center.json()["id"]

        # 同一異動・同一提出先の重複登録は409で拒否される。
        duplicate = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(staff_id, store_a, "regional_bureau", "地方厚生局"),
            headers=_HEADERS,
        )
        assert duplicate.status_code == 409, duplicate.text

        # 存在しないスタッフへの登録は404で遮断される。
        missing_staff = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body("staff-nonexistent", store_a, "health_center", "保健所"),
            headers=_HEADERS,
        )
        assert missing_staff.status_code == 404, missing_staff.text

        # 他法人の店舗への登録は404で遮断される。
        other_tenant_store = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(staff_id, store_other_tenant, "health_center", "保健所"),
            headers=_HEADERS,
        )
        assert other_tenant_store.status_code == 404, other_tenant_store.text

        # 地方厚生局分を提出し、差戻し、再提出して受理する。保健所分は影響を受けない。
        submitted = client.post(
            f"/api/tenant/pharmacist-notices/{bureau_id}/submit",
            json={"submission_copy_refs": ["bureau-copy-1"]},
            headers=_HEADERS,
        )
        assert submitted.status_code == 200, submitted.text

        returned = client.post(
            f"/api/tenant/pharmacist-notices/{bureau_id}/return",
            json={"return_reason": "提出先の誤り"},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["status"] == "returned"

        center_now = client.get(f"/api/tenant/pharmacist-notices/{center_id}")
        assert center_now.json()["status"] == "preparing"

        resubmitted = client.post(
            f"/api/tenant/pharmacist-notices/{bureau_id}/submit",
            json={"submission_copy_refs": ["bureau-copy-fixed"]},
            headers=_HEADERS,
        )
        assert resubmitted.status_code == 200, resubmitted.text

        accepted = client.post(
            f"/api/tenant/pharmacist-notices/{bureau_id}/accept",
            headers=_HEADERS,
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted"
        assert accepted.json()["is_accepted"] is True
        assert accepted.json()["history"] == [
            "submitted",
            "returned",
            "resubmitted",
            "accepted",
        ]

        # 保健所分は独立して提出できる。
        center_submitted = client.post(
            f"/api/tenant/pharmacist-notices/{center_id}/submit",
            json={"submission_copy_refs": ["center-copy-1"]},
            headers=_HEADERS,
        )
        assert center_submitted.status_code == 200, center_submitted.text
        assert center_submitted.json()["status"] == "submitted"

        listed = client.get("/api/tenant/pharmacist-notices", params={"staff_id": staff_id})
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 2

        # 監査ログに届出の記録が残る。
        assert _audit_count(db_path, "pharmacist_regulatory_notice") >= 6

        # 一般スタッフは参照も操作も拒否される。
        _login(client, "corp-a", "staff-1")
        assert (
            client.get("/api/tenant/pharmacist-notices", params={"store_id": store_a}).status_code
            == 403
        )

        # 担当店舗の店舗管理者は自店舗を操作できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_draft = client.post(
            "/api/tenant/pharmacist-notices/store-admin/drafts",
            json=_draft_body(staff_id, store_a, "independence_support", "自立支援担当"),
            headers=_HEADERS,
        )
        assert mgr_draft.status_code == 201, mgr_draft.text

        mgr_submit = client.post(
            f"/api/tenant/pharmacist-notices/store-admin/{mgr_draft.json()['id']}/submit",
            json={"submission_copy_refs": ["mgr-copy-1"]},
            headers=_HEADERS,
        )
        assert mgr_submit.status_code == 200, mgr_submit.text

        cross_store = client.post(
            "/api/tenant/pharmacist-notices/store-admin/drafts",
            json=_draft_body(staff_id, store_b, "health_center", "保健所"),
            headers=_HEADERS,
        )
        assert cross_store.status_code == 403

        mgr_list = client.get("/api/tenant/pharmacist-notices")
        assert mgr_list.status_code == 200, mgr_list.text
        assert all(item["store_id"] == store_a for item in mgr_list.json()["items"])
        assert (
            client.get("/api/tenant/pharmacist-notices", params={"store_id": store_b}).status_code
            == 403
        )

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(f"/api/tenant/pharmacist-notices/{bureau_id}")
        assert cross.status_code == 404


def test_reads_do_not_acquire_write_lock(tmp_path: Path, monkeypatch) -> None:
    """AC-01 / TC-01: 届出の参照（GET）は書込ロックを取得せず、参照監査も記録されること。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "pharmacist-notices.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        target_staff = _register_staff(client, "pharm-1")
        draft = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(target_staff["id"], store_a, "regional_bureau", "地方厚生局"),
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        notice_id = draft.json()["id"]
        audit_before = _audit_count(db_path, "pharmacist_regulatory_notice")

        def _forbidden_lock(*args: object, **kwargs: object) -> None:
            raise AssertionError("参照系で書込ロックを取得しました")

        monkeypatch.setattr(
            "app.infrastructure.persistence.staff_regulatory_notice_repository"
            ".begin_write_transaction",
            _forbidden_lock,
        )
        listed = client.get("/api/tenant/pharmacist-notices", params={"store_id": store_a})
        assert listed.status_code == 200, listed.text
        listed_all = client.get("/api/tenant/pharmacist-notices")
        assert listed_all.status_code == 200, listed_all.text
        fetched = client.get(f"/api/tenant/pharmacist-notices/{notice_id}")
        assert fetched.status_code == 200, fetched.text

        # 参照監査ログが書込ロックなしで追記されている。
        assert _audit_count(db_path, "pharmacist_regulatory_notice") > audit_before


def test_list_without_store_filter_rejects_general_staff(tmp_path: Path) -> None:
    """AC-01 / TC-01: 店舗未指定の一覧取得でも一般スタッフは拒否されること。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        target_staff = _register_staff(client, "pharm-1")
        _register_staff(client, "staff-1")

        draft = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(target_staff["id"], store_a, "regional_bureau", "地方厚生局"),
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text

        # 一般スタッフは店舗指定なしの一覧取得も拒否される。
        _login(client, "corp-a", "staff-1")
        denied_list = client.get("/api/tenant/pharmacist-notices")
        assert denied_list.status_code == 403, denied_list.text
        denied_staff_filter = client.get(
            "/api/tenant/pharmacist-notices", params={"staff_id": target_staff["id"]}
        )
        assert denied_staff_filter.status_code == 403, denied_staff_filter.text


def test_invalid_list_params_and_notice_id_return_422(tmp_path: Path) -> None:
    """AC-02 / AC-03 / TC-02・TC-03: 不正な一覧パラメータ・届出IDが500でなく422になること。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "pharmacist-notices.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        target_staff = _register_staff(client, "pharm-1")

        draft = client.post(
            "/api/tenant/pharmacist-notices/drafts",
            json=_draft_body(target_staff["id"], store_a, "regional_bureau", "地方厚生局"),
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        notice_id = draft.json()["id"]

        # 不正な列挙値・店舗IDは422（500にしない）。
        for params in (
            {"movement_kind": "bogus"},
            {"recipient_kind": "bogus"},
            {"status": "bogus"},
            {"store_id": "不正な店舗ID!"},
        ):
            response = client.get("/api/tenant/pharmacist-notices", params=params)
            assert response.status_code == 422, (params, response.text)

        # 空白のみ・不正形式の届出IDでの提出は422（500にしない）。
        blank_submit = client.post(
            "/api/tenant/pharmacist-notices/%20%20/submit",
            json={"submission_copy_refs": ["copy-1"]},
            headers=_HEADERS,
        )
        assert blank_submit.status_code == 422, blank_submit.text
        invalid_submit = client.post(
            "/api/tenant/pharmacist-notices/不正なID!/submit",
            json={"submission_copy_refs": ["copy-1"]},
            headers=_HEADERS,
        )
        assert invalid_submit.status_code == 422, invalid_submit.text

        # 正常な提出は成功し、改訂の記録者に操作者が保存される。
        submitted = client.post(
            f"/api/tenant/pharmacist-notices/{notice_id}/submit",
            json={"submission_copy_refs": ["copy-1"]},
            headers=_HEADERS,
        )
        assert submitted.status_code == 200, submitted.text

    from sqlalchemy import text as _text

    engine = create_app_engine(db_path)
    try:
        with engine.connect() as connection:
            admin_user_id = connection.execute(
                _text("SELECT id FROM auth_users WHERE login_id = 'admin' AND tenant_id = 'corp-a'")
            ).scalar_one()
            recorded_by_values = (
                connection.execute(
                    _text(
                        "SELECT DISTINCT recorded_by FROM pharmacist_regulatory_notice_revisions "
                        "WHERE notice_id = :notice_id"
                    ),
                    {"notice_id": notice_id},
                )
                .scalars()
                .all()
            )
            assert recorded_by_values == [admin_user_id]
    finally:
        engine.dispose()


def test_vendor_list_requires_active_vendor_role(tmp_path: Path, monkeypatch) -> None:
    """AC-04 / TC-04: ベンダー一覧は有効なベンダーロールを持つアカウントのみ参照できること。"""
    from app.cli.bootstrap_vendor_admin import main as cli_main

    _app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "pharmacist-notices.db")
    monkeypatch.setenv("DATABASE_PATH", db_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("VendorAdmin123!\n"))
    assert (
        cli_main(
            [
                "--email",
                "admin@vendor.example.com",
                "--name",
                "ベンダー管理者",
                "--password-stdin",
            ]
        )
        == 0
    )
    with client:
        # ベンダー管理者は一覧を参照できる。
        admin_login = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
            headers=_HEADERS,
        )
        assert admin_login.status_code == 200, admin_login.text
        admin_list = client.get("/api/vendor/pharmacist-notices")
        assert admin_list.status_code == 200, admin_list.text

        # ベンダー社員を作成し、パスワード変更後に一覧を参照できる。
        created_member = client.post(
            "/api/vendor/users",
            json={
                "email": "member@vendor.example.com",
                "password": "VendorMember123!",
                "display_name": "ベンダー社員",
                "roles": ["vendor_member"],
            },
            headers=_HEADERS,
        )
        assert created_member.status_code == 201, created_member.text
        client.post("/api/auth/logout", headers=_HEADERS)
        member_login = client.post(
            "/api/auth/login",
            json={"email": "member@vendor.example.com", "password": "VendorMember123!"},
            headers=_HEADERS,
        )
        assert member_login.status_code == 200, member_login.text
        changed = client.post(
            "/api/auth/change-password",
            headers=_HEADERS,
            json={
                "current_password": "VendorMember123!",
                "new_password": "VendorMemberChanged123!",
            },
        )
        assert changed.status_code == 200, changed.text
        member_list = client.get("/api/vendor/pharmacist-notices")
        assert member_list.status_code == 200, member_list.text

        # ロールを失ったベンダーアカウントは参照できない。
        from sqlalchemy import text as _text

        engine = create_app_engine(db_path)
        try:
            with engine.begin() as connection:
                member_user_id = connection.execute(
                    _text("SELECT id FROM auth_users WHERE email = 'member@vendor.example.com'")
                ).scalar_one()
                connection.execute(
                    _text("DELETE FROM auth_role_assignments WHERE user_id = :user_id"),
                    {"user_id": member_user_id},
                )
        finally:
            engine.dispose()
        denied_list = client.get("/api/vendor/pharmacist-notices")
        assert denied_list.status_code == 403, denied_list.text
