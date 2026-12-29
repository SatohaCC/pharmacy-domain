"""法人職種・管理者区分・直接操作権限の公開入出力契約および Inbound Port 定義。"""

from dataclasses import dataclass
from datetime import date, datetime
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
type AdminTierLiteral = Literal[
    "corporation_admin", "corporation_viewer", "store_admin", "store_user"
]
type CorporationRoleLiteral = Literal["corporation_admin", "corporation_viewer", "none"]
type AuditActionLiteral = Literal["grant", "revoke"]
type AuditOperationTypeLiteral = Literal[
    "login",
    "logout",
    "read",
    "search",
    "create",
    "update",
    "confirm",
    "export",
    "permission_change",
    "maintenance",
]
type AuditOutcomeLiteral = Literal["success", "denied", "failure"]
type AuditAnomalyTypeLiteral = Literal[
    "off_hours_access",
    "inactive_account_access",
    "unconfirmed_proxy_draft",
    "bulk_patient_read",
    "repeated_denied_access",
]
type AuditPermissionLiteral = Literal[
    "medication_history_read",
    "medication_history_write",
    "medication_history_confirm",
    "store_settings_manage",
    "personal_settings_manage",
    "corporation_admin",
    "corporation_viewer",
    "store_admin",
]
type DelegatedSupportStatusLiteral = Literal["requested", "approved", "active", "ended", "revoked"]
type DelegatedSupportOperationLiteral = Literal["read", "search", "maintenance"]
type StoreBusinessStatusLiteral = Literal[
    "preparing",
    "preparation_cancelled",
    "open",
    "suspended",
    "closed",
]
type StoreAccessModeLiteral = Literal["full", "read_only", "denied"]
type AccessibleStoreAccessModeLiteral = Literal["full", "read_only"]
type LandingEmptyStateKind = Literal["none", "corporation_admin_empty", "store_user_no_stores"]


def evaluate_store_access_mode_literal(
    business_status: StoreBusinessStatusLiteral,
    *,
    closed_store_view_enabled: bool,
    system_input_status: Literal["enabled", "read_only"],
) -> StoreAccessModeLiteral:
    """店舗の営業状態等からアクセスモードを返す公開契約の判定。

    営業中・開設準備中はシステム入力状態が閲覧専用なら閲覧専用、それ以外は
    全許可。閉店・休止は閉店店舗閲覧オプション有効時のみ閲覧専用で、
    それ以外は拒否する（Domain の evaluate_store_access_mode と同一判定）。
    """
    if business_status in ("open", "preparing"):
        return "read_only" if system_input_status == "read_only" else "full"
    if business_status in ("closed", "suspended"):
        return "read_only" if closed_store_view_enabled else "denied"
    return "denied"


def is_tenant_operation_allowed_in_store_mode(
    operation: TenantOperationLiteral,
    mode: StoreAccessModeLiteral,
) -> bool:
    """店舗アクセスモードで操作が許可されるかを返す公開契約の判定。

    全許可モードでは全操作、閲覧専用モードでは薬歴閲覧のみ許可し、
    拒否モードでは全操作を許可しない（Domain の TenantOperation と同一判定）。
    """
    return mode == "full" or (mode == "read_only" and operation == "medication_history_read")


@dataclass(frozen=True, slots=True)
class JobTitleView:
    """公開用の法人職種・既定権限表現。"""

    id: str
    name: str
    system_key: Literal["pharmacist", "clerk", "dietitian", "dispensing_assistant"] | None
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
    valid_from: date | None = None
    valid_to: date | None = None
    valid_from_set: bool = True
    valid_to_set: bool = True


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
    valid_from: date | None = None
    valid_to: date | None = None
    valid_from_set: bool = True
    valid_to_set: bool = True


@dataclass(frozen=True, slots=True)
class ManagedStoreSummary:
    """店舗管理者として管理対象となる店舗サマリ。"""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class AffiliatedStoreSummary:
    """スタッフが所属・権限を持つ店舗サマリ（店舗管理者向けの他店舗事実可視化用）。"""

    id: str
    name: str
    editable: bool
    assignment_categories: tuple[str, ...] = ()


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
    is_corporation_viewer: bool = False
    affiliated_stores: tuple[AffiliatedStoreSummary, ...] = ()
    email: str | None = None
    valid_until: date | None = None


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


