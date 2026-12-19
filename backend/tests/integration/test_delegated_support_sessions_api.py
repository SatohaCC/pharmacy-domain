"""#471 保守代行セッション（AssumeRole）の発行・制限・監査の統合テスト。"""

from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from fastapi.testclient import TestClient
from httpx import Response

from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import (
    create_app_engine,
    delegated_support_sessions_table,
)
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _login
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_ACCESS = "/api/tenant/access/delegated-support-sessions"
_VENDOR_ACCESS = "/api/vendor/corporations/{corporation_id}/access/delegated-support-sessions"
_AUDIT_LOGS = "/api/tenant/access/comprehensive-audit-logs"
_VENDOR_ID = "vendor-admin-1"
_REASON = "障害調査のため患者参照画面の表示確認を代行する"


def _window() -> tuple[str, str]:
    now = datetime.now(UTC)
    return (
        (now - timedelta(hours=1)).isoformat(),
        (now + timedelta(hours=2)).isoformat(),
    )


def _request_session(admin: TestClient, **overrides: object) -> Response:
    valid_from, valid_to = _window()
    payload: dict[str, object] = {
        "vendor_user_id": _VENDOR_ID,
        "reason": _REASON,
        "allowed_operations": ["read", "search"],
        "valid_from": valid_from,
        "valid_to": valid_to,
    }
    payload.update(overrides)
    return cast(Response, admin.post(_ACCESS, json=payload))


def _assert_error(response: Response, status_code: int, code: str) -> None:
    assert response.status_code == status_code, response.text
    assert response.json()["code"] == code, response.text


def _register_store(vendor: TestClient, corporation_id: str, name: str) -> str:
    brand = vendor.post(
        f"/api/corporations/{corporation_id}/store-brands", json={"name": f"{name}ブランド"}
    )
    assert brand.status_code == 201, brand.text
    created = vendor.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": name,
            "corporation_id": corporation_id,
            "business_status": "preparing",
            "system_input_status": "enabled",
            "effective_from": "2026-02-01",
            "evidence": "E2Eテスト用登録",
        },
    )
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def _maintenance_entries(admin: TestClient, session_id: str) -> list[Any]:
    logs = admin.get(_AUDIT_LOGS, params={"operation_type": "maintenance", "limit": 100})
    assert logs.status_code == 200, logs.text
    return [
        item
        for item in logs.json()
        if item["resource_type"] == "delegated_support_session"
        and item["resource_id"] == session_id
    ]


