"""定期行政報告・医療安全点検と認可境界の統合テスト。"""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_CHANGED_PASSWORD = "TenantChanged123!"
_VENDOR_PASSWORD = "VendorExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

# 対応ユースケース: manage-periodic-regulatory-reports.md (AC-01)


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


def _login_vendor(client: TestClient) -> None:
    """ベンダー管理者でログインする。"""
    response = client.post(
        "/api/auth/login",
        json={
            "scope_type": "vendor",
            "email": "vendor@example.com",
            "password": _VENDOR_PASSWORD,
        },
    )
    assert response.status_code == 200, response.text


def _setup_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    db_path = tmp_path / "periodic-reports.db"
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
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-periodic-reports",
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


def _draft_body(store_id: str, kind: str) -> dict:
    return {
        "store_id": store_id,
        "kind": kind,
        "target_period_start": "2025-04-01",
        "target_period_end": "2026-03-31",
        "submission_deadline": "2026-05-31",
        "recipient": "地方厚生局",
        "submission_copy_refs": ["copy-draft-1"],
    }


def test_submit_return_resubmit_accept_and_authorization(tmp_path: Path) -> None:
    """AC-01: 報告種別ごとの提出・差戻し・受理と提出控え確認、認可境界、監査記録を検証する。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "periodic-reports.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        _register_staff(client, "staff-1")
        _register_staff(client, "viewer-1", admin_role="corporation_viewer")
        _register_staff(client, "mgr-a", managed_store_ids=[store_a])

        # G-MIS 報告の下書きは準備中であり受理扱いにしない。
        gmis = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "g_mis"),
            headers=_HEADERS,
        )
        assert gmis.status_code == 201, gmis.text
        assert gmis.json()["status"] == "preparing"
        assert gmis.json()["is_accepted"] is False
        gmis_id = gmis.json()["id"]

        # 提出控えがない提出は拒否される。
        no_copy = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json={**_draft_body(store_a, "narcotics_annual"), "submission_copy_refs": []},
            headers=_HEADERS,
        )
        assert no_copy.status_code == 201, no_copy.text
        rejected = client.post(
            f"/api/tenant/periodic-reports/reports/{no_copy.json()['id']}/submit",
            json={"submission_copy_refs": []},
            headers=_HEADERS,
        )
        assert rejected.status_code == 422, rejected.text

        # 提出し、差戻し、再提出して受理する。
        submitted = client.post(
            f"/api/tenant/periodic-reports/reports/{gmis_id}/submit",
            json={"submission_copy_refs": ["gmis-copy-2026-05"]},
            headers=_HEADERS,
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["status"] == "submitted"
        assert submitted.json()["is_accepted"] is False

        returned = client.post(
            f"/api/tenant/periodic-reports/reports/{gmis_id}/return",
            json={"return_reason": "対象期間の記載誤り"},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["status"] == "returned"
        assert returned.json()["return_reason"] == "対象期間の記載誤り"

        resubmitted = client.post(
            f"/api/tenant/periodic-reports/reports/{gmis_id}/submit",
            json={"submission_copy_refs": ["gmis-copy-fixed-2"]},
            headers=_HEADERS,
        )
        assert resubmitted.status_code == 200, resubmitted.text
        assert resubmitted.json()["submission_copy_refs"] == ["gmis-copy-fixed-2"]

        accepted = client.post(
            f"/api/tenant/periodic-reports/reports/{gmis_id}/accept",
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

        # 麻薬年間届も種別ごとに管理できる。
        narcotics = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "narcotics_annual"),
            headers=_HEADERS,
        )
        assert narcotics.status_code == 201, narcotics.text
        narcotics_submitted = client.post(
            f"/api/tenant/periodic-reports/reports/{narcotics.json()['id']}/submit",
            json={"submission_copy_refs": ["narcotics-copy-2026"]},
            headers=_HEADERS,
        )
        assert narcotics_submitted.json()["kind"] == "narcotics_annual"

        # 医療安全点検を記録し、不適合項目を確認できる。
        inspection = client.post(
            "/api/tenant/periodic-reports/inspections",
            json={
                "store_id": store_a,
                "target_period_start": "2026-04-01",
                "target_period_end": "2026-06-30",
                "guideline_ref": "医療安全管理指針2026",
                "procedure_refs": ["手順書-01"],
                "findings": ["手順書の周知不足"],
                "items": [
                    {
                        "item_code": "safety-01",
                        "item_name": "インシデント報告手順",
                        "result": "compliant",
                    },
                    {
                        "item_code": "safety-02",
                        "item_name": "手順書の周知",
                        "result": "non_compliant",
                        "note": "掲示が未実施",
                    },
                ],
            },
            headers=_HEADERS,
        )
        assert inspection.status_code == 201, inspection.text
        assert inspection.json()["has_non_compliance"] is True

        listed_inspections = client.get(
            "/api/tenant/periodic-reports/inspections", params={"store_id": store_a}
        )
        assert listed_inspections.status_code == 200, listed_inspections.text
        assert listed_inspections.json()["total"] == 1

        # 監査ログに報告・点検の記録が残る。
        assert _audit_count(db_path, "periodic_regulatory_report") >= 5
        assert _audit_count(db_path, "medical_safety_inspection") >= 1

        # 法人一般者は参照のみ可能で更新は拒否される。
        _login(client, "corp-a", "viewer-1")
        listed = client.get("/api/tenant/periodic-reports/reports", params={"store_id": store_a})
        assert listed.status_code == 200, listed.text
        denied = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "july_periodic"),
            headers=_HEADERS,
        )
        assert denied.status_code == 403

        # 一般スタッフは参照も操作も拒否される。
        _login(client, "corp-a", "staff-1")
        assert (
            client.get(
                "/api/tenant/periodic-reports/reports",
                params={"store_id": store_a},
            ).status_code
            == 403
        )

        # 担当店舗の店舗管理者は自店舗を操作できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_draft = client.post(
            "/api/tenant/periodic-reports/store-admin/reports/drafts",
            json=_draft_body(store_a, "july_periodic"),
            headers=_HEADERS,
        )
        assert mgr_draft.status_code == 201, mgr_draft.text
        cross_store = client.post(
            "/api/tenant/periodic-reports/store-admin/reports/drafts",
            json=_draft_body(store_b, "july_periodic"),
            headers=_HEADERS,
        )
        assert cross_store.status_code == 403
        # 担当店舗の店舗管理者は自店舗のみ参照でき、権限外店舗は拒否される。
        mgr_list = client.get("/api/tenant/periodic-reports/reports")
        assert mgr_list.status_code == 200, mgr_list.text
        assert all(item["store_id"] == store_a for item in mgr_list.json()["items"])
        assert (
            client.get(f"/api/tenant/periodic-reports/reports/{mgr_draft.json()['id']}").status_code
            == 200
        )
        assert (
            client.get(
                "/api/tenant/periodic-reports/reports", params={"store_id": store_b}
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/tenant/periodic-reports/inspections", params={"store_id": store_a}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/tenant/periodic-reports/inspections", params={"store_id": store_b}
            ).status_code
            == 403
        )

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(f"/api/tenant/periodic-reports/reports/{gmis_id}")
        assert cross.status_code == 404

        # ベンダーは参照のみ可能で書込は拒否される。
        _login_vendor(client)
        vendor_list = client.get("/api/vendor/periodic-reports/reports")
        assert vendor_list.status_code == 200, vendor_list.text
        vendor_write = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "g_mis"),
            headers=_HEADERS,
        )
        assert vendor_write.status_code == 403


def test_reads_do_not_acquire_write_lock(tmp_path: Path, monkeypatch) -> None:
    """AC-01 / TC-01: 報告・点検の参照（GET）は書込ロックを取得しないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        draft = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "g_mis"),
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        report_id = draft.json()["id"]

        def _forbidden_lock(*args: object, **kwargs: object) -> None:
            raise AssertionError("参照系で書込ロックを取得しました")

        monkeypatch.setattr(
            "app.infrastructure.persistence.periodic_report_repository.begin_write_transaction",
            _forbidden_lock,
        )
        listed = client.get("/api/tenant/periodic-reports/reports", params={"store_id": store_a})
        assert listed.status_code == 200, listed.text
        fetched = client.get(f"/api/tenant/periodic-reports/reports/{report_id}")
        assert fetched.status_code == 200, fetched.text
        inspections = client.get(
            "/api/tenant/periodic-reports/inspections", params={"store_id": store_a}
        )
        assert inspections.status_code == 200, inspections.text

        _login_vendor(client)
        vendor_listed = client.get("/api/vendor/periodic-reports/reports")
        assert vendor_listed.status_code == 200, vendor_listed.text


def test_unfiltered_list_rejects_general_staff_and_stores_recorder(tmp_path: Path) -> None:
    """AC-02（補完）: 店舗未指定の一覧で一般スタッフを403とし、改訂の記録者を保存すること。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "periodic-reports.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        _register_staff(client, "staff-1")
        draft = client.post(
            "/api/tenant/periodic-reports/reports/drafts",
            json=_draft_body(store_a, "g_mis"),
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        report_id = draft.json()["id"]

        # 一般スタッフは店舗未指定の一覧参照も拒否される。
        _login(client, "corp-a", "staff-1")
        denied_reports = client.get("/api/tenant/periodic-reports/reports")
        assert denied_reports.status_code == 403, denied_reports.text
        denied_inspections = client.get("/api/tenant/periodic-reports/inspections")
        assert denied_inspections.status_code == 403, denied_inspections.text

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
                        "SELECT DISTINCT recorded_by FROM periodic_regulatory_report_revisions "
                        "WHERE report_id = :report_id"
                    ),
                    {"report_id": report_id},
                )
                .scalars()
                .all()
            )
            assert recorded_by_values == [admin_user_id]
    finally:
        engine.dispose()