@dataclass(frozen=True, slots=True)
class StoreClosedViewOptionView:
    """閉店・休止店舗の法令対応閲覧オプション状態。"""

    store_id: str
    business_status: StoreBusinessStatusLiteral
    closed_store_view_enabled: bool
    access_mode: StoreAccessModeLiteral
    updated_by: str | None
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class AccessibleStoreView:
    """ログイン後の法人ユーザーが利用可能な店舗サマリ。"""

    id: str
    name: str
    business_status: StoreBusinessStatusLiteral
    closed_store_view_enabled: bool
    access_mode: AccessibleStoreAccessModeLiteral
    is_store_admin: bool
    permissions: tuple[TenantOperationLiteral, ...]
    brand_name: str | None = None
    pharmacy_name: str = ""

    def __post_init__(self) -> None:
        if not self.pharmacy_name:
            object.__setattr__(
                self,
                "pharmacy_name",
                f"{self.brand_name} {self.name}" if self.brand_name else self.name,
            )


@dataclass(frozen=True, slots=True)
class TenantStoresLandingView:
    """ログイン直後の遷移判定と利用可能店舗一覧。"""

    admin_tier: AdminTierLiteral
    is_corporation_admin: bool
    stores: tuple[AccessibleStoreView, ...]
    recommended_route: str
    empty_state_kind: LandingEmptyStateKind
    is_corporation_viewer: bool = False