def test_ac01_delegated_support_session_lifecycle_and_audit(
    store_access_db: Path,
) -> None:
    """AC-01: 承認・開始・利用・終了の全工程が監査ログ付きで成功すること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        assert _login_vendor(vendor) == 200

        created = _request_session(admin)
        assert created.status_code == 201, created.text
        session_id = str(created.json()["id"])
        assert created.json()["status"] == "requested"

        # 未承認のままでは代行利用できない（422）。
        denied_before = admin.post(
            f"{_ACCESS}/{session_id}/authorize-use", json={"operation": "read"}
        )
        _assert_error(denied_before, 422, "INVALID_DELEGATED_SUPPORT_STATE")

        approved = admin.post(f"{_ACCESS}/{session_id}/approve")
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"

        started = admin.post(f"{_ACCESS}/{session_id}/start")
        assert started.status_code == 200, started.text
        assert started.json()["status"] == "active"

        # 許可範囲内の操作は保守代行者・法人管理者の双方で利用できる。
        allowed_vendor = vendor.post(
            _VENDOR_ACCESS.format(corporation_id="corp-a") + f"/{session_id}/authorize-use",
            json={"operation": "read"},
        )
        assert allowed_vendor.status_code == 200, allowed_vendor.text
        assert allowed_vendor.json()["allowed"] is True
        allowed_admin = admin.post(
            f"{_ACCESS}/{session_id}/authorize-use", json={"operation": "search"}
        )
        assert allowed_admin.status_code == 200, allowed_admin.text

        # 許可範囲外の操作は拒否され（422）、拒否も監査記録される。
        denied_scope = admin.post(
            f"{_ACCESS}/{session_id}/authorize-use", json={"operation": "maintenance"}
        )
        _assert_error(denied_scope, 422, "INVALID_DELEGATED_SUPPORT_SCOPE")

        # ベンダーは自身のセッション一覧を参照できる。
        own = vendor.get(_VENDOR_ACCESS.format(corporation_id="corp-a"))
        assert own.status_code == 200, own.text
        assert session_id in {item["id"] for item in own.json()}

        ended = admin.post(f"{_ACCESS}/{session_id}/end")
        assert ended.status_code == 200, ended.text
        assert ended.json()["status"] == "ended"

        # 終了後は代行利用できない（422）。
        denied_after = admin.post(
            f"{_ACCESS}/{session_id}/authorize-use", json={"operation": "read"}
        )
        _assert_error(denied_after, 422, "INVALID_DELEGATED_SUPPORT_STATE")

        # 包括的監査ログに本人と代行者を区別した利用判定が残る。
        entries = _maintenance_entries(admin, session_id)
        actions = {str(item["after_summary"]["action"]) for item in entries}
        assert {"request", "approve", "start", "authorize", "end"} <= actions
        vendor_authorize = [
            item
            for item in entries
            if item["after_summary"]["action"] == "authorize"
            and item["outcome"] == "success"
            and item["actor_user_id"] == _VENDOR_ID
        ]
        assert vendor_authorize, entries
        assert vendor_authorize[0]["after_summary"]["vendor_user_id"] == _VENDOR_ID
        admin_authorize = [
            item
            for item in entries
            if item["after_summary"]["action"] == "authorize"
            and item["outcome"] == "success"
            and item["actor_user_id"] != _VENDOR_ID
        ]
        assert admin_authorize, entries
        assert admin_authorize[0]["after_summary"]["vendor_user_id"] == _VENDOR_ID
        denied_entries = [(item["after_summary"]["action"], item["outcome"]) for item in entries]
        assert ("authorize_denied", "denied") in denied_entries


def test_ac02_cross_tenant_period_and_state_violations_are_rejected(
    store_access_db: Path,
) -> None:
    """AC-02: 期限外・未承認・対象範囲外・他法人アクセスが拒否されること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        other = stack.enter_context(TestClient(app, headers=_HEADERS))
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        _login(other, "corp-b")
        assert _login_vendor(vendor) == 200

        created = _request_session(admin)
        assert created.status_code == 201, created.text
        session_id = str(created.json()["id"])

        # 他法人の管理者は対象外セッションを参照・利用できない（404）。
        assert other.get(_ACCESS).status_code == 200
        assert all(item["id"] != session_id for item in other.get(_ACCESS).json())
        foreign_use = other.post(
            f"{_ACCESS}/{session_id}/authorize-use", json={"operation": "read"}
        )
        _assert_error(foreign_use, 404, "NOT_FOUND")
        foreign_approve = other.post(f"{_ACCESS}/{session_id}/approve")
        _assert_error(foreign_approve, 404, "NOT_FOUND")
        _assert_error(other.post(f"{_ACCESS}/{session_id}/start"), 404, "NOT_FOUND")
        _assert_error(other.post(f"{_ACCESS}/{session_id}/revoke"), 404, "NOT_FOUND")
        # ベンダーが他法人向けに一覧を引いても自セッションは含まれない。
        vendor_in_other = vendor.get(_VENDOR_ACCESS.format(corporation_id="corp-b"))
        assert vendor_in_other.status_code == 200, vendor_in_other.text
        assert all(item["id"] != session_id for item in vendor_in_other.json())

        # 承認前の開始・終了は拒否される（422）。
        _assert_error(
            admin.post(f"{_ACCESS}/{session_id}/start"), 422, "INVALID_DELEGATED_SUPPORT_STATE"
        )
        _assert_error(
            admin.post(f"{_ACCESS}/{session_id}/end"), 422, "INVALID_DELEGATED_SUPPORT_STATE"
        )

        # 二重発行は競合として拒否される（409）。
        _assert_error(_request_session(admin), 409, "DELEGATED_SUPPORT_SESSION_CONFLICT")

        # 有効期間外（未来の窓）の承認済みセッションは開始できない（422）。
        future_from = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
        future_to = (datetime.now(UTC) + timedelta(hours=4)).isoformat()
        admin.post(f"{_ACCESS}/{session_id}/revoke")
        future = _request_session(
            admin, valid_from=future_from, valid_to=future_to, allowed_operations=["read"]
        )
        assert future.status_code == 201, future.text
        future_id = str(future.json()["id"])
        assert admin.post(f"{_ACCESS}/{future_id}/approve").status_code == 200
        _assert_error(
            admin.post(f"{_ACCESS}/{future_id}/start"), 422, "INVALID_DELEGATED_SUPPORT_STATE"
        )

        # 取消後は利用・再承認できない。
        revoked = admin.post(f"{_ACCESS}/{future_id}/revoke")
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["status"] == "revoked"
        _assert_error(
            admin.post(f"{_ACCESS}/{future_id}/authorize-use", json={"operation": "read"}),
            422,
            "INVALID_DELEGATED_SUPPORT_STATE",
        )

        # 無効なベンダー・期限切れの窓は要求時点で拒否される（422）。
        bad_vendor = _request_session(admin, vendor_user_id="00000000-0000-0000-0000-000000000000")
        _assert_error(bad_vendor, 422, "INVALID_DELEGATED_SUPPORT_USER")
        past_from = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
        past_to = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        expired = _request_session(
            admin,
            valid_from=past_from,
            valid_to=past_to,
            reason="期限切れの要求",
        )
        _assert_error(expired, 422, "INVALID_DELEGATED_SUPPORT_PERIOD")


