"""法人アクセス管理の永続化抽象ポート。

auth / staff コンテキストの Entity・値オブジェクト・Application Port への
直接依存を避けるため、認可判定と表示に必要な最小構造型を本モジュールで
定義する（#910）。所属スコープ・ロール名・利用者状態などの認可語彙は
全コンテキスト共有の候補であり foundation への昇格が望ましいが、並行する
他コンテキスト是正との競合を避けるため、現時点では tenant_access 側の
最小型として保持する。文字列値は auth コンテキストの対応する列挙値と
一致させる。
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from types import TracebackType
from typing import Protocol, Self

from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import StaffId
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


class TenantAccessRole(StrEnum):
    """法人アクセス管理の認可判定に必要なロールの最小語彙。

    auth コンテキストの RoleName と同じ文字列値を指す。
    """

    VENDOR_ADMIN = "vendor_admin"
    VENDOR_MEMBER = "vendor_member"
    TENANT_ADMIN = "tenant_admin"
    TENANT_VIEWER = "tenant_viewer"


class TenantAccessUserStatus(StrEnum):
    """法人アクセス管理に必要な利用者状態の最小語彙。

    auth コンテキストの UserStatus と同じ文字列値を指す。
    """

    ACTIVE = "active"
    DISABLED = "disabled"


class TenantAccessScope(Protocol):
    """認可判定に必要な所属スコープの最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


def is_tenant_scope(scope: TenantAccessScope, tenant_id: TenantId) -> bool:
    """所属スコープが指定法人テナントのスコープと一致するかを返す。"""
    return scope.scope_type == "tenant" and scope.tenant_id == tenant_id


def is_vendor_scope(scope: TenantAccessScope) -> bool:
    """所属スコープがベンダースコープかを返す。"""
    return scope.scope_type == "vendor" and scope.tenant_id is None


class _StringValue(Protocol):
    """文字列値を持つ Primitive の最小契約。"""

    @property
    def value(self) -> str: ...


class TenantAccessUser(Protocol):
    """法人アクセス管理に必要な利用者の最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> TenantAccessScope: ...

    @property
    def status(self) -> str: ...

    @property
    def login_id(self) -> _StringValue | None: ...

    @property
    def email(self) -> _StringValue | None: ...

    @property
    def display_name(self) -> _StringValue: ...

    @property
    def valid_until(self) -> date | None: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class TenantRoleAssignment(Protocol):
    """法人アクセス管理に必要なロール付与の最小契約。"""

    @property
    def id(self) -> RoleAssignmentId: ...

    @property
    def user_id(self) -> UserId: ...

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> TenantAccessScope: ...

    def revoke(self, now: AwareDatetime) -> None: ...


class TenantStaffMember(Protocol):
    """アカウント表示に必要なスタッフ人物情報の最小契約。"""

    @property
    def id(self) -> StaffId: ...

    @property
    def user_id(self) -> UserId: ...

    @property
    def family_name(self) -> _StringValue: ...

    @property
    def given_name(self) -> _StringValue: ...

    @property
    def active(self) -> bool: ...


class _EffectivePeriod(Protocol):
    """基準日を含むか判定できる有効期間の最小契約。"""

    def contains(self, day: date) -> bool: ...


class TenantStaffRelation(Protocol):
    """店舗所属カテゴリ表示に必要な所属・配属の最小契約。"""

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def cancelled(self) -> bool: ...

    @property
    def period(self) -> _EffectivePeriod: ...

    @property
    def category(self) -> _StringValue: ...


class _TenantQualification(Protocol):
    """保険薬剤師資格判定に必要な資格改訂の最小契約。"""

    @property
    def kind(self) -> _StringValue: ...

    @property
    def period(self) -> _EffectivePeriod: ...


class TenantQualificationRow(Protocol):
    """監査メタデータ付き資格改訂の最小契約。"""

    @property
    def aggregate(self) -> _TenantQualification: ...


class TenantAccessUserRepository(Protocol):
    """同一トランザクション内の利用者参照の最小契約。"""

    def get_by_id(self, user_id: UserId) -> TenantAccessUser | None: ...

    def list_by_ids(
        self, user_ids: Sequence[UserId]
    ) -> Mapping[UserId, TenantAccessUser]: ...


class TenantRoleAssignmentRepository(Protocol):
    """同一トランザクション内のロール付与参照・付与・失効の最小契約。

    付与は対象利用者の所属スコープと付与先スコープの一致検証を含むため、
    Infrastructure 側実装が auth コンテキストの不変条件をそのまま適用する。
    """

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[TenantRoleAssignment]: ...

    def list_active_for_users(
        self, user_ids: Sequence[UserId], now: AwareDatetime
    ) -> Sequence[TenantRoleAssignment]: ...

    def grant_tenant_role(
        self,
        *,
        assignment_id: RoleAssignmentId,
        user_id: UserId,
        role: TenantAccessRole,
        tenant_id: TenantId,
        valid_from: AwareDatetime,
        granted_at: AwareDatetime,
        granted_by: UserId,
    ) -> None: ...

    def revoke_assignment(
        self, assignment: TenantRoleAssignment, now: AwareDatetime
    ) -> None: ...


class TenantStaffRepository(Protocol):
    """同一トランザクション内のスタッフ参照の最小契約。"""

    def corporation_status(self, corporation_id: CorporationId) -> str | None: ...

    def list_for(self, corporation_id: CorporationId) -> Sequence[TenantStaffMember]: ...

    def get_by_user(
        self, corporation_id: CorporationId, user_id: UserId
    ) -> TenantStaffMember | None: ...


class TenantStaffRelationsRepository(Protocol):
    """同一トランザクション内の所属・配属履歴参照の最小契約。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> Sequence[tuple[TenantStaffRelation, object]]: ...