@dataclass(frozen=True, slots=True)
class TenantStoreDetailView:
    """店舗画面向けのアクセス検証済み店舗詳細。"""

    id: str
    name: str
    business_status: StoreBusinessStatusLiteral
    closed_store_view_enabled: bool
    access_mode: AccessibleStoreAccessModeLiteral
    can_edit: bool
    is_corporation_admin: bool
    is_store_admin: bool
    permissions: tuple[TenantOperationLiteral, ...]
    is_corporation_viewer: bool = False
    brand_name: str | None = None
    pharmacy_name: str = ""

    def __post_init__(self) -> None:
        if not self.pharmacy_name:
            object.__setattr__(
                self,
                "pharmacy_name",
                f"{self.brand_name} {self.name}" if self.brand_name else self.name,
            )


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

    def list_vendor_job_titles(
        self, actor_id: str, corporation_id: str
    ) -> tuple[JobTitleView, ...]: ...

    def create_vendor_job_title(
        self, actor_id: str, corporation_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView: ...

    def update_vendor_job_title(
        self,
        actor_id: str,
        corporation_id: str,
        job_title_id: str,
        input_data: UpdateJobTitleInput,
    ) -> JobTitleView: ...

    def apply_vendor_job_title_defaults(
        self,
        actor_id: str,
        corporation_id: str,
        job_title_id: str,
        input_data: ApplyJobTitleDefaultsInput,
    ) -> ApplyJobTitleDefaultsResult: ...

    def get_vendor_account_access(
        self, actor_id: str, corporation_id: str, target_user_id: str
    ) -> TenantAccountAccessView: ...

    def set_vendor_account_job_title(
        self, actor_id: str, corporation_id: str, target_user_id: str, job_title_id: str | None
    ) -> TenantAccountAccessView: ...

    def set_corporation_role(
        self, actor_id: str, tenant_id: str, target_user_id: str, role: CorporationRoleLiteral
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

    def list_comprehensive_audit_logs(
        self, actor_id: str, tenant_id: str, query: ListComprehensiveAuditLogsQuery
    ) -> tuple[ComprehensiveAuditLogView, ...]: ...

    def get_suspicious_access_report(
        self, actor_id: str, tenant_id: str
    ) -> SuspiciousAccessReportView: ...

    def create_audit_review(
        self, actor_id: str, tenant_id: str, input_data: CreateAuditReviewInput
    ) -> AuditReviewRecordView: ...

    def request_delegated_support_session(
        self, actor_id: str, tenant_id: str, input_data: CreateDelegatedSupportSessionInput
    ) -> DelegatedSupportSessionView: ...

    def list_delegated_support_sessions(
        self, actor_id: str, tenant_id: str, query: ListDelegatedSupportSessionsQuery
    ) -> tuple[DelegatedSupportSessionView, ...]: ...

    def list_own_delegated_support_sessions(
        self, actor_id: str, corporation_id: str
    ) -> tuple[DelegatedSupportSessionView, ...]: ...

    def approve_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView: ...

    def start_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView: ...

    def end_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView: ...

    def revoke_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView: ...

    def authorize_delegated_support_use(
        self,
        actor_id: str,
        tenant_id: str,
        session_id: str,
        input_data: AuthorizeDelegatedSupportUseInput,
    ) -> DelegatedSupportAuthorizationView: ...

    def get_store_closed_view_option(self, store_id: str) -> StoreClosedViewOptionView: ...

    def set_store_closed_view_option(
        self, actor_id: str, store_id: str, *, enabled: bool
    ) -> StoreClosedViewOptionView: ...

    def list_accessible_stores(self, actor_id: str, tenant_id: str) -> TenantStoresLandingView: ...

    def record_store_visit(self, actor_id: str, tenant_id: str, store_id: str) -> None: ...

    def get_accessible_store(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> TenantStoreDetailView: ...

    def list_vendor_default_job_titles(self, actor_id: str) -> tuple[JobTitleView, ...]: ...

    def create_vendor_default_job_title(
        self, actor_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView: ...

    def update_vendor_default_job_title(
        self, actor_id: str, default_job_title_id: str, input_data: UpdateJobTitleInput
    ) -> JobTitleView: ...

    def delete_vendor_default_job_title(self, actor_id: str, default_job_title_id: str) -> None: ...


@dataclass(frozen=True, slots=True)
class ListComprehensiveAuditLogsQuery:
    """包括的監査ログの照会条件。"""

    operation_type: AuditOperationTypeLiteral | None = None
    actor_user_id: str | None = None
    store_id: str | None = None
    proxy_only: bool = False
    only_anomalies: bool = False
    limit: int = 100


@dataclass(frozen=True, slots=True)
class ComprehensiveAuditLogView:
    """包括的監査ログの公開表現。"""

    id: str
    actor_user_id: str
    actor_display_name: str | None
    on_behalf_of_user_id: str | None
    on_behalf_of_display_name: str | None
    operation_type: AuditOperationTypeLiteral
    resource_type: str
    resource_id: str | None
    store_id: str | None
    store_name: str | None
    patient_id: str | None
    outcome: AuditOutcomeLiteral
    before_summary: dict[str, object] | None
    after_summary: dict[str, object] | None
    anomaly_flags: tuple[AuditAnomalyTypeLiteral, ...]
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class SuspiciousAccessItemView:
    """不審アクセス検知ビューの個別検知項目。"""

    anomaly_type: AuditAnomalyTypeLiteral
    severity: Literal["high", "medium"]
    actor_user_id: str
    actor_display_name: str | None
    on_behalf_of_user_id: str | None
    on_behalf_of_display_name: str | None
    store_id: str | None
    store_name: str | None
    resource_id: str | None
    detail: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class SuspiciousAccessSummaryView:
    """不審アクセス検知の分類別件数サマリ。"""

    total_count: int
    off_hours_count: int
    inactive_account_count: int
    unconfirmed_proxy_draft_count: int
    bulk_patient_read_count: int
    repeated_denied_count: int


@dataclass(frozen=True, slots=True)
class AuditReviewRecordView:
    """不審アクセス定期レビュー記録の公開表現。"""

    id: str
    reviewer_user_id: str
    reviewer_display_name: str | None
    period_from: date
    period_to: date
    summary_note: str
    reviewed_at: datetime


@dataclass(frozen=True, slots=True)
class CreateAuditReviewInput:
    """不審アクセス定期レビュー記録の作成入力。"""

    period_from: date
    period_to: date
    summary_note: str


@dataclass(frozen=True, slots=True)
class SuspiciousAccessReportView:
    """不審アクセス検知ビューと定期レビュー履歴の公開表現。"""

    summary: SuspiciousAccessSummaryView
    items: tuple[SuspiciousAccessItemView, ...]
    reviews: tuple[AuditReviewRecordView, ...]
    can_record_review: bool


@dataclass(frozen=True, slots=True)
class CreateDelegatedSupportSessionInput:
    """保守代行セッションの発行要求入力契約。"""

    vendor_user_id: str
    reason: str
    allowed_operations: tuple[DelegatedSupportOperationLiteral, ...]
    valid_from: datetime
    valid_to: datetime
    store_id: str | None = None


@dataclass(frozen=True, slots=True)
class DelegatedSupportSessionView:
    """保守代行セッションの公開表現。"""

    id: str
    tenant_id: str
    vendor_user_id: str
    vendor_display_name: str | None
    requested_by: str
    reason: str
    allowed_operations: tuple[DelegatedSupportOperationLiteral, ...]
    store_id: str | None
    store_name: str | None
    status: DelegatedSupportStatusLiteral
    valid_from: datetime
    valid_to: datetime
    requested_at: datetime
    approved_by: str | None
    approved_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    ended_by: str | None
    revoked_at: datetime | None
    revoked_by: str | None


@dataclass(frozen=True, slots=True)
class ListDelegatedSupportSessionsQuery:
    """保守代行セッション一覧の照会条件。"""

    status: DelegatedSupportStatusLiteral | None = None
    limit: int = 100


@dataclass(frozen=True, slots=True)
class AuthorizeDelegatedSupportUseInput:
    """保守代行セッションを利用した操作実行の検証入力契約。"""

    operation: DelegatedSupportOperationLiteral
    store_id: str | None = None


@dataclass(frozen=True, slots=True)
class DelegatedSupportAuthorizationView:
    """保守代行セッション利用可否の判定結果。"""

    session_id: str
    allowed: bool
    status: DelegatedSupportStatusLiteral
    valid_from: datetime
    valid_to: datetime
