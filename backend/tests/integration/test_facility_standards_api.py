"""施設基準の適合性評価・行政届出と認可境界の統合テスト。"""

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

# 対応ユースケース: assess-and-file-facility-standards.md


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
    db_path = tmp_path / "facility-standards.db"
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
            jwt_secret_key="test-secret-key-for-facility-standards",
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


def test_assess_file_confirm_and_authorization(tmp_path: Path) -> None:
    """評価・届出・受理確認と認可境界・監査記録を検証する。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "facility-standards.db")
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

        # 外部実績サマリーを登録する。
        summary = client.post(
            "/api/tenant/facility-standards/external-summaries",
            json={
                "store_id": store_a,
                "target_period_start": "2025-05-01",
                "target_period_end": "2026-04-30",
                "source_note": "譲受元薬局の月次実績報告",
                "summary_values": [["rx_count", "1200"]],
            },
            headers=_HEADERS,
        )
        assert summary.status_code == 201, summary.text
        summary_id = summary.json()["id"]

        # AC-01: 未確認の実績IDを根拠にした評価は判定不能となり受理扱いにならない。
        indeterminate = client.post(
            "/api/tenant/facility-standards/assessments",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "standard_code": "dispensing-basic",
                "verified_evidence_ids": ["missing-evidence-1"],
            },
            headers=_HEADERS,
        )
        assert indeterminate.status_code == 201, indeterminate.text
        assert indeterminate.json()["result"] == "indeterminate"
        assert indeterminate.json()["effective_for_billing"] is False

        # 根拠がそろった評価は充足となり、評価自体は算定有効にしない。
        satisfied = client.post(
            "/api/tenant/facility-standards/assessments",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "standard_code": "dispensing-basic",
                "evidence_refs": ["ledger-2026-04"],
                "external_summary_id": summary_id,
            },
            headers=_HEADERS,
        )
        assert satisfied.status_code == 201, satisfied.text
        assert satisfied.json()["result"] == "satisfied"
        assert satisfied.json()["effective_for_billing"] is False
        assessment_id = satisfied.json()["id"]

        # 届出の下書きは準備中であり算定有効にしない。
        draft = client.post(
            "/api/tenant/facility-standards/notifications/drafts",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "kind": "new",
                "assessment_id": assessment_id,
                "evidence_refs": ["ledger-2026-04"],
                "applicable_from": "2026-05-01",
            },
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        assert draft.json()["status"] == "preparing"
        assert draft.json()["effective_for_billing"] is False
        notification_id = draft.json()["id"]

        # 提出済みの段階では算定有効にしない。
        submitted = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/submit",
            json={"evidence_refs": ["ledger-2026-04", "summary-2026-04"]},
            headers=_HEADERS,
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["status"] == "submitted"
        assert submitted.json()["effective_for_billing"] is False
        assert submitted.json()["evidence_refs"] == ["ledger-2026-04", "summary-2026-04"]

        # 受理確認で算定有効となり、適用期間内のみ有効である。
        confirmed = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/confirm",
            headers=_HEADERS,
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["status"] == "confirmed"
        assert confirmed.json()["effective_for_billing"] is True
        assert confirmed.json()["history"] == ["submitted", "confirmed"]

        # 監査ログに評価・届出の記録が残る。
        assert _audit_count(db_path, "facility_standard_notification") >= 3
        assert _audit_count(db_path, "facility_compliance_assessment") >= 2

        # 法人一般者は参照のみ可能で更新は拒否される。
        _login(client, "corp-a", "viewer-1")
        listed = client.get(
            "/api/tenant/facility-standards/assessments",
            params={"store_id": store_a},
        )
        assert listed.status_code == 200, listed.text
        assert len(listed.json()["items"]) == 2
        denied = client.post(
            "/api/tenant/facility-standards/assessments",
            json={"store_id": store_a, "requirement_version_id": "req-r8-001"},
            headers=_HEADERS,
        )
        assert denied.status_code == 403

        # 一般スタッフは参照も操作も拒否される。
        _login(client, "corp-a", "staff-1")
        assert (
            client.get(
                "/api/tenant/facility-standards/assessments",
                params={"store_id": store_a},
            ).status_code
            == 403
        )

        # 担当店舗の店舗管理者は自店舗を操作できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_summary = client.post(
            "/api/tenant/facility-standards/store-admin/external-summaries",
            json={
                "store_id": store_a,
                "target_period_start": "2025-05-01",
                "target_period_end": "2026-04-30",
                "source_note": "店舗管理者の報告",
            },
            headers=_HEADERS,
        )
        assert mgr_summary.status_code == 201, mgr_summary.text
        cross_store = client.post(
            "/api/tenant/facility-standards/store-admin/external-summaries",
            json={
                "store_id": store_b,
                "target_period_start": "2025-05-01",
                "target_period_end": "2026-04-30",
                "source_note": "権限外店舗の報告",
            },
            headers=_HEADERS,
        )
        assert cross_store.status_code == 403

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(
            f"/api/tenant/facility-standards/notifications/{notification_id}",
        )
        assert cross.status_code == 404

        # ベンダーは参照のみ可能で書込は拒否される。
        _login_vendor(client)
        vendor_list = client.get("/api/vendor/facility-standards/assessments")
        assert vendor_list.status_code == 200, vendor_list.text
        vendor_write = client.post(
            "/api/tenant/facility-standards/assessments",
            json={"store_id": store_a, "requirement_version_id": "req-r8-001"},
            headers=_HEADERS,
        )
        assert vendor_write.status_code == 403


def test_correction_keeps_submitted_evidence_frozen(tmp_path: Path) -> None:
    """補正・再提出が改訂履歴として記録され提出内容が固定されることを検証する。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")

        draft = client.post(
            "/api/tenant/facility-standards/notifications/drafts",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-002",
                "kind": "change",
                "evidence_refs": ["ledger-2026-04"],
                "applicable_from": "2026-06-01",
            },
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        notification_id = draft.json()["id"]

        submitted = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/submit",
            json={"evidence_refs": ["ledger-2026-04"]},
            headers=_HEADERS,
        )
        assert submitted.json()["evidence_refs"] == ["ledger-2026-04"]

        correcting = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/correct",
            headers=_HEADERS,
        )
        assert correcting.json()["status"] == "correcting"
        assert correcting.json()["evidence_refs"] == ["ledger-2026-04"]
        assert correcting.json()["effective_for_billing"] is False

        resubmitted = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/submit",
            json={"evidence_refs": ["ledger-2026-04-fixed"]},
            headers=_HEADERS,
        )
        assert resubmitted.json()["status"] == "submitted"
        assert resubmitted.json()["evidence_refs"] == ["ledger-2026-04-fixed"]
        assert resubmitted.json()["history"] == [
            "submitted",
            "correction_started",
            "submitted",
        ]

        withdrawn = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/withdraw",
            headers=_HEADERS,
        )
        assert withdrawn.json()["status"] == "withdrawn"
        assert withdrawn.json()["effective_for_billing"] is False

        # 未充足評価の届出提出は 422 拒否、他法人の確認済み実績は使用不可。
        from sqlalchemy import insert as sa_insert

        from app.infrastructure.persistence.database import (
            create_app_engine,
            staff_professional_development_revisions_table,
        )

        _login(client, "corp-b", "admin")
        other_staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "他法人",
                "given_name": "薬剤師",
                "login_id": "other-pd",
                "password": _PASSWORD,
            },
            headers=_HEADERS,
        )
        assert other_staff.status_code == 201, other_staff.text
        other_staff_id = other_staff.json()["id"]

        engine = create_app_engine(str(tmp_path / "facility-standards.db"))
        try:
            with engine.begin() as conn:
                conn.execute(
                    sa_insert(staff_professional_development_revisions_table).values(
                        record_id="pd-other-verified",
                        recorded_at="2026-03-01T00:00:00+00:00",
                        staff_id=other_staff_id,
                        category="training",
                        title="他法人研修",
                        organizer="薬剤師会",
                        occurred_on="2026-03-01",
                        valid_from="2026-03-01",
                        valid_to=None,
                        evaluation_framework="地域支援体制加算",
                        evidence_reference="CERT-OTHER",
                        verification_status="verified",
                        verified_by="admin-corp-b",
                        verified_at="2026-03-02T00:00:00+00:00",
                        verification_note=None,
                        recorded_by="admin-corp-b",
                    )
                )
        finally:
            engine.dispose()

        _login(client, "corp-a", "admin")

        indet_assess = client.post(
            "/api/tenant/facility-standards/assessments",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-002",
                "standard_code": "regional-support-1",
                "verified_evidence_ids": ["pd-other-verified"],
            },
            headers=_HEADERS,
        )
        assert indet_assess.status_code == 201, indet_assess.text
        assert indet_assess.json()["result"] == "indeterminate"

        indet_draft = client.post(
            "/api/tenant/facility-standards/notifications/drafts",
            json={
                "kind": "new",
                "store_id": store_a,
                "requirement_version_id": "req-r8-002",
                "assessment_id": indet_assess.json()["id"],
                "applicable_from": "2026-05-01",
                "evidence_refs": ["ledger-2026-04"],
            },
            headers=_HEADERS,
        )
        assert indet_draft.status_code == 201, indet_draft.text
        bad_submit = client.post(
            f"/api/tenant/facility-standards/notifications/{indet_draft.json()['id']}/submit",
            json={"evidence_refs": ["ledger-2026-04"]},
            headers=_HEADERS,
        )
        assert bad_submit.status_code == 422, bad_submit.text


