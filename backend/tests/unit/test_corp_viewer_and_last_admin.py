"""法人一般者（閲覧専用）および法人管理者の最後の1名保護に関するドメイン単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.auth.entities import (
    RoleAssignment,
    User,
    ensure_other_active_corporation_admin_exists,
)
from app.domain.auth.exceptions import LastCorporationAdminProtectedError, ScopeViolationError
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PasswordHash, UserDisplayName, UserLoginId
from app.domain.auth.value_objects import AuthScope, RoleName, UserStatus
from app.domain.foundation.primitives import AwareDatetime
from app.domain.tenant_access.entities import PermissionAuditLog
from app.domain.tenant_access.exceptions import InvalidPermissionTargetError
from app.domain.tenant_access.identifiers import PermissionAuditLogId
from app.domain.tenant_access.value_objects import AuditAction, PermissionTargetScope

_NOW = AwareDatetime(datetime(2026, 12, 5, 12, 0, tzinfo=UTC))


def _tenant_user(
    user_id: str,
    *,
    status: UserStatus = UserStatus.ACTIVE,
    valid_until: date | None = None,
) -> User:
    user = User.create_tenant_user(
        actor_id=None,
        user_id=UserId(user_id),
        tenant_id=TenantId("corp-1"),
        login_id=UserLoginId(f"user_{user_id}"),
        display_name=UserDisplayName("検証 太郎"),
        password_hash=PasswordHash("scrypt$dummy"),
        now=_NOW,
        valid_until=valid_until,
    )
    if status == UserStatus.DISABLED:
        user.disable(_NOW)
    return user


def test_tenant_viewer_role_scope_invariant() -> None:
    """TENANT_VIEWER ロールは tenant スコープのみ許可され vendor スコープでは拒否される。"""
    user = _tenant_user("u1")
    assignment = RoleAssignment.grant_to_user(
        assignment_id=RoleAssignmentId("ra-1"),
        user=user,
        role=RoleName.TENANT_VIEWER,
        scope=AuthScope.tenant(TenantId("corp-1")),
        valid_from=_NOW,
        granted_at=_NOW,
    )
    assert assignment.role == RoleName.TENANT_VIEWER
    assert assignment.is_active_at(_NOW)

    with pytest.raises(ScopeViolationError):
        RoleAssignment(
            id=RoleAssignmentId("ra-2"),
            user_id=UserId("u1"),
            role=RoleName.TENANT_VIEWER,
            scope=AuthScope.vendor(),
            valid_from=_NOW,
            valid_to=None,
            granted_at=_NOW,
        )


def test_permission_audit_log_accepts_corporation_viewer_at_corporation_scope() -> None:
    """PermissionAuditLog は corporation_viewer を corporation スコープでのみ許可する。"""
    log = PermissionAuditLog(
        id=PermissionAuditLogId("log-1"),
        tenant_id=TenantId("corp-1"),
        actor_user_id=UserId("u-admin"),
        target_user_id=UserId("u-viewer"),
        action=AuditAction.GRANT,
        permission="corporation_viewer",
        target_scope=PermissionTargetScope.CORPORATION,
        store_id=None,
        occurred_at=_NOW,
    )
    assert log.permission == "corporation_viewer"

    with pytest.raises(InvalidPermissionTargetError):
        PermissionAuditLog(
            id=PermissionAuditLogId("log-2"),
            tenant_id=TenantId("corp-1"),
            actor_user_id=UserId("u-admin"),
            target_user_id=UserId("u-viewer"),
            action=AuditAction.GRANT,
            permission="corporation_viewer",
            target_scope=PermissionTargetScope.SELF,
            store_id=None,
            occurred_at=_NOW,
        )


def test_ensure_other_active_corporation_admin_exists() -> None:
    """有効かつ期限内の他の法人管理者がいない場合に例外を送出する。"""
    active_other = _tenant_user("u2")
    ensure_other_active_corporation_admin_exists([active_other], as_of=_NOW)

    disabled_other = _tenant_user("u3", status=UserStatus.DISABLED)
    expired_other = _tenant_user("u4", valid_until=date(2026, 12, 4))

    for candidates in ((), [disabled_other], [expired_other], [disabled_other, expired_other]):
        with pytest.raises(LastCorporationAdminProtectedError) as exc_info:
            ensure_other_active_corporation_admin_exists(candidates, as_of=_NOW)
        assert exc_info.value.code == "LAST_CORPORATION_ADMIN_PROTECTED"