def test_ac02_store_scope_violations_are_rejected(
    store_access_db: Path,
) -> None:
    """AC-02: 対象店舗外の利用（他法人店舗を含む）が拒否されること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        assert _login_vendor(vendor) == 200
        store_a = _register_store(vendor, "corp-a", "代行対象店舗A")
        store_b = _register_store(vendor, "corp-b", "他法人店舗B")

        # 店舗限定セッションは対象外店舗で利用できない（422）。
        scoped = _request_session(admin, store_id=store_a)
        assert scoped.status_code == 201, scoped.text
        scoped_id = str(scoped.json()["id"])
        assert admin.post(f"{_ACCESS}/{scoped_id}/approve").status_code == 200
        assert admin.post(f"{_ACCESS}/{scoped_id}/start").status_code == 200
        _assert_error(
            admin.post(
                f"{_ACCESS}/{scoped_id}/authorize-use",
                json={"operation": "read", "store_id": store_b},
            ),
            422,
            "INVALID_DELEGATED_SUPPORT_SCOPE",
        )
        assert (
            admin.post(
                f"{_ACCESS}/{scoped_id}/authorize-use",
                json={"operation": "read", "store_id": store_a},
            )
        ).status_code == 200
        assert admin.post(f"{_ACCESS}/{scoped_id}/end").status_code == 200

        # 法人全体セッションでも他法人店舗の指定は拒否される（422）。
        tenant_wide = _request_session(admin)
        assert tenant_wide.status_code == 201, tenant_wide.text
        wide_id = str(tenant_wide.json()["id"])
        assert admin.post(f"{_ACCESS}/{wide_id}/approve").status_code == 200
        assert admin.post(f"{_ACCESS}/{wide_id}/start").status_code == 200
        _assert_error(
            admin.post(
                f"{_ACCESS}/{wide_id}/authorize-use",
                json={"operation": "read", "store_id": store_b},
            ),
            422,
            "INVALID_DELEGATED_SUPPORT_SCOPE",
        )
        assert (
            admin.post(
                f"{_ACCESS}/{wide_id}/authorize-use",
                json={"operation": "read", "store_id": store_a},
            )
        ).status_code == 200


def test_ac02_revoke_from_each_state_and_audit(store_access_db: Path) -> None:
    """AC-02: 要求・承認済み・実行中からの取消と、取消後の拒否が監査に残ること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")

        def _to_active() -> str:
            created = _request_session(admin)
            assert created.status_code == 201, created.text
            session_id = str(created.json()["id"])
            assert admin.post(f"{_ACCESS}/{session_id}/approve").status_code == 200
            assert admin.post(f"{_ACCESS}/{session_id}/start").status_code == 200
            return session_id

        # 要求状態からの取消。
        created = _request_session(admin)
        assert created.status_code == 201, created.text
        requested_id = str(created.json()["id"])
        revoked = admin.post(f"{_ACCESS}/{requested_id}/revoke")
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["status"] == "revoked"
        assert revoked.json()["revoked_by"]
        assert revoked.json()["revoked_at"]
        # 取消済みへの再取消・承認・開始・終了は拒否され、状態は変わらない。
        for action in ("revoke", "approve", "start", "end"):
            _assert_error(
                admin.post(f"{_ACCESS}/{requested_id}/{action}"),
                422,
                "INVALID_DELEGATED_SUPPORT_STATE",
            )
        _assert_error(
            admin.post(f"{_ACCESS}/{requested_id}/authorize-use", json={"operation": "read"}),
            422,
            "INVALID_DELEGATED_SUPPORT_STATE",
        )

        # 承認済み状態からの取消。
        created = _request_session(admin)
        assert created.status_code == 201, created.text
        approved_id = str(created.json()["id"])
        assert admin.post(f"{_ACCESS}/{approved_id}/approve").status_code == 200
        assert admin.post(f"{_ACCESS}/{approved_id}/revoke").json()["status"] == "revoked"

        # 実行中からの取消後は利用できない。
        active_id = _to_active()
        assert admin.post(f"{_ACCESS}/{active_id}/revoke").json()["status"] == "revoked"
        _assert_error(
            admin.post(f"{_ACCESS}/{active_id}/authorize-use", json={"operation": "read"}),
            422,
            "INVALID_DELEGATED_SUPPORT_STATE",
        )

        # 終了済みは取消できない。
        ended_id = _to_active()
        assert admin.post(f"{_ACCESS}/{ended_id}/end").status_code == 200
        _assert_error(
            admin.post(f"{_ACCESS}/{ended_id}/revoke"), 422, "INVALID_DELEGATED_SUPPORT_STATE"
        )

        # 取消は監査ログに success で、取消後の利用拒否は denied で残る。
        for session_id in (requested_id, approved_id, active_id):
            outcomes = {
                (str(item["after_summary"]["action"]), str(item["outcome"]))
                for item in _maintenance_entries(admin, session_id)
            }
            assert ("revoke", "success") in outcomes, (session_id, outcomes)
        denied_outcomes = {
            (str(item["after_summary"]["action"]), str(item["outcome"]))
            for item in _maintenance_entries(admin, active_id)
        }
        assert ("authorize_denied", "denied") in denied_outcomes


