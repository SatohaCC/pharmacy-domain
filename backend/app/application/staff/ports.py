"""スタッフの永続化と認証を同時に確定する境界。

auth / tenant_access コンテキストの Entity・値オブジェクト・Application Port への
直接依存を避けるため、認可判定とアカウント・権限操作に必要な最小構造型を
本モジュールで定義する（#908）。所属スコープ・ロール名などの認可語彙は
全コンテキスト共有の候補であり foundation への昇格が望ましいが、AuthScope が
auth の TenantId に依存することと、並行する他コンテキスト是正との競合を
避けるため、現時点では staff 側の最小型として保持する。文字列値は auth /
tenant_access コンテキストの対応する列挙値と一致させる。権限監査の操作種別・
対象範囲は tenant_access の公開契約（contracts.py）の Literal 型を使う。
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from types import TracebackType
from typing import Protocol, Self

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.foundation.ports import IdGenerator
from app.application.staff.contracts import (
    StoredFamilyPharmacistAssessment,
    VendorTenantUserSummary,
)
from app.application.store.contracts import StoreItem
from app.application.tenant_access.contracts import (
    AuditActionLiteral,
    PermissionTargetScopeLiteral,
)
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import (
    PharmacistRegulatoryNotice,
    ProfessionalDevelopmentRecord,
    Staff,
    StaffAppointment,
    StaffLeaveRecord,
    StaffQualification,
    StaffRelation,
    StatutoryPostAssignment,
    WorkRecord,
)
from app.domain.staff.identifiers import (
    FamilyPharmacistAssessmentId,
    PharmacistRegulatoryNoticeId,
    StaffId,
)
from app.domain.staff.repositories import PharmacistRegulatoryNoticeRepository
from app.domain.staff.value_objects import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
    StatutoryPostScope,
    StatutoryPostType,
    WorkSpan,
)
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.identifiers import (
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)


class StaffRole(StrEnum):
    """スタッフ操作の認可判定に必要なロールの最小語彙。

    auth コンテキストの RoleName と同じ文字列値を指す。
    """

    VENDOR_ADMIN = "vendor_admin"
    VENDOR_MEMBER = "vendor_member"
    TENANT_ADMIN = "tenant_admin"
    TENANT_VIEWER = "tenant_viewer"


class StaffAuthScope(Protocol):
    """認可判定に必要な所属スコープの最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


def is_tenant_scope(scope: StaffAuthScope, tenant_id: TenantId) -> bool:
    """所属スコープが指定法人テナントのスコープと一致するかを返す。"""
    return scope.scope_type == "tenant" and scope.tenant_id == tenant_id


def is_vendor_scope(scope: StaffAuthScope) -> bool:
    """所属スコープがベンダースコープかを返す。"""
    return scope.scope_type == "vendor" and scope.tenant_id is None


def scopes_match(left: StaffAuthScope, right: StaffAuthScope) -> bool:
    """2つの所属スコープが一致するかを返す。"""
    return left.scope_type == right.scope_type and left.tenant_id == right.tenant_id


class _StringValue(Protocol):
    """文字列値を持つ Primitive / 列挙の最小契約。"""

    @property
    def value(self) -> str: ...


