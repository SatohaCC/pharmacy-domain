"""法人職種・直接操作権限・監査記録ドメインモデルの単体テスト。"""

from datetime import UTC, datetime

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
)
from app.domain.tenant_access.exceptions import InvalidPermissionTargetError
from app.domain.tenant_access.identifiers import (
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
)
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    AuditAction,
    PermissionTargetScope,
    StoreAccessMode,
    StoreBusinessState,
    StoreSystemInputState,
    TenantOperation,
    evaluate_store_access_mode,
)


def _now() -> AwareDatetime:
    return AwareDatetime(datetime(2026, 12, 1, 9, 0, tzinfo=UTC))


def test_job_title_rejects_non_template_operations_and_deduplicates() -> None:
    title = JobTitle(
        id=JobTitleId("jt-1"),
        tenant_id=TenantId("corp-1"),
        name=JobTitleName.parse("  栄養士  "),
        system_key=None,
        default_operations=(
            TenantOperation.MEDICATION_HISTORY_READ,
            TenantOperation.MEDICATION_HISTORY_READ,
            TenantOperation.PERSONAL_SETTINGS_MANAGE,
        ),
        created_at=_now(),
        updated_at=_now(),
    )
    assert title.name.value == "栄養士"
    assert title.default_operations == (
        TenantOperation.MEDICATION_HISTORY_READ,
        TenantOperation.PERSONAL_SETTINGS_MANAGE,
    )

    with pytest.raises(InvalidPermissionTargetError):
        JobTitle(
            id=JobTitleId("jt-2"),
            tenant_id=TenantId("corp-1"),
            name=JobTitleName("管理者候補"),
            system_key=None,
            default_operations=(TenantOperation.STORE_SETTINGS_MANAGE,),
            created_at=_now(),
            updated_at=_now(),
        )

    with pytest.raises(DomainValidationError):
        JobTitleName.parse("   ")


def test_operation_permission_enforces_scope_and_confirm_condition() -> None:
    confirm = OperationPermission(
        id=OperationPermissionId("perm-1"),
        tenant_id=TenantId("corp-1"),
        user_id=UserId("user-1"),
        operation=TenantOperation.MEDICATION_HISTORY_CONFIRM,
        target_scope=PermissionTargetScope.STORE,
        store_id=StoreId("store-1"),
        conditions={"requires_valid_insurance_pharmacist": False},
        granted_by=UserId("admin-1"),
        granted_at=_now(),
    )
    assert confirm.conditions["requires_valid_insurance_pharmacist"] is True

    with pytest.raises(InvalidPermissionTargetError):
        OperationPermission(
            id=OperationPermissionId("perm-2"),
            tenant_id=TenantId("corp-1"),
            user_id=UserId("user-1"),
            operation=TenantOperation.PERSONAL_SETTINGS_MANAGE,
            target_scope=PermissionTargetScope.STORE,
            store_id=StoreId("store-1"),
            granted_by=UserId("admin-1"),
            granted_at=_now(),
        )


def test_audit_log_validates_permission_and_scope() -> None:
    log = PermissionAuditLog(
        id=PermissionAuditLogId("log-1"),
        tenant_id=TenantId("corp-1"),
        actor_user_id=UserId("admin-1"),
        target_user_id=UserId("user-1"),
        action=AuditAction.GRANT,
        permission="store_admin",
        target_scope=PermissionTargetScope.STORE,
        store_id=StoreId("store-1"),
        occurred_at=_now(),
    )
    assert log.permission == "store_admin"

    with pytest.raises(InvalidPermissionTargetError):
        PermissionAuditLog(
            id=PermissionAuditLogId("log-2"),
            tenant_id=TenantId("corp-1"),
            actor_user_id=UserId("admin-1"),
            target_user_id=UserId("user-1"),
            action=AuditAction.GRANT,
            permission="unknown_permission",
            target_scope=PermissionTargetScope.STORE,
            store_id=StoreId("store-1"),
            occurred_at=_now(),
        )


@pytest.mark.parametrize(
    ("status", "option_enabled", "expected"),
    [
        (StoreBusinessState.OPEN, False, StoreAccessMode.FULL),
        (StoreBusinessState.OPEN, True, StoreAccessMode.FULL),
        (StoreBusinessState.PREPARING, False, StoreAccessMode.FULL),
        (StoreBusinessState.PREPARING, True, StoreAccessMode.FULL),
        (StoreBusinessState.CLOSED, False, StoreAccessMode.DENIED),
        (StoreBusinessState.CLOSED, True, StoreAccessMode.READ_ONLY),
        (StoreBusinessState.SUSPENDED, False, StoreAccessMode.DENIED),
        (StoreBusinessState.SUSPENDED, True, StoreAccessMode.READ_ONLY),
        (StoreBusinessState.PREPARATION_CANCELLED, False, StoreAccessMode.DENIED),
        (StoreBusinessState.PREPARATION_CANCELLED, True, StoreAccessMode.DENIED),
    ],
)
def test_evaluate_store_access_mode(
    status: StoreBusinessState,
    option_enabled: bool,
    expected: StoreAccessMode,
) -> None:
    assert evaluate_store_access_mode(status, closed_view_option_enabled=option_enabled) == expected
    assert (
        evaluate_store_access_mode(
            StoreBusinessState.OPEN,
            closed_view_option_enabled=False,
            system_input_status=StoreSystemInputState.READ_ONLY,
        )
        == StoreAccessMode.READ_ONLY
    )
    assert (
        evaluate_store_access_mode(
            StoreBusinessState.PREPARING,
            closed_view_option_enabled=False,
            system_input_status=StoreSystemInputState.READ_ONLY,
        )
        == StoreAccessMode.READ_ONLY
    )


def test_operation_allowed_in_store_mode() -> None:
    for op in TenantOperation:
        assert op.is_allowed_in_store_mode(StoreAccessMode.FULL) is True
        assert op.is_allowed_in_store_mode(StoreAccessMode.DENIED) is False

    assert TenantOperation.MEDICATION_HISTORY_READ.is_allowed_in_store_mode(
        StoreAccessMode.READ_ONLY
    )
    for op in (
        TenantOperation.MEDICATION_HISTORY_WRITE,
        TenantOperation.MEDICATION_HISTORY_CONFIRM,
        TenantOperation.STORE_SETTINGS_MANAGE,
    ):
        assert op.is_allowed_in_store_mode(StoreAccessMode.READ_ONLY) is False