def test_ac02_request_validation_boundaries(store_access_db: Path) -> None:
    """AC-02: 理由の文字数・操作の空指定・24 時間超の期間が要求時点で拒否されること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")

        # 理由0文字・501文字・操作が空はリクエスト検証で拒否される。
        _assert_error(_request_session(admin, reason=""), 422, "VALIDATION_ERROR")
        _assert_error(_request_session(admin, reason="あ" * 501), 422, "VALIDATION_ERROR")
        _assert_error(_request_session(admin, allowed_operations=[]), 422, "VALIDATION_ERROR")
        _assert_error(
            _request_session(admin, allowed_operations=["export"]), 422, "VALIDATION_ERROR"
        )

        # 24 時間を超える期間はドメイン不変条件で拒否される。
        now = datetime.now(UTC)
        _assert_error(
            _request_session(
                admin,
                valid_from=(now - timedelta(hours=1)).isoformat(),
                valid_to=(now + timedelta(hours=24)).isoformat(),
            ),
            422,
            "INVALID_DELEGATED_SUPPORT_PERIOD",
        )

        # ちょうど24時間（開始1時間前〜23時間後）の要求は受理される。
        accepted = _request_session(
            admin,
            valid_from=(now - timedelta(hours=1)).isoformat(),
            valid_to=(now + timedelta(hours=23)).isoformat(),
        )
        assert accepted.status_code == 201, accepted.text


def test_ac02_duplicate_across_tenants_is_rejected(
    store_access_db: Path,
) -> None:
    """AC-02: 他法人に未完了セッションがある場合も二重発行は競合（409）になること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin_a = stack.enter_context(TestClient(app, headers=_HEADERS))
        admin_b = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin_a, "corp-a")
        _login(admin_b, "corp-b")

        created = _request_session(admin_a)
        assert created.status_code == 201, created.text

        # 同一法人内の二重発行はサービス層の事前検査で拒否される（409）。
        _assert_error(_request_session(admin_a), 409, "DELEGATED_SUPPORT_SESSION_CONFLICT")
        # 他法人からの発行要求も未完了セッションの一意制約により拒否される（409）。
        _assert_error(_request_session(admin_b), 409, "DELEGATED_SUPPORT_SESSION_CONFLICT")