class StaffAuthUser(Protocol):
    """スタッフ操作に必要な認証アカウントの最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> StaffAuthScope: ...

    @property
    def valid_until(self) -> date | None: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...

    def is_expired_at(self, as_of: AwareDatetime) -> bool: ...

    def would_be_expired_with(self, valid_until: date | None, as_of: AwareDatetime) -> bool: ...


class StaffRoleAssignment(Protocol):
    """認可判定に必要なロール付与の最小契約。"""

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> StaffAuthScope: ...


class StaffAuthUserRepository(Protocol):
    """同一トランザクション内の認証アカウント参照・発行・変更の最小契約。

    発行・変更は auth コンテキストの不変条件（1ユーザー1所属、表示名・
    パスワード再設定・無効化時のトークン世代更新等）を Infrastructure 側
    実装がそのまま適用する。
    """

    def get_by_id(self, user_id: UserId) -> StaffAuthUser | None: ...

    def list_by_ids(self, user_ids: Sequence[UserId]) -> Mapping[UserId, StaffAuthUser]: ...

    def find_by_login_id_in_tenant(
        self, login_id: str, tenant_id: TenantId
    ) -> StaffAuthUser | None: ...

    def create_tenant_user(
        self,
        *,
        actor_id: UserId,
        user_id: UserId,
        tenant_id: TenantId,
        login_id: str,
        email: str | None,
        display_name: str,
        password_hash: str,
        now: AwareDatetime,
        valid_until: date | None,
    ) -> StaffAuthUser: ...

    def save_user(self, user: StaffAuthUser) -> None: ...

    def rename_user(self, user: StaffAuthUser, display_name: str, at: AwareDatetime) -> None: ...

    def set_user_valid_until(
        self, user: StaffAuthUser, valid_until: date | None, at: AwareDatetime
    ) -> None: ...

    def disable_user(self, user: StaffAuthUser, at: AwareDatetime) -> None: ...

    def reset_user_password(
        self, user: StaffAuthUser, password_hash: str, at: AwareDatetime
    ) -> None: ...


class StaffRoleAssignmentRepository(Protocol):
    """同一トランザクション内のロール付与参照・付与・失効の最小契約。

    付与は対象利用者の所属スコープとの一致検証を含むため、Infrastructure
    側実装が auth コンテキストの不変条件をそのまま適用する。
    """

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[StaffRoleAssignment]: ...

    def list_active_user_ids_for_tenant_role(
        self, role: StaffRole, tenant_id: TenantId, now: AwareDatetime
    ) -> tuple[UserId, ...]: ...

    def grant_role(
        self,
        *,
        assignment_id: RoleAssignmentId,
        user: StaffAuthUser,
        role: StaffRole,
        granted_by: UserId,
        now: AwareDatetime,
    ) -> None: ...

    def revoke_all_for_user(self, user_id: UserId, now: AwareDatetime) -> None: ...


class StaffRefreshSessionRepository(Protocol):
    """同一トランザクション内のリフレッシュセッション失効の最小契約。"""

    def revoke_all_for_user(self, user_id: UserId, now: AwareDatetime) -> None: ...


class StaffStoreAdminGrant(Protocol):
    """店舗管理者権限の有無・対象店舗判定に必要な付与の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...


class StaffOperationPermission(Protocol):
    """直接操作権限の有効判定・監査記録に必要な最小契約。"""

    @property
    def operation(self) -> _StringValue: ...

    @property
    def target_scope(self) -> _StringValue: ...

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def conditions(self) -> Mapping[str, bool | str]: ...

    @property
    def granted_at(self) -> AwareDatetime: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class StaffJobTitle(Protocol):
    """職種の存在確認に必要な最小契約。"""

    @property
    def id(self) -> JobTitleId: ...


class StaffStoreAccessRecord(Protocol):
    """店舗アクセスモード判定に必要な店舗状態の最小契約。"""

    @property
    def business_status(self) -> str: ...

    @property
    def closed_store_view_enabled(self) -> bool: ...

    @property
    def system_input_status(self) -> str: ...


@dataclass(frozen=True, slots=True)
class StaffPermissionAuditLogEntry:
    """スタッフ操作から追記する権限監査ログの記録値。

    Infrastructure で tenant_access の PermissionAuditLog へ変換し、
    権限種別と対象範囲の整合などの不変条件をそのまま適用する。
    """

    id: PermissionAuditLogId
    tenant_id: TenantId
    actor_user_id: UserId
    target_user_id: UserId
    action: AuditActionLiteral
    permission: str
    target_scope: PermissionTargetScopeLiteral
    store_id: StoreId | None
    occurred_at: AwareDatetime
    conditions: Mapping[str, bool | str] = field(default_factory=dict)
    reason: str | None = None