def test_assessment_with_summary_ref_but_no_summary_is_indeterminate(
    tmp_path: Path,
) -> None:
    """AC-01 / TC-01: summary: 参照のみでサマリー未指定の評価は判定不能になること。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")

        assessed = client.post(
            "/api/tenant/facility-standards/assessments",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "standard_code": "dispensing-basic",
                "evidence_refs": ["summary:generic_ratio"],
            },
            headers=_HEADERS,
        )
        assert assessed.status_code == 201, assessed.text
        assert assessed.json()["result"] == "indeterminate"
        assert assessed.json()["effective_for_billing"] is False


def test_submit_keeps_draft_evidence_when_linked_assessment_has_none(
    tmp_path: Path,
) -> None:
    """AC-02 / TC-02: 下書き根拠を保持したまま提出でき、紐づき評価の空根拠で上書きされないこと。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "facility-standards.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")

        # 根拠参照なしでも充足となる評価（根拠スナップショットは空）。
        assessed = client.post(
            "/api/tenant/facility-standards/assessments",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "standard_code": "dispensing-basic",
                "evidence_refs": [],
            },
            headers=_HEADERS,
        )
        assert assessed.status_code == 201, assessed.text
        assert assessed.json()["result"] == "satisfied"
        assert assessed.json()["evidence_refs"] == []
        assessment_id = assessed.json()["id"]

        draft = client.post(
            "/api/tenant/facility-standards/notifications/drafts",
            json={
                "store_id": store_a,
                "requirement_version_id": "req-r8-001",
                "kind": "new",
                "assessment_id": assessment_id,
                "evidence_refs": ["draft-evidence-1"],
                "applicable_from": "2026-05-01",
            },
            headers=_HEADERS,
        )
        assert draft.status_code == 201, draft.text
        notification_id = draft.json()["id"]

        # evidence_refs 未指定で提出しても、下書きの根拠が空で上書きされず提出できる。
        submitted = client.post(
            f"/api/tenant/facility-standards/notifications/{notification_id}/submit",
            json={},
            headers=_HEADERS,
        )
        assert submitted.status_code == 200, submitted.text
        assert submitted.json()["status"] == "submitted"
        assert submitted.json()["evidence_refs"] == ["draft-evidence-1"]

    # 改訂の記録者に、ログインした操作者（corp-a の admin）が保存される。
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
                        "SELECT DISTINCT recorded_by FROM facility_standard_notification_revisions "
                        "WHERE notification_id = :notification_id"
                    ),
                    {"notification_id": notification_id},
                )
                .scalars()
                .all()
            )
            assert recorded_by_values == [admin_user_id]
    finally:
        engine.dispose()