class TenantStaffQualificationsRepository(Protocol):
    """同一トランザクション内の資格履歴参照の最小契約。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> Sequence[TenantQualificationRow]: ...


class _TenantUsersLookup(Protocol):
    """法人所属利用者一覧だけを必要とする最小契約。"""

    def list_tenant_users(self, tenant_id: TenantId) -> Sequence[TenantAccessUser]: ...


class _ActiveRolesLookup(Protocol):
    """有効ロール付与一覧だけを必要とする最小契約。"""

    def list_active_for_users(
        self, user_ids: Sequence[UserId], now: AwareDatetime
    ) -> Sequence[TenantRoleAssignment]: ...


class LastCorporationAdminGuardUnitOfWork(Protocol):
    """最後の法人管理者保護の判定に必要な最小契約。

    staff コンテキストの UnitOfWork からも構造的に満たせるよう、
    実際に使う参照だけに絞る。
    """

    @property
    def tenant_access(self) -> _TenantUsersLookup: ...

    @property
    def role_assignments(self) -> _ActiveRolesLookup: ...


class _JobTitleDefaultsRepository(Protocol):
    """初期職種の冪等登録に必要な最小契約。"""

    def list_job_titles(self, tenant_id: TenantId) -> tuple[JobTitle, ...]: ...

    def get_job_title_by_name(
        self, tenant_id: TenantId, name: JobTitleName
    ) -> JobTitle | None: ...

    def add_job_title(self, job_title: JobTitle) -> None: ...


class DefaultJobTitlesUnitOfWork(Protocol):
    """初期職種の冪等登録に必要な最小契約。"""

    @property
    def tenant_access(self) -> _JobTitleDefaultsRepository: ...


class InsurancePharmacistUnitOfWork(Protocol):
    """保険薬剤師資格判定に必要な最小契約。"""

    @property
    def staff(self) -> TenantStaffRepository: ...

    @property
    def qualifications(self) -> TenantStaffQualificationsRepository: ...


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

    def list_tenant_users(self, tenant_id: TenantId) -> tuple[TenantAccessUser, ...]: ...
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


class TenantAccessUnitOfWork(Protocol):
    """法人アクセス管理の変更を同一トランザクションで確定する境界。"""

    @property
    def users(self) -> TenantAccessUserRepository: ...

    @property
    def role_assignments(self) -> TenantRoleAssignmentRepository: ...

    @property
    def staff(self) -> TenantStaffRepository: ...

    @property
    def tenant_access(self) -> TenantAccessRepository: ...

    @property
    def relations(self) -> TenantStaffRelationsRepository: ...

    @property
    def qualifications(self) -> TenantStaffQualificationsRepository: ...

    def commit(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


type TenantAccessUnitOfWorkFactory = Callable[[], TenantAccessUnitOfWork]