class StaffTenantAccessRepository(Protocol):
    """スタッフ操作に必要な法人アクセス管理の最小契約。"""

    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]: ...

    def store_belongs_to_tenant(self, tenant_id: TenantId, store_id: StoreId) -> bool: ...

    def get_job_title(
        self, tenant_id: TenantId, job_title_id: JobTitleId
    ) -> StaffJobTitle | None: ...

    def set_account_job_title(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        job_title_id: JobTitleId | None,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None: ...

    def ensure_default_job_titles(
        self, tenant_id: TenantId, ids: IdGenerator, now: AwareDatetime
    ) -> None: ...

    def get_active_store_admin(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> StaffStoreAdminGrant | None: ...

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> Sequence[StaffStoreAdminGrant]: ...

    def add_store_admin_grant(
        self,
        *,
        grant_id: StoreAdminGrantId,
        tenant_id: TenantId,
        user_id: UserId,
        store_id: StoreId,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> None: ...

    def revoke_all_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> Sequence[StaffStoreAdminGrant]: ...

    def get_active_operation_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> StaffOperationPermission | None: ...

    def add_operation_permission(
        self,
        *,
        permission_id: OperationPermissionId,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        target_scope: PermissionTargetScopeLiteral,
        store_id: StoreId | None,
        conditions: Mapping[str, bool | str],
        valid_from: date | None,
        valid_to: date | None,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> StaffOperationPermission: ...

    def revoke_all_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId, actor_id: UserId, at: AwareDatetime
    ) -> Sequence[StaffOperationPermission]: ...

    def get_store_access_record(self, store_id: StoreId) -> StaffStoreAccessRecord | None: ...

    def add_permission_audit_log(self, entry: StaffPermissionAuditLogEntry) -> None: ...


class StaffPasswordHasher(Protocol):
    """平文パスワードの検証とハッシュ化ポート。

    パスワードポリシー検証は auth コンテキストの Primitive が担い、
    Infrastructure 側実装がそのまま適用する。
    """

    def hash_password(self, raw_password: str) -> str: ...


class StaffAccountInputValidator(Protocol):
    """アカウント発行入力（ログインID・メール・表示名）の検証ポート。

    正規化・形式検証は auth コンテキストの Primitive が担い、
    Infrastructure 側実装がそのまま適用する。正規化済み文字列を返す。
    """

    def validate_login_id(self, raw: str) -> str: ...

    def validate_email(self, raw: str) -> str: ...

    def validate_display_name(self, raw: str) -> str: ...


class StaffAuthorizationReadGateway(Protocol):
    """参照系（GET）の認可検証専用の読取ゲートウェイの最小契約。

    書込用トランザクション（排他ロック）を取得せず、アカウントの有効性・
    ロール・店舗管理権限を検証する。書込操作の認可には使わない。
    """

    def get_user(self, user_id: str) -> StaffAuthUser | None: ...

    def list_active_roles_for_user(
        self, user_id: str, now: datetime
    ) -> Sequence[StaffRoleAssignment]: ...

    def get_active_store_admin(
        self, tenant_id: str, user_id: str, store_id: str
    ) -> StaffStoreAdminGrant | None: ...

    def list_active_store_admins_for_user(
        self, tenant_id: str, user_id: str
    ) -> Sequence[StaffStoreAdminGrant]: ...


class StaffRepository(Protocol):
    """テナントに限定したスタッフの読み書き。"""

    def has_tenant_accounts(self, corporation_id: CorporationId) -> bool: ...
    def corporation_status(self, corporation_id: CorporationId) -> str | None: ...
    def list_for(self, corporation_id: CorporationId) -> tuple[Staff, ...]: ...
    def search_vendor_tenant_users(
        self,
        *,
        as_of_day: date,
        q: str | None = None,
        corporation_id: str | None = None,
        store_id: str | None = None,
    ) -> tuple[VendorTenantUserSummary, ...]: ...
    def get(self, corporation_id: CorporationId, staff_id: StaffId) -> Staff | None: ...
    def get_by_user(self, corporation_id: CorporationId, user_id: UserId) -> Staff | None: ...
    def add(self, staff: Staff) -> None: ...
    def save(self, staff: Staff) -> None: ...


class StatutoryPostRepository(Protocol):
    """汎用の法定・責任者ポスト就任の永続化抽象。"""

    def list_for_tenant(
        self,
        tenant_id: TenantId,
        *,
        post_type: StatutoryPostType | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignment, ...]: ...

    def get_active(
        self,
        tenant_id: TenantId,
        post_type: StatutoryPostType,
        *,
        scope_type: StatutoryPostScope,
        store_id: StoreId | None = None,
    ) -> StatutoryPostAssignment | None: ...

    def list_active_for_staff(
        self, tenant_id: TenantId, staff_id: StaffId
    ) -> tuple[StatutoryPostAssignment, ...]: ...

    def add(self, assignment: StatutoryPostAssignment) -> None: ...

    def save(self, assignment: StatutoryPostAssignment) -> None: ...


class StaffUnitOfWork(Protocol):
    """認証とスタッフ・アクセス権限を同一トランザクションで扱う。"""

    @property
    def users(self) -> StaffAuthUserRepository: ...

    @property
    def role_assignments(self) -> StaffRoleAssignmentRepository: ...

    @property
    def refresh_sessions(self) -> StaffRefreshSessionRepository: ...

    @property
    def staff(self) -> StaffRepository: ...

    @property
    def tenant_access(self) -> StaffTenantAccessRepository: ...

    @property
    def statutory_posts(self) -> StatutoryPostRepository: ...

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    @property
    def relations(self) -> StaffRelationsRepository: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


type StaffUnitOfWorkFactory = Callable[[], StaffUnitOfWork]


class StaffRelationsRepository(Protocol):
    """追記専用の所属契約・配属履歴。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[StaffRelation, AuditMetadata], ...]: ...

    def append(self, relation: StaffRelation, audit: AuditMetadata) -> None: ...

    def all_revisions(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[StaffRelation, AuditMetadata], ...]:
        """記録時点で有効な全改訂を、配属ごとの記録日時順に返す。"""
        ...

    def store_name_at(
        self,
        store_id: StoreId,
        corporation_id: CorporationId,
        day: date,
        recorded_as_of: AwareDatetime | None,
    ) -> str | None:
        """指定日に法人が参照できる店舗名を返す。所属外なら None。"""
        ...

    def ownership_periods(
        self, store_id: StoreId, corporation_id: CorporationId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[EffectiveDateRange, AwareDatetime], ...]:
        """所属期間と、その期間を確定した直近の所属イベントの記録日時を返す。"""
        ...


class StaffRelationsUnitOfWork(StaffUnitOfWork, Protocol):
    """スタッフ照会と配属履歴を同一接続で扱う。"""

    @property
    def relations(self) -> StaffRelationsRepository: ...


type StaffRelationsUnitOfWorkFactory = Callable[[], StaffRelationsUnitOfWork]


class StaffQualificationsRepository(Protocol):
    """追記専用の資格情報の保管先。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffQualification], ...]: ...

    def last_recorded_at(self, corporation_id: CorporationId) -> AwareDatetime | None: ...

    def append(self, item: StaffQualification) -> None: ...


class StaffQualificationsUnitOfWork(StaffUnitOfWork, Protocol):
    """スタッフと資格を同じトランザクションで扱う。"""

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffQualificationsFactory = Callable[[], StaffQualificationsUnitOfWork]


class StaffAppointmentsRepository(Protocol):
    """追記専用の就任改訂を読み書きする。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffAppointment], ...]: ...

    def latest_for_store(
        self, store_id: StoreId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffAppointment], ...]: ...

    def append(self, appointment: StaffAppointment) -> None: ...


class StaffAppointmentsUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """店舗所属の判定と就任登録を同じトランザクションで扱う。"""

    @property
    def appointments(self) -> StaffAppointmentsRepository: ...

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffAppointmentsFactory = Callable[[], StaffAppointmentsUnitOfWork]


class StaffAttendanceRepository(Protocol):
    """勤務の改訂を記録し、履歴と時点の最新を返す。"""

    def latest(
        self,
        staff_id: StaffId,
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedAggregate[WorkRecord], ...]: ...

    def history(
        self, staff_id: StaffId, work_id: str
    ) -> tuple[AuditedAggregate[WorkRecord], ...]: ...

    def last_recorded_at(self, corporation_id: CorporationId) -> AwareDatetime | None: ...

    def confirmed_at_store(
        self,
        corporation_id: CorporationId,
        store_id: StoreId,
        period: WorkSpan,
        recorded_as_of: AwareDatetime,
    ) -> tuple[WorkRecord, ...]: ...

    def append(self, work: WorkRecord) -> None: ...


class StaffAttendanceUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """スタッフと店舗所属、勤務を同一トランザクションで扱う。"""

    @property
    def attendance(self) -> StaffAttendanceRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffAttendanceFactory = Callable[[], StaffAttendanceUnitOfWork]


class StaffProfessionalDevelopmentRepository(Protocol):
    """追記専用の資格更新・研修・地域活動実績の保管先。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[ProfessionalDevelopmentRecord], ...]: ...

    def append(self, item: ProfessionalDevelopmentRecord) -> None: ...


class StaffProfessionalDevelopmentUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """スタッフ・配属・資格更新・研修・地域活動実績を同一トランザクションで扱う。"""

    @property
    def professional_development(self) -> StaffProfessionalDevelopmentRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffProfessionalDevelopmentFactory = Callable[[], StaffProfessionalDevelopmentUnitOfWork]


class StaffLeaveRepository(Protocol):
    """追記専用の休業・復職記録の保管先。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffLeaveRecord], ...]: ...

    def append(self, item: StaffLeaveRecord) -> None: ...


class StaffLeaveUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """スタッフ・配属・休業・復職記録を同一トランザクションで扱う。"""

    @property
    def staff_leave(self) -> StaffLeaveRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffLeaveFactory = Callable[[], StaffLeaveUnitOfWork]


class FamilyPharmacistAssessmentRepository(Protocol):
    """追記専用のかかりつけ薬剤師要件評価の保管先。"""

    def latest_for_staff(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[StoredFamilyPharmacistAssessment, ...]: ...

    def get(
        self, assessment_id: FamilyPharmacistAssessmentId
    ) -> StoredFamilyPharmacistAssessment | None: ...

    def append(self, stored: StoredFamilyPharmacistAssessment) -> None: ...


class StaffFamilyPharmacistUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """スタッフ・配属・勤務・資格・実績・休業・要件評価を同一トランザクションで扱う。"""

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    @property
    def professional_development(self) -> StaffProfessionalDevelopmentRepository: ...

    @property
    def staff_leave(self) -> StaffLeaveRepository: ...

    @property
    def appointments(self) -> StaffAppointmentsRepository: ...

    @property
    def attendance(self) -> StaffAttendanceRepository: ...

    @property
    def family_pharmacist_assessments(self) -> FamilyPharmacistAssessmentRepository: ...

    def set_audit(self, audit: AuditMetadata) -> None: ...


type StaffFamilyPharmacistFactory = Callable[[], StaffFamilyPharmacistUnitOfWork]


class PharmacistNoticeUnitOfWork(Protocol):
    """届出の追記と監査ログを同じ書込境界に置く。"""

    @property
    def notices(self) -> PharmacistRegulatoryNoticeRepository:
        """同一トランザクション内の届出リポジトリを返す。"""
        ...

    @property
    def staff(self) -> StaffRepository:
        """同一トランザクション内のスタッフリポジトリを返す。"""
        ...

    @property
    def users(self) -> StaffAuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        ...

    @property
    def role_assignments(self) -> StaffRoleAssignmentRepository:
        """同一トランザクション内の権限割当リポジトリを返す。"""
        ...

    @property
    def tenant_access(self) -> StaffTenantAccessRepository:
        """同一トランザクション内のテナントアクセスリポジトリを返す。"""
        ...

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
        audit_id: str,
    ) -> None:
        """包括監査ログを追記する。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def __enter__(self) -> PharmacistNoticeUnitOfWork:
        """トランザクションを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄する。"""
        ...


class PharmacistNoticeUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成する。"""

    def __call__(self) -> PharmacistNoticeUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class PharmacistNoticeReadAuditWriter(Protocol):
    """参照時の包括監査ログ追記。書込ロックを取得しない。"""

    def append_read_audit(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object],
        occurred_at: AwareDatetime,
        audit_id: str,
    ) -> None:
        """参照監査ログを通常接続で追記して確定する。"""
        ...


class PharmacistNoticeQueryGateway(Protocol):
    """薬剤師異動届出の読取を担う。"""

    def get_notice(
        self, notice_id: PharmacistRegulatoryNoticeId
    ) -> PharmacistRegulatoryNotice | None: ...

    def list_notices(
        self,
        *,
        store_id: StoreId | None = None,
        staff_id: StaffId | None = None,
        movement_kind: PharmacistMovementKind | None = None,
        recipient_kind: PharmacistNoticeRecipientKind | None = None,
        status: PharmacistNoticeStatus | None = None,
    ) -> tuple[PharmacistRegulatoryNotice, ...]: ...


class PharmacistNoticeStoreLookupPort(Protocol):
    """薬剤師異動届出の対象店舗を照会する。"""

    def get_store(self, store_id: str) -> StoreItem | None: ...
