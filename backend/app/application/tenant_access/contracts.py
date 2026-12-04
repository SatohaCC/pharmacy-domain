"""法人職種・管理者区分・直接操作権限の公開入出力契約および Inbound Port 定義。"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

type TenantOperationLiteral = Literal[
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
    "store_settings_manage",
    "personal_settings_manage",
]

type JobTitleDefaultOperationLiteral = Literal[
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
    "personal_settings_manage",
]

type PermissionTargetScopeLiteral = Literal["corporation", "store", "self"]
type AdminTierLiteral = Literal["corporation_admin", "store_admin", "store_user"]
type AuditActionLiteral = Literal["grant", "revoke"]
type AuditPermissionLiteral = Literal[
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
    "store_settings_manage",
    "personal_settings_manage",
    "corporation_admin",
    "store_admin",
]


@dataclass(frozen=True, slots=True)
class JobTitleView:
    """公開用の法人職種・既定権限表現。"""

    id: str
    name: str
    system_key: Literal["pharmacist", "clerk"] | None
    default_operations: tuple[JobTitleDefaultOperationLiteral, ...]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CreateJobTitleInput:
    """新規職種作成の入力契約。"""

    name: str
    default_operations: tuple[JobTitleDefaultOperationLiteral, ...]


@dataclass(frozen=True, slots=True)
class UpdateJobTitleInput:
    """職種および既定権限更新の入力契約。"""

    name: str
    default_operations: tuple[JobTitleDefaultOperationLiteral, ...]


@dataclass(frozen=True, slots=True)
class ApplyJobTitleDefaultsInput:
    """職種の既定権限を既存アカウントへ明示反映する入力契約。"""

    target_user_ids: tuple[str, ...] = ()
    store_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ApplyJobTitleDefaultsResult:
    """既定権限の既存アカウント反映結果。"""

    job_title_id: str
    updated_user_ids: tuple[str, ...]
    granted_count: int
    revoked_count: int


@dataclass(frozen=True, slots=True)
class DirectPermissionSpec:
    """操作権限の付与・取消・同期指定。"""

    operation: TenantOperationLiteral
    target_scope: PermissionTargetScopeLiteral
    store_id: str | None = None
    conditions: dict[str, bool | str] | None = None


@dataclass(frozen=True, slots=True)
class DirectPermissionView:
    """アカウントに直接付与されている有効操作権限。"""

    id: str
    operation: TenantOperationLiteral
    target_scope: PermissionTargetScopeLiteral
    store_id: str | None
    store_name: str | None
    conditions: dict[str, bool | str]
    granted_by: str
    granted_at: datetime


@dataclass(frozen=True, slots=True)
class ManagedStoreSummary:
    """店舗管理者として管理対象となる店舗サマリ。"""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class TenantAccountAccessView:
    """法人アカウントの管理者区分・職種・直接操作権限の現在状態。"""

    user_id: str
    staff_id: str | None
    login_id: str | None
    family_name: str | None
    given_name: str | None
    active: bool
    admin_tier: AdminTierLiteral
    is_corporation_admin: bool
    managed_store_ids: tuple[str, ...]
    managed_stores: tuple[ManagedStoreSummary, ...]
    job_title_id: str | None
    job_title_name: str | None
    permissions: tuple[DirectPermissionView, ...]


@dataclass(frozen=True, slots=True)
class SyncAccountPermissionsInput:
    """管理者確認後の操作権限一括反映入力契約。"""

    permissions: tuple[DirectPermissionSpec, ...]
    scope_store_id: str | None = None


@dataclass(frozen=True, slots=True)
class PermissionAuditLogView:
    """権限付与・取消の監査記録表現。"""

    id: str
    actor_user_id: str
    target_user_id: str
    action: AuditActionLiteral
    permission: AuditPermissionLiteral
    target_scope: PermissionTargetScopeLiteral
    store_id: str | None
    conditions: dict[str, bool | str]
    reason: str | None
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class ListPermissionAuditLogsQuery:
    """監査記録照会の絞り込み条件。"""

    target_user_id: str | None = None
    store_id: str | None = None
    limit: int = 100


class TenantAccessPort(Protocol):
    """法人職種・管理者区分・直接操作権限管理の Inbound Port。"""

    def get_my_access(self, actor_id: str, tenant_id: str) -> TenantAccountAccessView: ...

    def list_job_titles(self, actor_id: str, tenant_id: str) -> tuple[JobTitleView, ...]: ...

    def create_job_title(
        self, actor_id: str, tenant_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView: ...

    def update_job_title(
        self, actor_id: str, tenant_id: str, job_title_id: str, input_data: UpdateJobTitleInput
    ) -> JobTitleView: ...

    def apply_job_title_defaults(
        self,
        actor_id: str,
        tenant_id: str,
        job_title_id: str,
        input_data: ApplyJobTitleDefaultsInput,
    ) -> ApplyJobTitleDefaultsResult: ...

    def list_accounts_access(
        self, actor_id: str, tenant_id: str
    ) -> tuple[TenantAccountAccessView, ...]: ...

    def get_account_access(
        self, actor_id: str, tenant_id: str, target_user_id: str
    ) -> TenantAccountAccessView: ...

    def set_account_job_title(
        self, actor_id: str, tenant_id: str, target_user_id: str, job_title_id: str | None
    ) -> TenantAccountAccessView: ...

    def grant_store_admin(
        self, actor_id: str, tenant_id: str, target_user_id: str, store_id: str
    ) -> TenantAccountAccessView: ...

    def revoke_store_admin(
        self, actor_id: str, tenant_id: str, target_user_id: str, store_id: str
    ) -> TenantAccountAccessView: ...

    def grant_permission(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        spec: DirectPermissionSpec,
    ) -> TenantAccountAccessView: ...

    def revoke_permission(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        spec: DirectPermissionSpec,
    ) -> TenantAccountAccessView: ...

    def sync_account_permissions(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        input_data: SyncAccountPermissionsInput,
    ) -> TenantAccountAccessView: ...

    def list_audit_logs(
        self, actor_id: str, tenant_id: str, query: ListPermissionAuditLogsQuery
    ) -> tuple[PermissionAuditLogView, ...]: ...