def test_ac01_store_scoped_session_rejects_missing_store_id_and_audits_denial(
    store_access_db: Path,
) -> None:
    """AC-01 / TC-01: 店舗限定セッションへの店舗未指定利用が拒否され、拒否が監査に残ること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        assert _login_vendor(vendor) == 200
        store_a = _register_store(vendor, "corp-a", "店舗限定セッション店舗")

        scoped = _request_session(admin, store_id=store_a)
        assert scoped.status_code == 201, scoped.text
        scoped_id = str(scoped.json()["id"])
        assert admin.post(f"{_ACCESS}/{scoped_id}/approve").status_code == 200
        assert admin.post(f"{_ACCESS}/{scoped_id}/start").status_code == 200

        # 店舗未指定（法人全体）の利用は拒否される（店舗スコープ外）。
        _assert_error(
            admin.post(f"{_ACCESS}/{scoped_id}/authorize-use", json={"operation": "read"}),
            422,
            "INVALID_DELEGATED_SUPPORT_SCOPE",
        )
        # 対象店舗を指定すれば利用できる。
        assert (
            admin.post(
                f"{_ACCESS}/{scoped_id}/authorize-use",
                json={"operation": "read", "store_id": store_a},
            )
        ).status_code == 200

        denied = [
            item
            for item in _maintenance_entries(admin, scoped_id)
            if item["after_summary"]["action"] == "authorize_denied"
        ]
        assert denied, _maintenance_entries(admin, scoped_id)
        assert all(item["outcome"] == "denied" for item in denied)


def test_ac02_invalid_identifier_formats_return_422_not_500(store_access_db: Path) -> None:
    """AC-02 / TC-02: 不正形式の tenant_id / store_id / session_id が 500 でなく 422 になること。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))

    with ExitStack() as stack:
        admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        _login(admin, "corp-a")
        assert _login_vendor(vendor) == 200

        created = _request_session(admin)
        assert created.status_code == 201, created.text
        session_id = str(created.json()["id"])
        assert admin.post(f"{_ACCESS}/{session_id}/approve").status_code == 200
        assert admin.post(f"{_ACCESS}/{session_id}/start").status_code == 200

        # 不正形式の session_id は 422（INVALID_ID_FORMAT）。
        _assert_error(
            admin.post(f"{_ACCESS}/不正なID!/authorize-use", json={"operation": "read"}),
            422,
            "INVALID_ID_FORMAT",
        )
        # 不正形式の store_id は 422（INVALID_ID_FORMAT）。
        _assert_error(
            admin.post(
                f"{_ACCESS}/{session_id}/authorize-use",
                json={"operation": "read", "store_id": "不正な店舗ID!"},
            ),
            422,
            "INVALID_ID_FORMAT",
        )
        # 不正形式の tenant_id（corporation_id）は 422（INVALID_ID_FORMAT）。
        _assert_error(
            vendor.post(
                _VENDOR_ACCESS.format(corporation_id="不正な法人ID!")
                + f"/{session_id}/authorize-use",
                json={"operation": "read"},
            ),
            422,
            "INVALID_ID_FORMAT",
        )