def test_store_admin_read_boundaries_for_facility_standards(tmp_path: Path) -> None:
    """AC-04: 施設基準参照 API が店舗管理者の担当範囲と各ロール境界に一致することを検証する。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_c = app.state.store_commands.register_store(
            RegisterStoreInput("店舗C", "corp-b", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        _register_staff(client, "staff-1")
        _register_staff(client, "viewer-1", admin_role="corporation_viewer")
        _register_staff(client, "mgr-a", managed_store_ids=[store_a])

        notif_ids: dict[str, str] = {}
        for store_id, note in ((store_a, "店舗A実績"), (store_b, "店舗B実績")):
            summary = client.post(
                "/api/tenant/facility-standards/external-summaries",
                json={
                    "store_id": store_id,
                    "target_period_start": "2025-05-01",
                    "target_period_end": "2026-04-30",
                    "source_note": note,
                },
                headers=_HEADERS,
            )
            assert summary.status_code == 201, summary.text
            assessed = client.post(
                "/api/tenant/facility-standards/assessments",
                json={"store_id": store_id, "requirement_version_id": "req-r8-001"},
                headers=_HEADERS,
            )
            assert assessed.status_code == 201, assessed.text
            draft = client.post(
                "/api/tenant/facility-standards/notifications/drafts",
                json={
                    "store_id": store_id,
                    "requirement_version_id": "req-r8-001",
                    "kind": "new",
                },
                headers=_HEADERS,
            )
            assert draft.status_code == 201, draft.text
            notif_ids[store_id] = draft.json()["id"]

        _login(client, "corp-b", "admin")
        summary_c = client.post(
            "/api/tenant/facility-standards/external-summaries",
            json={
                "store_id": store_c,
                "target_period_start": "2025-05-01",
                "target_period_end": "2026-04-30",
                "source_note": "店舗C実績",
            },
            headers=_HEADERS,
        )
        assert summary_c.status_code == 201, summary_c.text
        assessed_c = client.post(
            "/api/tenant/facility-standards/assessments",
            json={"store_id": store_c, "requirement_version_id": "req-r8-001"},
            headers=_HEADERS,
        )
        assert assessed_c.status_code == 201, assessed_c.text
        draft_c = client.post(
            "/api/tenant/facility-standards/notifications/drafts",
            json={
                "store_id": store_c,
                "requirement_version_id": "req-r8-001",
                "kind": "new",
            },
            headers=_HEADERS,
        )
        assert draft_c.status_code == 201, draft_c.text
        notif_c = draft_c.json()["id"]

        # 店舗管理者は担当店舗のみ参照でき、他店舗は403、他法人は404となる。
        _login(client, "corp-a", "mgr-a")
        summaries_a = client.get(
            "/api/tenant/facility-standards/external-summaries",
            params={"store_id": store_a},
        )
        assert summaries_a.status_code == 200, summaries_a.text
        assert [item["store_id"] for item in summaries_a.json()] == [store_a]
        assert (
            client.get(
                "/api/tenant/facility-standards/external-summaries",
                params={"store_id": store_b},
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/tenant/facility-standards/external-summaries",
                params={"store_id": store_c},
            ).status_code
            == 404
        )

        assessments_a = client.get(
            "/api/tenant/facility-standards/assessments",
            params={"store_id": store_a},
        )
        assert assessments_a.status_code == 200, assessments_a.text
        assert {item["store_id"] for item in assessments_a.json()["items"]} == {store_a}
        assert (
            client.get(
                "/api/tenant/facility-standards/assessments",
                params={"store_id": store_b},
            ).status_code
            == 403
        )
        assessments_all = client.get("/api/tenant/facility-standards/assessments")
        assert assessments_all.status_code == 200, assessments_all.text
        assert {item["store_id"] for item in assessments_all.json()["items"]} == {store_a}

        notifications_a = client.get(
            "/api/tenant/facility-standards/notifications",
            params={"store_id": store_a},
        )
        assert notifications_a.status_code == 200, notifications_a.text
        assert {item["store_id"] for item in notifications_a.json()["items"]} == {store_a}
        assert (
            client.get(
                "/api/tenant/facility-standards/notifications",
                params={"store_id": store_b},
            ).status_code
            == 403
        )
        notifications_all = client.get("/api/tenant/facility-standards/notifications")
        assert notifications_all.status_code == 200, notifications_all.text
        assert {item["store_id"] for item in notifications_all.json()["items"]} == {store_a}

        assert (
            client.get(
                f"/api/tenant/facility-standards/notifications/{notif_ids[store_a]}"
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/tenant/facility-standards/notifications/{notif_ids[store_b]}"
            ).status_code
            == 403
        )
        assert (
            client.get(f"/api/tenant/facility-standards/notifications/{notif_c}").status_code == 404
        )

        # 一般スタッフは店舗指定有無にかかわらず全参照 API で 403 となる。
        _login(client, "corp-a", "staff-1")
        assert (
            client.get(
                "/api/tenant/facility-standards/external-summaries",
                params={"store_id": store_a},
            ).status_code
            == 403
        )
        assert client.get("/api/tenant/facility-standards/assessments").status_code == 403
        assert client.get("/api/tenant/facility-standards/notifications").status_code == 403
        assert (
            client.get(
                f"/api/tenant/facility-standards/notifications/{notif_ids[store_a]}"
            ).status_code
            == 403
        )

        # 法人一般者は自法人全店舗を参照でき、書込は 403 となる。
        _login(client, "corp-a", "viewer-1")
        assert (
            client.get(
                "/api/tenant/facility-standards/external-summaries",
                params={"store_id": store_a},
            ).status_code
            == 200
        )
        viewer_assessments = client.get("/api/tenant/facility-standards/assessments")
        assert viewer_assessments.status_code == 200, viewer_assessments.text
        assert {item["store_id"] for item in viewer_assessments.json()["items"]} == {
            store_a,
            store_b,
        }
        assert client.get("/api/tenant/facility-standards/notifications").status_code == 200
        assert (
            client.post(
                "/api/tenant/facility-standards/store-admin/external-summaries",
                json={
                    "store_id": store_a,
                    "target_period_start": "2025-05-01",
                    "target_period_end": "2026-04-30",
                    "source_note": "閲覧者拒否確認",
                },
                headers=_HEADERS,
            ).status_code
            == 403
        )
