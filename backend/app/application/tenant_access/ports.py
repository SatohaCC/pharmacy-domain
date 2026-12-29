"""法人アクセス管理の永続化抽象ポート。"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.auth.entities import User
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    AuditLog,
    AuditReviewRecord,
    DelegatedSupportSession,
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
)
from app.domain.tenant_access.identifiers import DelegatedSupportSessionId, JobTitleId
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    AuditOperationType,
    DelegatedSupportStatus,
    StoreBusinessState,
    StoreSystemInputState,
    TenantOperation,
)


@dataclass(frozen=True, slots=True)
class UnconfirmedProxyDraftRecord:
    """未確定のまま残っている代行入力薬歴下書きの検知用レコード。"""

    event_id: str
    store_id: StoreId
    patient_id: str
    author_user_id: UserId
    on_behalf_of_user_id: UserId
    occurred_at: AwareDatetime
    created_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class TenantStoreRecord:
    """店舗の営業状態と閉店・休止店舗閲覧オプションの永続化レコード。"""

    store_id: StoreId
    tenant_id: TenantId
    name: str
    business_status: StoreBusinessState
    closed_store_view_enabled: bool
    option_updated_by: UserId | None
    option_updated_at: AwareDatetime | None
    system_input_status: StoreSystemInputState = StoreSystemInputState.ENABLED
    brand_name: str | None = None


class TenantAccessRepository(Protocol):
    """職種・店舗管理者・直接操作権限・監査記録を扱う永続化抽象。"""

    def list_tenant_users(self, tenant_id: TenantId) -> tuple[User, ...]: ...
    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]: ...
    def list_tenant_stores(self, tenant_id: TenantId) -> tuple[TenantStoreRecord, ...]: ...
    def get_store_access_record(self, store_id: StoreId) -> TenantStoreRecord | None: ...
    def get_last_store_visit(self, tenant_id: TenantId, user_id: UserId) -> str | None: ...
    def save_last_store_visit(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> None: ...
    def upsert_closed_view_option(
        self,
        store_id: StoreId,
        *,
        enabled: bool,
        updated_by: UserId,
        updated_at: AwareDatetime,
    ) -> None: ...
    def store_belongs_to_tenant(self, tenant_id: TenantId, store_id: StoreId) -> bool: ...

    def list_job_titles(self, tenant_id: TenantId) -> tuple[JobTitle, ...]: ...
    def get_job_title(self, tenant_id: TenantId, job_title_id: JobTitleId) -> JobTitle | None: ...
    def get_job_title_by_name(self, tenant_id: TenantId, name: JobTitleName) -> JobTitle | None: ...
    def add_job_title(self, job_title: JobTitle) -> None: ...
    def save_job_title(self, job_title: JobTitle) -> None: ...

    def list_vendor_default_job_titles(self) -> tuple[dict[str, object], ...]: ...
    def get_vendor_default_job_title(
        self, default_job_title_id: str
    ) -> dict[str, object] | None: ...
    def insert_vendor_default_job_title(
        self,
        *,
        default_job_title_id: str,
        name: str,
        system_key: str | None,
        default_operations: list[str],
        now: AwareDatetime,
    ) -> None: ...
    def update_vendor_default_job_title(
        self,
        *,
        default_job_title_id: str,
        name: str,
        default_operations: list[str],
        now: AwareDatetime,
    ) -> None: ...
    def delete_vendor_default_job_title(self, default_job_title_id: str) -> None: ...

    def get_account_job_title(self, tenant_id: TenantId, user_id: UserId) -> JobTitle | None: ...
    def list_account_job_titles(self, tenant_id: TenantId) -> dict[str, JobTitle]: ...
    def list_user_ids_by_job_title(
        self, tenant_id: TenantId, job_title_id: JobTitleId
    ) -> tuple[UserId, ...]: ...
    def set_account_job_title(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        job_title_id: JobTitleId | None,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None: ...

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[StoreAdminGrant, ...]: ...
    def list_active_store_admins_for_tenant(
        self, tenant_id: TenantId
    ) -> tuple[StoreAdminGrant, ...]: ...
    def get_active_store_admin(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> StoreAdminGrant | None: ...
    def add_store_admin(self, grant: StoreAdminGrant) -> None: ...
    def save_store_admin(self, grant: StoreAdminGrant) -> None: ...
    def revoke_all_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> tuple[StoreAdminGrant, ...]: ...

    def list_active_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[OperationPermission, ...]: ...
    def list_active_permissions_for_tenant(
        self, tenant_id: TenantId
    ) -> tuple[OperationPermission, ...]: ...
    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: TenantOperation,
        store_id: StoreId | None,
    ) -> OperationPermission | None: ...
    def add_permission(self, permission: OperationPermission) -> None: ...
    def save_permission(self, permission: OperationPermission) -> None: ...
    def revoke_all_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> tuple[OperationPermission, ...]: ...

    def add_audit_log(self, log: PermissionAuditLog) -> None: ...
    def list_audit_logs(
        self,
        tenant_id: TenantId,
        *,
        target_user_id: UserId | None = None,
        store_id: StoreId | None = None,
        allowed_store_ids: Sequence[StoreId] | None = None,
        limit: int = 100,
    ) -> tuple[PermissionAuditLog, ...]: ...

    def add_comprehensive_audit_log(self, log: AuditLog) -> None: ...
    def list_comprehensive_audit_logs(
        self,
        tenant_id: TenantId,
        *,
        operation_type: AuditOperationType | None = None,
        actor_user_id: UserId | None = None,
        store_id: StoreId | None = None,
        proxy_only: bool = False,
        only_anomalies: bool = False,
        limit: int = 100,
    ) -> tuple[AuditLog, ...]: ...
    def list_unconfirmed_proxy_drafts(
        self, tenant_id: TenantId
    ) -> tuple[UnconfirmedProxyDraftRecord, ...]: ...
    def get_patient_public_refs_by_ids(
        self, tenant_id: TenantId, patient_ids: Sequence[str]
    ) -> dict[str, str]: ...
    def add_audit_review_record(self, record: AuditReviewRecord) -> None: ...
    def list_audit_review_records(
        self, tenant_id: TenantId, *, limit: int = 50
    ) -> tuple[AuditReviewRecord, ...]: ...
    def is_active_security_officer(
        self, tenant_id: TenantId, user_id: UserId, at: AwareDatetime
    ) -> bool: ...

    def add_delegated_support_session(self, session: DelegatedSupportSession) -> None: ...
    def get_delegated_support_session(
        self, tenant_id: TenantId, session_id: DelegatedSupportSessionId
    ) -> DelegatedSupportSession | None: ...
    def save_delegated_support_session(self, session: DelegatedSupportSession) -> None: ...
    def list_delegated_support_sessions(
        self,
        tenant_id: TenantId,
        *,
        status: DelegatedSupportStatus | None = None,
        vendor_user_id: UserId | None = None,
        limit: int = 100,
    ) -> tuple[DelegatedSupportSession, ...]: ...