def test_ac_own_sessions_not_displaced_by_other_vendor_history_over_limit(
    store_access_db: Path,
) -> None:
    """PR #526 Blocking対応: 他ベンダー履歴が100件を超えても自セッションが欠落しないこと。"""
    database = str(store_access_db)
    app = create_app(Settings(database_path=database))
    other_vendor_id = "vendor-other-1"

    # 他ベンダーユーザーを作り、直近の履歴105件と古い自セッション1件を直接投入する。
    engine = create_app_engine(database)
    try:
        stamp = AwareDatetime(datetime.now(UTC))
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            other = User.create_vendor_user(
                actor_id=UserId(other_vendor_id),
                user_id=UserId(other_vendor_id),
                email=UserEmail("vendor-other@example.com"),
                display_name=UserDisplayName("他ベンダー管理者"),
                password_hash=ScryptPasswordHasher().hash(PlainPassword("VendorExample123!")),
                now=stamp,
                must_change_password=False,
            )
            uow.users.add(other)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-vendor-other-1"),
                    user=other,
                    role=RoleName.VENDOR_ADMIN,
                    scope=other.affiliation,
                    valid_from=stamp,
                    valid_to=None,
                    granted_at=stamp,
                    granted_by=None,
                )
            )
            uow.commit()

        base = datetime(2026, 1, 1, tzinfo=UTC)

        def _session_row(
            session_id: str, vendor_id: str, requested_at: datetime
        ) -> dict[str, object]:
            return {
                "id": session_id,
                "tenant_id": "corp-a",
                "vendor_user_id": vendor_id,
                "requested_by": _VENDOR_ID,
                "reason": "一覧の絞り込み回帰テスト用",
                "allowed_operations": ["read"],
                "store_id": None,
                "status": "ended",
                "valid_from": "2026-01-01T00:00:00+00:00",
                "valid_to": "2026-01-02T00:00:00+00:00",
                "requested_at": requested_at.isoformat(),
            }

        own_session_id = "own-old-session"
        with engine.begin() as conn:
            conn.execute(
                delegated_support_sessions_table.insert().values(
                    _session_row(own_session_id, _VENDOR_ID, base)
                )
            )
            conn.execute(
                delegated_support_sessions_table.insert(),
                [
                    _session_row(
                        f"other-session-{index:03d}",
                        other_vendor_id,
                        base + timedelta(hours=1, minutes=index),
                    )
                    for index in range(105)
                ],
            )
    finally:
        engine.dispose()

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        assert _login_vendor(vendor) == 200

        own = vendor.get(_VENDOR_ACCESS.format(corporation_id="corp-a"))
        assert own.status_code == 200, own.text
        own_ids = {item["id"] for item in own.json()}
        assert own_session_id in own_ids, own_ids
        assert all(item["vendor_user_id"] == _VENDOR_ID for item in own.json())
