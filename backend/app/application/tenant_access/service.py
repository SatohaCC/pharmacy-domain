"""法人職種・既定権限・管理者区分・直接操作権限・監査記録のアプリケーションサービス。"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import TracebackType
from typing import Any, Literal, Protocol, Self, TypeVar, cast

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.tenant_access.contracts import (
    AccessibleStoreAccessModeLiteral,
    AccessibleStoreView,
    AdminTierLiteral,
    AffiliatedStoreSummary,
    ApplyJobTitleDefaultsInput,
    ApplyJobTitleDefaultsResult,
    AuditActionLiteral,
    AuditAnomalyTypeLiteral,
    AuditOperationTypeLiteral,
    AuditOutcomeLiteral,
    AuditPermissionLiteral,
    AuditReviewRecordView,
    AuthorizeDelegatedSupportUseInput,
    ComprehensiveAuditLogView,
    CorporationRoleLiteral,
    CreateAuditReviewInput,
    CreateDelegatedSupportSessionInput,
    CreateJobTitleInput,
    DelegatedSupportAuthorizationView,
    DelegatedSupportOperationLiteral,
    DelegatedSupportSessionView,
    DelegatedSupportStatusLiteral,
    DirectPermissionSpec,
    DirectPermissionView,
    JobTitleDefaultOperationLiteral,
    JobTitleView,
    LandingEmptyStateKind,
    ListComprehensiveAuditLogsQuery,
    ListDelegatedSupportSessionsQuery,
    ListPermissionAuditLogsQuery,
    ManagedStoreSummary,
    PermissionAuditLogView,
    PermissionTargetScopeLiteral,
    StoreAccessModeLiteral,
    StoreBusinessStatusLiteral,
    StoreClosedViewOptionView,
    SuspiciousAccessItemView,
    SuspiciousAccessReportView,
    SuspiciousAccessSummaryView,
    SyncAccountPermissionsInput,
    TenantAccountAccessView,
    TenantOperationLiteral,
    TenantStoreDetailView,
    TenantStoresLandingView,
    UpdateJobTitleInput,
)
from app.application.tenant_access.ports import (
    TenantAccessRepository,
    TenantStoreRecord,
    UnconfirmedProxyDraftRecord,
)
from app.domain.auth.entities import (
    RoleAssignment,
    User,
    ensure_other_active_corporation_admin_exists,
)
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName, UserStatus
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME
from app.domain.tenant_access.entities import (
    AuditLog,
    AuditReviewRecord,
    DelegatedSupportSession,
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
    is_off_hours_jst,
    normalize_permission_conditions,
)
from app.domain.tenant_access.identifiers import (
    AuditLogId,
    AuditReviewRecordId,
    DelegatedSupportSessionId,
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    INITIAL_JOB_TITLE_TEMPLATES,
    JOB_TITLE_TEMPLATE_OPERATIONS,
    AdminTier,
    AuditAction,
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    DelegatedSupportOperation,
    DelegatedSupportStatus,
    PermissionTargetScope,
    StoreAccessMode,
    StoreBusinessState,
    SystemJobTitleKey,
    TenantOperation,
    evaluate_store_access_mode,
)

_STORE_TEMPLATE_OPERATIONS: tuple[TenantOperation, ...] = (
    TenantOperation.MEDICATION_HISTORY_READ,
    TenantOperation.MEDICATION_HISTORY_WRITE,
    TenantOperation.MEDICATION_HISTORY_CONFIRM,
)

_STORE_ALL_OPERATIONS: tuple[TenantOperation, ...] = (
    TenantOperation.MEDICATION_HISTORY_READ,
    TenantOperation.MEDICATION_HISTORY_WRITE,
    TenantOperation.MEDICATION_HISTORY_CONFIRM,
    TenantOperation.STORE_SETTINGS_MANAGE,
)


class _ActorAffiliation(Protocol):
    """主体解決に必要な所属スコープの最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


class _ActorUser(Protocol):
    """主体解決に必要なユーザーの最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> _ActorAffiliation: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class _ActorRoleAssignment(Protocol):
    """主体解決に必要なロール付与の最小契約。"""

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> _ActorAffiliation: ...


class _ActorStoreAdminGrant(Protocol):
    """主体解決に必要な店舗管理者付与の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...


_ActorUserT_co = TypeVar("_ActorUserT_co", bound=_ActorUser, covariant=True)


class _ActorUserRepository(Protocol[_ActorUserT_co]):
    """主体解決に必要なユーザーリポジトリの最小契約。"""

    def get_by_id(self, user_id: UserId) -> _ActorUserT_co | None: ...


class _ActorRoleAssignmentRepository(Protocol):
    """主体解決に必要なロール付与リポジトリの最小契約。"""

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[_ActorRoleAssignment]: ...


class _ActorTenantAccessRepository(Protocol):
    """主体解決に必要な法人アクセスリポジトリの最小契約。"""

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> Sequence[_ActorStoreAdminGrant]: ...


class _ActorResolutionUnitOfWork(Protocol[_ActorUserT_co]):
    """法人主体の解決に必要な最小契約（users / role_assignments / tenant_access）。"""

    @property
    def users(self) -> _ActorUserRepository[_ActorUserT_co]: ...

    @property
    def role_assignments(self) -> _ActorRoleAssignmentRepository: ...

    @property
    def tenant_access(self) -> _ActorTenantAccessRepository: ...


class _TenantAccessUserRepository(Protocol):
    """同一トランザクション内の利用者参照の最小契約。"""

    def get_by_id(self, user_id: UserId) -> User | None: ...

    def list_by_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, User]: ...


class _TenantAccessRoleAssignmentRepository(Protocol):
    """同一トランザクション内のロール付与参照・付与・保存の最小契約。"""

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[RoleAssignment]: ...

    def list_active_for_users(
        self, user_ids: Sequence[UserId], now: AwareDatetime
    ) -> Sequence[RoleAssignment]: ...

    def list_active_user_ids_for_role(
        self, role: RoleName, scope: AuthScope, now: AwareDatetime
    ) -> tuple[UserId, ...]: ...

    def add(self, assignment: RoleAssignment) -> None: ...

    def save(self, assignment: RoleAssignment) -> None: ...


class _TenantAccessStaffRepository(Protocol):
    """同一トランザクション内のスタッフ参照の最小契約。"""

    def corporation_status(self, corporation_id: CorporationId) -> str | None: ...

    def list_for(self, corporation_id: CorporationId) -> tuple[Staff, ...]: ...

    def get_by_user(self, corporation_id: CorporationId, user_id: UserId) -> Staff | None: ...


class _StringValue(Protocol):
    """文字列値を持つ Primitive の最小契約。"""

    @property
    def value(self) -> str: ...


class _EffectivePeriod(Protocol):
    """基準日を含むか判定できる有効期間の最小契約。"""

    def contains(self, day: date) -> bool: ...


class _TenantQualification(Protocol):
    """保険薬剤師資格判定に必要な資格改訂の最小契約。"""

    @property
    def kind(self) -> _StringValue: ...

    @property
    def period(self) -> _EffectivePeriod: ...


class _TenantQualificationRow(Protocol):
    """監査メタデータ付き資格改訂の最小契約。"""

    @property
    def aggregate(self) -> _TenantQualification: ...


class _TenantAccessQualificationsRepository(Protocol):
    """同一トランザクション内の資格参照の最小契約。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> Sequence[_TenantQualificationRow]: ...


class _TenantStaffRelation(Protocol):
    """店舗所属カテゴリ表示に必要な所属・配属の最小契約。"""

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def cancelled(self) -> bool: ...

    @property
    def period(self) -> _EffectivePeriod: ...

    @property
    def category(self) -> _StringValue: ...


class _TenantAccessRelationsRepository(Protocol):
    """同一トランザクション内の所属・配属参照の最小契約。"""

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> Sequence[tuple[_TenantStaffRelation, object]]: ...


class TenantAccessUnitOfWork(Protocol):
    """法人アクセス管理と認証・スタッフ参照を同一トランザクションで扱う。

    staff コンテキストの Port 型へ依存しないよう、tenant_access 側で
    必要な最小契約として定義する（#908。#910 で auth / staff 参照の
    最小化をさらに進める）。
    """

    @property
    def users(self) -> _TenantAccessUserRepository: ...

    @property
    def role_assignments(self) -> _TenantAccessRoleAssignmentRepository: ...

    @property
    def tenant_access(self) -> TenantAccessRepository: ...

    @property
    def staff(self) -> _TenantAccessStaffRepository: ...

    @property
    def qualifications(self) -> _TenantAccessQualificationsRepository: ...

    @property
    def relations(self) -> _TenantAccessRelationsRepository: ...

    def commit(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


type TenantAccessUnitOfWorkFactory = Callable[[], TenantAccessUnitOfWork]


@dataclass(frozen=True, slots=True)
class _ActorContext[ActorUserT: _ActorUser]:
    user: ActorUserT
    tenant_id: TenantId
    is_corp_admin: bool
    is_corp_viewer: bool
    managed_store_ids: frozenset[str]
    admin_tier: AdminTier


def _resolve_vendor_actor(
    uow: TenantAccessUnitOfWork,
    actor_id: str,
    corporation_id: str,
    now: AwareDatetime,
) -> tuple[User, TenantId]:
    parsed_actor = UserId.parse(actor_id)
    actor = uow.users.get_by_id(parsed_actor)
    if (
        actor is None
        or not actor.is_active_at(now)
        or actor.affiliation != AuthScope.vendor()
        or not any(
            role.role in (RoleName.VENDOR_ADMIN, RoleName.VENDOR_MEMBER)
            and role.scope == actor.affiliation
            for role in uow.role_assignments.list_active_for_user(actor.id, now)
        )
    ):
        raise ApplicationAuthorizationError("ベンダーユーザー権限が必要です。")
    parsed_tenant = TenantId.parse(corporation_id)
    if uow.staff.corporation_status(CorporationId(parsed_tenant.value)) is None:
        raise ApplicationNotFoundError("対象法人が見つかりません。")
    return actor, parsed_tenant


def ensure_not_last_active_corporation_admin(
    uow: TenantAccessUnitOfWork,
    tenant_id: TenantId,
    target_user_id: UserId,
    now: AwareDatetime,
    *,
    message: str,
) -> None:
    """対象ユーザー以外に有効かつ利用期限内の法人管理者が1名以上残ることを検証する。"""
    admin_ids = uow.role_assignments.list_active_user_ids_for_role(
        RoleName.TENANT_ADMIN, AuthScope.tenant(tenant_id), now
    )
    other_ids = [uid for uid in admin_ids if uid != target_user_id]
    other_users = uow.users.list_by_ids(other_ids)
    ensure_other_active_corporation_admin_exists(
        tuple(other_users.values()),
        as_of=now,
        message=message,
    )


def ensure_default_job_titles(
    uow: TenantAccessUnitOfWork,
    *,
    tenant_id: TenantId,
    ids: IdGenerator,
    now: AwareDatetime,
) -> tuple[JobTitle, ...]:
    """法人に初期職種（薬剤師・事務・栄養士・調剤アシスタント）が未登録であれば冪等に登録する。"""
    existing = uow.tenant_access.list_job_titles(tenant_id)
    by_sys_key = {item.system_key for item in existing if item.system_key is not None}
    created = False
    for raw_key, raw_name, ops in INITIAL_JOB_TITLE_TEMPLATES:
        if raw_key in by_sys_key:
            continue
        sys_key = cast(SystemJobTitleKey, raw_key)
        name = JobTitleName(raw_name)
        if uow.tenant_access.get_job_title_by_name(tenant_id, name) is not None:
            continue
        title = JobTitle(
            id=JobTitleId(ids.new_id()),
            tenant_id=tenant_id,
            name=name,
            system_key=sys_key,
            default_operations=ops,
            created_at=now,
            updated_at=now,
        )
        uow.tenant_access.add_job_title(title)
        created = True
    return uow.tenant_access.list_job_titles(tenant_id) if created else existing


def require_valid_insurance_pharmacist(
    uow: TenantAccessUnitOfWork,
    tenant_id: TenantId,
    target_user_id: UserId,
    now: AwareDatetime,
    *,
    check_date: date | None = None,
) -> None:
    """薬歴確定権限の付与対象が指定時点で有効な保険薬剤師資格を保有していることを検証する。"""
    effective_day = check_date or now.value.astimezone(JAPAN_TIME).date()
    staff = uow.staff.get_by_user(CorporationId(tenant_id.value), target_user_id)
    has_valid = staff is not None and any(
        row.aggregate.kind.value == "保険薬剤師" and row.aggregate.period.contains(effective_day)
        for row in uow.qualifications.latest(staff.id, None)
    )
    if not has_valid:
        raise ApplicationValidationError(
            "薬歴確定権限の付与には有効な保険薬剤師資格が必要です。",
            code="INSURANCE_PHARMACIST_QUALIFICATION_REQUIRED",
        )


def _parse_template_operations(
    raw_ops: Sequence[str],
) -> tuple[TenantOperation, ...]:
    parsed: list[TenantOperation] = []
    for raw in raw_ops:
        try:
            op = TenantOperation(raw)
        except ValueError as exc:
            raise ApplicationValidationError(
                f"不明な操作権限が指定されました: {raw}",
                code="INVALID_PERMISSION_TARGET",
            ) from exc
        if op not in JOB_TITLE_TEMPLATE_OPERATIONS:
            raise ApplicationValidationError(
                f"操作 {op.value} は職種の既定権限に設定できません。",
                code="INVALID_PERMISSION_TARGET",
            )
        if op not in parsed:
            parsed.append(op)
    return tuple(parsed)


def _parse_spec(
    spec: DirectPermissionSpec,
) -> tuple[
    TenantOperation,
    PermissionTargetScope,
    StoreId | None,
    dict[str, bool | str],
    date | None,
    date | None,
]:
    try:
        operation = TenantOperation(spec.operation)
        target_scope = PermissionTargetScope(spec.target_scope)
    except ValueError as exc:
        raise ApplicationValidationError(
            "操作または対象範囲の指定が不正です。",
            code="INVALID_PERMISSION_TARGET",
        ) from exc
    if target_scope != operation.allowed_target_scope():
        raise ApplicationValidationError(
            f"操作 {operation.value} に対して対象範囲 {target_scope.value} は指定できません。",
            code="INVALID_PERMISSION_TARGET",
        )
    if target_scope == PermissionTargetScope.STORE:
        if not spec.store_id:
            raise ApplicationValidationError(
                "店舗範囲の操作権限には店舗IDが必須です。",
                code="INVALID_PERMISSION_TARGET",
            )
        store_id: StoreId | None = StoreId.parse(spec.store_id)
    else:
        if spec.store_id is not None:
            raise ApplicationValidationError(
                "本人範囲の操作権限には店舗IDを指定できません。",
                code="INVALID_PERMISSION_TARGET",
            )
        store_id = None
    if (
        spec.valid_from is not None
        and spec.valid_to is not None
        and spec.valid_from > spec.valid_to
    ):
        raise ApplicationValidationError(
            "有効期間の終了日は開始日以降で指定してください。",
            code="INVALID_PERMISSION_TARGET",
        )
    conditions = dict(spec.conditions) if spec.conditions else {}
    return operation, target_scope, store_id, conditions, spec.valid_from, spec.valid_to


def _to_job_title_view(title: JobTitle) -> JobTitleView:
    return JobTitleView(
        id=title.id.value,
        name=title.name.value,
        system_key=title.system_key,
        default_operations=tuple(
            cast(JobTitleDefaultOperationLiteral, op.value) for op in title.default_operations
        ),
        created_at=title.created_at.value,
        updated_at=title.updated_at.value,
    )


def _to_permission_view(
    perm: OperationPermission,
    store_names: dict[str, str],
) -> DirectPermissionView:
    store_id = perm.store_id.value if perm.store_id is not None else None
    return DirectPermissionView(
        id=perm.id.value,
        operation=cast(TenantOperationLiteral, perm.operation.value),
        target_scope=cast(PermissionTargetScopeLiteral, perm.target_scope.value),
        store_id=store_id,
        store_name=store_names.get(store_id) if store_id is not None else None,
        conditions=dict(perm.conditions),
        valid_from=perm.valid_from,
        valid_to=perm.valid_to,
        granted_by=perm.granted_by.value,
        granted_at=perm.granted_at.value,
    )


def _to_audit_log_view(log: PermissionAuditLog) -> PermissionAuditLogView:
    return PermissionAuditLogView(
        id=log.id.value,
        actor_user_id=log.actor_user_id.value,
        target_user_id=log.target_user_id.value,
        action=cast(AuditActionLiteral, log.action.value),
        permission=cast(AuditPermissionLiteral, log.permission),
        target_scope=cast(PermissionTargetScopeLiteral, log.target_scope.value),
        store_id=log.store_id.value if log.store_id is not None else None,
        conditions=dict(log.conditions),
        reason=log.reason,
        occurred_at=log.occurred_at.value,
    )


def _resolve_actor[ActorUserT: _ActorUser](
    uow: _ActorResolutionUnitOfWork[ActorUserT],
    actor_id: str,
    tenant_id: str,
    now: AwareDatetime,
    store_names: dict[str, str],
) -> _ActorContext[ActorUserT]:
    parsed_tenant = TenantId.parse(tenant_id)
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    scope = AuthScope.tenant(parsed_tenant)

    def _scope_matches(candidate: _ActorAffiliation) -> bool:
        return (
            candidate.scope_type == scope.scope_type.value
            and candidate.tenant_id == scope.tenant_id
        )

    if actor is None or not actor.is_active_at(now) or not _scope_matches(actor.affiliation):
        raise ApplicationAuthorizationError(
            "有効な法人アカウントが必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    active_roles = uow.role_assignments.list_active_for_user(actor.id, now)
    is_corp_admin = any(
        role.role == RoleName.TENANT_ADMIN.value and _scope_matches(role.scope)
        for role in active_roles
    )
    is_corp_viewer = not is_corp_admin and any(
        role.role == RoleName.TENANT_VIEWER.value and _scope_matches(role.scope)
        for role in active_roles
    )
    grants = uow.tenant_access.list_active_store_admins_for_user(parsed_tenant, actor.id)
    managed_store_ids = frozenset(
        grant.store_id.value for grant in grants if grant.store_id.value in store_names
    )
    if is_corp_admin:
        admin_tier = AdminTier.CORPORATION_ADMIN
    elif is_corp_viewer:
        admin_tier = AdminTier.CORPORATION_VIEWER
    elif managed_store_ids:
        admin_tier = AdminTier.STORE_ADMIN
    else:
        admin_tier = AdminTier.STORE_USER
    return _ActorContext(
        user=actor,
        tenant_id=parsed_tenant,
        is_corp_admin=is_corp_admin,
        is_corp_viewer=is_corp_viewer,
        managed_store_ids=managed_store_ids,
        admin_tier=admin_tier,
    )


def _require_corp_admin(ctx: _ActorContext[Any]) -> None:
    if not ctx.is_corp_admin:
        raise ApplicationAuthorizationError(
            "この操作には法人管理者権限が必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )


def _require_corp_or_store_admin(ctx: _ActorContext[Any]) -> None:
    if ctx.admin_tier not in (AdminTier.CORPORATION_ADMIN, AdminTier.STORE_ADMIN):
        raise ApplicationAuthorizationError(
            "権限管理を行う管理者権限がありません。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )


def _require_management_reader(ctx: _ActorContext[Any]) -> None:
    if ctx.admin_tier == AdminTier.STORE_USER:
        raise ApplicationAuthorizationError(
            "管理情報を閲覧する権限がありません。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )


def _require_target_user(
    uow: TenantAccessUnitOfWork,
    tenant_id: TenantId,
    target_user_id: str,
) -> User:
    target = uow.users.get_by_id(UserId.parse(target_user_id))
    if target is None or target.affiliation != AuthScope.tenant(tenant_id):
        raise ApplicationNotFoundError("対象ユーザーが見つかりません。")
    return target


def _store_access_mode(record: TenantStoreRecord) -> StoreAccessMode:
    return evaluate_store_access_mode(
        record.business_status,
        closed_view_option_enabled=record.closed_store_view_enabled,
        system_input_status=record.system_input_status,
    )


def _require_operation_allowed_for_store_state(
    uow: TenantAccessUnitOfWork,
    store_id: StoreId,
    operation: TenantOperation,
) -> StoreAccessMode:
    record = uow.tenant_access.get_store_access_record(store_id)
    if record is None:
        raise ApplicationNotFoundError("対象店舗が見つかりません。")
    mode = _store_access_mode(record)
    if mode == StoreAccessMode.DENIED:
        raise ApplicationAuthorizationError(
            "この営業状態の店舗には操作権限を付与できません。",
            code="STORE_ACCESS_DENIED",
        )
    if not operation.is_allowed_in_store_mode(mode):
        raise ApplicationAuthorizationError(
            "読み取り専用モードの店舗には閲覧権限のみ設定できます。",
            code="STORE_READ_ONLY",
        )
    return mode


def _require_full_store_mode(uow: TenantAccessUnitOfWork, store_id: StoreId) -> None:
    record = uow.tenant_access.get_store_access_record(store_id)
    if record is None:
        raise ApplicationNotFoundError("対象店舗が見つかりません。")
    mode = _store_access_mode(record)
    if mode == StoreAccessMode.DENIED:
        raise ApplicationAuthorizationError(
            "この営業状態の店舗には店舗管理者権限を付与できません。",
            code="STORE_ACCESS_DENIED",
        )
    if mode == StoreAccessMode.READ_ONLY:
        raise ApplicationAuthorizationError(
            "読み取り専用モードの店舗には店舗管理者権限を付与できません。",
            code="STORE_READ_ONLY",
        )


def _to_closed_view_option_view(record: TenantStoreRecord) -> StoreClosedViewOptionView:
    mode = _store_access_mode(record)
    return StoreClosedViewOptionView(
        store_id=record.store_id.value,
        business_status=cast(StoreBusinessStatusLiteral, record.business_status.value),
        closed_store_view_enabled=record.closed_store_view_enabled,
        access_mode=cast(StoreAccessModeLiteral, mode.value),
        updated_by=record.option_updated_by.value if record.option_updated_by else None,
        updated_at=record.option_updated_at.value if record.option_updated_at else None,
    )


def _build_account_view(
    *,
    user: User,
    staff: Staff | None,
    is_corp_admin: bool,
    is_corp_viewer: bool,
    managed_store_ids: Sequence[str],
    store_names: dict[str, str],
    job_title: JobTitle | None,
    permissions: Sequence[OperationPermission],
    visible_store_filter: frozenset[str] | None = None,
    assignment_categories_by_store: Mapping[str, Sequence[str]] | None = None,
) -> TenantAccountAccessView:
    filtered_managed_ids = tuple(
        sid
        for sid in managed_store_ids
        if sid in store_names and (visible_store_filter is None or sid in visible_store_filter)
    )
    managed_stores = tuple(
        ManagedStoreSummary(id=sid, name=store_names[sid]) for sid in filtered_managed_ids
    )
    if is_corp_admin:
        tier: AdminTierLiteral = "corporation_admin"
    elif is_corp_viewer:
        tier = "corporation_viewer"
    elif any(sid in store_names for sid in managed_store_ids):
        tier = "store_admin"
    else:
        tier = "store_user"

    filtered_perms = tuple(
        _to_permission_view(perm, store_names)
        for perm in permissions
        if visible_store_filter is None
        or (perm.store_id is not None and perm.store_id.value in visible_store_filter)
    )

    cats_map = assignment_categories_by_store or {}
    affiliated_ids: list[str] = []
    for sid in cats_map:
        if sid in store_names and sid not in affiliated_ids:
            affiliated_ids.append(sid)
    for sid in managed_store_ids:
        if sid in store_names and sid not in affiliated_ids:
            affiliated_ids.append(sid)
    for perm in permissions:
        if perm.store_id is not None:
            sid = perm.store_id.value
            if sid in store_names and sid not in affiliated_ids:
                affiliated_ids.append(sid)
    affiliated_stores = tuple(
        AffiliatedStoreSummary(
            id=sid,
            name=store_names[sid],
            editable=(visible_store_filter is None or sid in visible_store_filter),
            assignment_categories=tuple(dict.fromkeys(cats_map.get(sid, ()))),
        )
        for sid in affiliated_ids
    )

    return TenantAccountAccessView(
        user_id=user.id.value,
        staff_id=staff.id.value if staff is not None else None,
        login_id=user.login_id.value if user.login_id is not None else None,
        email=user.email.value if user.email is not None else None,
        valid_until=user.valid_until,
        family_name=staff.family_name.value if staff is not None else None,
        given_name=staff.given_name.value if staff is not None else None,
        active=user.status == UserStatus.ACTIVE and (staff.active if staff is not None else True),
        admin_tier=tier,
        is_corporation_admin=is_corp_admin,
        is_corporation_viewer=is_corp_viewer and not is_corp_admin,
        managed_store_ids=filtered_managed_ids,
        managed_stores=managed_stores,
        job_title_id=job_title.id.value if job_title is not None else None,
        job_title_name=job_title.name.value if job_title is not None else None,
        permissions=filtered_perms,
        affiliated_stores=affiliated_stores,
    )


def _staff_assignment_categories(
    uow: TenantAccessUnitOfWork,
    staff: Staff | None,
    as_of_day: date,
) -> dict[str, list[str]]:
    if staff is None:
        return {}
    result: dict[str, list[str]] = {}
    for relation, _ in uow.relations.latest(staff.id, None):
        if (
            relation.store_id is not None
            and not relation.cancelled
            and relation.period.contains(as_of_day)
        ):
            result.setdefault(relation.store_id.value, []).append(relation.category.value)
    return result


def _require_corporation_admin(ctx: _ActorContext[Any]) -> None:
    """法人管理者のみ許可される操作の実行者を検証する。"""
    if not ctx.is_corp_admin:
        raise ApplicationAuthorizationError(
            "この操作は法人管理者のみ実行できます。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )


def _to_delegated_support_session_view(
    session: DelegatedSupportSession,
    vendor_names: Mapping[str, str],
    store_names: Mapping[str, str],
) -> DelegatedSupportSessionView:
    """保守代行セッションのドメイン表現を公開表現へ変換する。"""
    store_id = session.store_id.value if session.store_id is not None else None
    return DelegatedSupportSessionView(
        id=session.id.value,
        tenant_id=session.tenant_id.value,
        vendor_user_id=session.vendor_user_id.value,
        vendor_display_name=vendor_names.get(session.vendor_user_id.value),
        requested_by=session.requested_by.value,
        reason=session.reason,
        allowed_operations=tuple(
            cast(DelegatedSupportOperationLiteral, operation.value)
            for operation in session.allowed_operations
        ),
        store_id=store_id,
        store_name=store_names.get(store_id) if store_id is not None else None,
        status=cast(DelegatedSupportStatusLiteral, session.status.value),
        valid_from=session.valid_from.value,
        valid_to=session.valid_to.value,
        requested_at=session.requested_at.value,
        approved_by=session.approved_by.value if session.approved_by is not None else None,
        approved_at=session.approved_at.value if session.approved_at is not None else None,
        started_at=session.started_at.value if session.started_at is not None else None,
        ended_at=session.ended_at.value if session.ended_at is not None else None,
        ended_by=session.ended_by.value if session.ended_by is not None else None,
        revoked_at=session.revoked_at.value if session.revoked_at is not None else None,
        revoked_by=session.revoked_by.value if session.revoked_by is not None else None,
    )


def _parse_delegated_operations(
    raw_operations: Sequence[str],
) -> tuple[DelegatedSupportOperation, ...]:
    """保守代行で許可する操作種別の入力値を検証して正規化する。"""
    try:
        parsed = tuple(DelegatedSupportOperation(raw) for raw in raw_operations)
    except ValueError as exc:
        raise ApplicationValidationError(
            "保守代行で許可できる操作は read・search・maintenance のみです。",
            code="INVALID_DELEGATED_SUPPORT_OPERATION",
        ) from exc
    if not parsed:
        raise ApplicationValidationError(
            "保守代行で許可する操作を 1 件以上指定してください。",
            code="INVALID_DELEGATED_SUPPORT_OPERATION",
        )
    return parsed


class TenantAccessService:
    """法人の職種・既定権限・管理者区分・直接操作権限・監査記録を管理する。"""

    def __init__(self, uow: TenantAccessUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def _assemble_single_account(
        self,
        uow: TenantAccessUnitOfWork,
        *,
        tenant_id: TenantId,
        target: User,
        now: AwareDatetime,
        store_names: dict[str, str],
        visible_store_filter: frozenset[str] | None,
    ) -> TenantAccountAccessView:
        corp_id = CorporationId(tenant_id.value)
        staff = uow.staff.get_by_user(corp_id, target.id)
        roles = uow.role_assignments.list_active_for_user(target.id, now)
        is_corp_admin = any(
            r.role == RoleName.TENANT_ADMIN and r.scope == AuthScope.tenant(tenant_id)
            for r in roles
        )
        is_corp_viewer = not is_corp_admin and any(
            r.role == RoleName.TENANT_VIEWER and r.scope == AuthScope.tenant(tenant_id)
            for r in roles
        )
        store_admins = uow.tenant_access.list_active_store_admins_for_user(tenant_id, target.id)
        managed_ids = tuple(
            g.store_id.value for g in store_admins if g.store_id.value in store_names
        )
        job_title = uow.tenant_access.get_account_job_title(tenant_id, target.id)
        permissions = uow.tenant_access.list_active_permissions_for_user(tenant_id, target.id)
        today = now.value.astimezone(JAPAN_TIME).date()
        assignment_categories = _staff_assignment_categories(uow, staff, today)
        return _build_account_view(
            user=target,
            staff=staff,
            is_corp_admin=is_corp_admin,
            is_corp_viewer=is_corp_viewer,
            managed_store_ids=managed_ids,
            store_names=store_names,
            job_title=job_title,
            permissions=permissions,
            visible_store_filter=visible_store_filter,
            assignment_categories_by_store=assignment_categories,
        )

    def _grant_permission_internal(
        self,
        uow: TenantAccessUnitOfWork,
        *,
        actor_id: UserId,
        tenant_id: TenantId,
        target_user: User,
        operation: TenantOperation,
        target_scope: PermissionTargetScope,
        store_id: StoreId | None,
        conditions: dict[str, bool | str] | None,
        reason: str | None,
        now: AwareDatetime,
        valid_from: date | None = None,
        valid_to: date | None = None,
    ) -> bool:
        existing = uow.tenant_access.get_active_permission(
            tenant_id, target_user.id, operation, store_id
        )
        normalized_conditions = normalize_permission_conditions(operation, conditions)
        if existing is not None:
            if (
                existing.conditions == normalized_conditions
                and existing.valid_from == valid_from
                and existing.valid_to == valid_to
            ):
                return False
            self._revoke_permission_internal(
                uow,
                actor_id=actor_id,
                tenant_id=tenant_id,
                target_user_id=target_user.id,
                operation=operation,
                store_id=store_id,
                reason=reason,
                now=now,
            )
        permission = OperationPermission(
            id=OperationPermissionId(self._ids.new_id()),
            tenant_id=tenant_id,
            user_id=target_user.id,
            operation=operation,
            target_scope=target_scope,
            store_id=store_id,
            conditions=conditions or {},
            valid_from=valid_from,
            valid_to=valid_to,
            granted_by=actor_id,
            granted_at=now,
        )
        uow.tenant_access.add_permission(permission)
        uow.tenant_access.add_audit_log(
            PermissionAuditLog(
                id=PermissionAuditLogId(self._ids.new_id()),
                tenant_id=tenant_id,
                actor_user_id=actor_id,
                target_user_id=target_user.id,
                action=AuditAction.GRANT,
                permission=operation.value,
                target_scope=target_scope,
                store_id=store_id,
                conditions=permission.conditions,
                reason=reason,
                occurred_at=now,
            )
        )
        return True

    def _revoke_permission_internal(
        self,
        uow: TenantAccessUnitOfWork,
        *,
        actor_id: UserId,
        tenant_id: TenantId,
        target_user_id: UserId,
        operation: TenantOperation,
        store_id: StoreId | None,
        reason: str | None,
        now: AwareDatetime,
    ) -> bool:
        existing = uow.tenant_access.get_active_permission(
            tenant_id, target_user_id, operation, store_id
        )
        if existing is None:
            return False
        revoked = existing.revoke(actor_id=actor_id, at=now)
        uow.tenant_access.save_permission(revoked)
        uow.tenant_access.add_audit_log(
            PermissionAuditLog(
                id=PermissionAuditLogId(self._ids.new_id()),
                tenant_id=tenant_id,
                actor_user_id=actor_id,
                target_user_id=target_user_id,
                action=AuditAction.REVOKE,
                permission=operation.value,
                target_scope=existing.target_scope,
                store_id=existing.store_id,
                conditions=existing.conditions,
                reason=reason,
                occurred_at=now,
            )
        )
        return True

    def _authorize_permission_mutation(
        self,
        uow: TenantAccessUnitOfWork,
        ctx: _ActorContext[User],
        *,
        target_user: User,
        operation: TenantOperation,
        store_id: StoreId | None,
        is_grant: bool,
        now: AwareDatetime,
        valid_from: date | None = None,
    ) -> None:
        if operation == TenantOperation.STORE_SETTINGS_MANAGE:
            if not ctx.is_corp_admin:
                raise ApplicationAuthorizationError(
                    "店舗設定変更権限の付与・取消は法人管理者のみ実行できます。",
                    code="INSUFFICIENT_PERMISSION_SCOPE",
                )
            assert store_id is not None
            if not uow.tenant_access.store_belongs_to_tenant(ctx.tenant_id, store_id):
                raise ApplicationNotFoundError("対象店舗が見つかりません。")
            if is_grant:
                _require_operation_allowed_for_store_state(uow, store_id, operation)
            if (
                is_grant
                and uow.tenant_access.get_active_store_admin(
                    ctx.tenant_id, target_user.id, store_id
                )
                is None
            ):
                raise ApplicationValidationError(
                    "店舗設定変更権限は対象店舗の店舗管理者にのみ付与できます。",
                    code="INVALID_PERMISSION_TARGET",
                )
            return

        if operation == TenantOperation.PERSONAL_SETTINGS_MANAGE:
            if not ctx.is_corp_admin:
                raise ApplicationAuthorizationError(
                    "個人設定変更権限の付与・取消は法人管理者のみ実行できます。",
                    code="INSUFFICIENT_PERMISSION_SCOPE",
                )
            return

        assert store_id is not None
        if not ctx.is_corp_admin:
            if store_id.value not in ctx.managed_store_ids:
                raise ApplicationAuthorizationError(
                    "管理対象外の店舗に対して操作権限を変更できません。",
                    code="INSUFFICIENT_PERMISSION_SCOPE",
                )
        elif not uow.tenant_access.store_belongs_to_tenant(ctx.tenant_id, store_id):
            raise ApplicationNotFoundError("対象店舗が見つかりません。")
        if is_grant:
            _require_operation_allowed_for_store_state(uow, store_id, operation)
            if operation == TenantOperation.MEDICATION_HISTORY_CONFIRM:
                require_valid_insurance_pharmacist(
                    uow,
                    ctx.tenant_id,
                    target_user.id,
                    now,
                    check_date=valid_from,
                )

    def initialize_for_corporation(self, corporation_id: str, now: AwareDatetime) -> None:
        """法人作成時にベンダー管理のデフォルト職種・既定権限（未登録時は標準テンプレート）を自動適用する。"""
        with self._uow() as uow:
            parsed_tenant = TenantId.parse(corporation_id)
            vendor_defaults = uow.tenant_access.list_vendor_default_job_titles()
            if vendor_defaults:
                for row in vendor_defaults:
                    raw_ops = row.get("default_operations")
                    ops = (
                        tuple(TenantOperation(str(op)) for op in raw_ops)
                        if isinstance(raw_ops, list)
                        else ()
                    )
                    raw_key = row.get("system_key")
                    system_key = (
                        cast(
                            Literal["pharmacist", "clerk", "dietitian", "dispensing_assistant"],
                            str(raw_key),
                        )
                        if raw_key is not None
                        else None
                    )
                    job_title = JobTitle(
                        id=JobTitleId.parse(self._ids.new_id()),
                        tenant_id=parsed_tenant,
                        name=JobTitleName.parse(str(row["name"])),
                        system_key=system_key,
                        default_operations=ops,
                        created_at=now,
                        updated_at=now,
                    )
                    uow.tenant_access.add_job_title(job_title)
            else:
                ensure_default_job_titles(
                    uow,
                    tenant_id=parsed_tenant,
                    ids=self._ids,
                    now=now,
                )
            uow.commit()

    def get_my_access(self, actor_id: str, tenant_id: str) -> TenantAccountAccessView:
        """ログイン中ユーザー自身の管理者区分・職種・有効操作権限を返す。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=ctx.user,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=None,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _list_job_titles(
        self, actor_id: str, tenant_id: str, *, as_vendor: bool
    ) -> tuple[JobTitleView, ...]:
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_management_reader(ctx)
                    if ctx.is_corp_viewer:
                        titles = uow.tenant_access.list_job_titles(parsed_tenant)
                        return tuple(_to_job_title_view(title) for title in titles)
                titles = ensure_default_job_titles(
                    uow, tenant_id=parsed_tenant, ids=self._ids, now=now
                )
                uow.commit()
                return tuple(_to_job_title_view(title) for title in titles)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _create_job_title(
        self,
        actor_id: str,
        tenant_id: str,
        input_data: CreateJobTitleInput,
        *,
        as_vendor: bool,
    ) -> JobTitleView:
        try:
            now = AwareDatetime(self._clock.now())
            name = JobTitleName.parse(input_data.name)
            operations = _parse_template_operations(input_data.default_operations)
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_corp_admin(ctx)
                ensure_default_job_titles(uow, tenant_id=parsed_tenant, ids=self._ids, now=now)
                title = JobTitle(
                    id=JobTitleId(self._ids.new_id()),
                    tenant_id=parsed_tenant,
                    name=name,
                    system_key=None,
                    default_operations=operations,
                    created_at=now,
                    updated_at=now,
                )
                uow.tenant_access.add_job_title(title)
                uow.commit()
                return _to_job_title_view(title)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _update_job_title(
        self,
        actor_id: str,
        tenant_id: str,
        job_title_id: str,
        input_data: UpdateJobTitleInput,
        *,
        as_vendor: bool,
    ) -> JobTitleView:
        try:
            now = AwareDatetime(self._clock.now())
            parsed_job_title_id = JobTitleId.parse(job_title_id)
            name = JobTitleName.parse(input_data.name)
            operations = _parse_template_operations(input_data.default_operations)
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_corp_admin(ctx)
                title = uow.tenant_access.get_job_title(parsed_tenant, parsed_job_title_id)
                if title is None:
                    raise ApplicationNotFoundError("指定された職種が見つかりません。")
                updated = title.update(name=name, default_operations=operations, now=now)
                uow.tenant_access.save_job_title(updated)
                uow.commit()
                return _to_job_title_view(updated)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _apply_job_title_defaults(
        self,
        actor_id: str,
        tenant_id: str,
        job_title_id: str,
        input_data: ApplyJobTitleDefaultsInput,
        *,
        as_vendor: bool,
    ) -> ApplyJobTitleDefaultsResult:
        try:
            now = AwareDatetime(self._clock.now())
            parsed_job_title_id = JobTitleId.parse(job_title_id)
            with self._uow() as uow:
                if as_vendor:
                    actor, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                    actor_user_id = actor.id
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_corp_admin(ctx)
                    actor_user_id = ctx.user.id
                title = uow.tenant_access.get_job_title(parsed_tenant, parsed_job_title_id)
                if title is None:
                    raise ApplicationNotFoundError("指定された職種が見つかりません。")

                explicit_stores: list[StoreId] = []
                for raw_store_id in dict.fromkeys(input_data.store_ids):
                    sid = StoreId.parse(raw_store_id)
                    if not uow.tenant_access.store_belongs_to_tenant(parsed_tenant, sid):
                        raise ApplicationNotFoundError("対象店舗が見つかりません。")
                    explicit_stores.append(sid)

                target_users: list[User] = []
                if input_data.target_user_ids:
                    for raw_uid in dict.fromkeys(input_data.target_user_ids):
                        target = _require_target_user(uow, parsed_tenant, raw_uid)
                        if target.status != UserStatus.ACTIVE:
                            raise ApplicationConflictError(
                                "利用停止中のアカウントには既定権限を反映できません。"
                            )
                        assigned_title = uow.tenant_access.get_account_job_title(
                            parsed_tenant, target.id
                        )
                        if assigned_title is None or assigned_title.id != title.id:
                            raise ApplicationValidationError(
                                "指定された職種が割り当てられていないアカウントは反映対象にできません。",
                                code="INVALID_PERMISSION_TARGET",
                            )
                        target_users.append(target)
                else:
                    user_ids = uow.tenant_access.list_user_ids_by_job_title(parsed_tenant, title.id)
                    for uid in user_ids:
                        found = uow.users.get_by_id(uid)
                        if found is not None and found.status == UserStatus.ACTIVE:
                            target_users.append(found)

                desired_ops = set(title.default_operations)
                store_modes: dict[str, StoreAccessMode] = {
                    rec.store_id.value: _store_access_mode(rec)
                    for rec in uow.tenant_access.list_tenant_stores(parsed_tenant)
                }
                if explicit_stores:
                    for sid in explicit_stores:
                        mode = store_modes.get(sid.value, StoreAccessMode.DENIED)
                        if mode == StoreAccessMode.DENIED:
                            raise ApplicationAuthorizationError(
                                "この営業状態の店舗には操作権限を付与できません。",
                                code="STORE_ACCESS_DENIED",
                            )
                        if mode == StoreAccessMode.READ_ONLY and any(
                            not op.is_allowed_in_store_mode(mode)
                            for op in desired_ops
                            if op in _STORE_TEMPLATE_OPERATIONS
                        ):
                            raise ApplicationAuthorizationError(
                                "読み取り専用モードの店舗には閲覧権限のみ設定できます。",
                                code="STORE_READ_ONLY",
                            )

                updated_user_ids: list[str] = []
                granted_count = 0
                revoked_count = 0

                for target in target_users:
                    user_changed = False
                    if explicit_stores:
                        user_stores = list(explicit_stores)
                    else:
                        active_perms = uow.tenant_access.list_active_permissions_for_user(
                            parsed_tenant, target.id
                        )
                        seen_store_ids: list[StoreId] = []
                        for perm in active_perms:
                            if (
                                perm.operation in _STORE_TEMPLATE_OPERATIONS
                                and perm.store_id is not None
                                and perm.store_id not in seen_store_ids
                            ):
                                seen_store_ids.append(perm.store_id)
                        user_stores = seen_store_ids

                    for store_id in user_stores:
                        mode = store_modes.get(store_id.value, StoreAccessMode.DENIED)
                        if mode == StoreAccessMode.DENIED:
                            continue
                        for op in _STORE_TEMPLATE_OPERATIONS:
                            if op in desired_ops and op.is_allowed_in_store_mode(mode):
                                if op == TenantOperation.MEDICATION_HISTORY_CONFIRM:
                                    require_valid_insurance_pharmacist(
                                        uow,
                                        parsed_tenant,
                                        target.id,
                                        now,
                                    )
                                if self._grant_permission_internal(
                                    uow,
                                    actor_id=actor_user_id,
                                    tenant_id=parsed_tenant,
                                    target_user=target,
                                    operation=op,
                                    target_scope=PermissionTargetScope.STORE,
                                    store_id=store_id,
                                    conditions=None,
                                    reason="job_title_default_apply",
                                    now=now,
                                ):
                                    granted_count += 1
                                    user_changed = True
                            elif self._revoke_permission_internal(
                                uow,
                                actor_id=actor_user_id,
                                tenant_id=parsed_tenant,
                                target_user_id=target.id,
                                operation=op,
                                store_id=store_id,
                                reason="job_title_default_apply",
                                now=now,
                            ):
                                revoked_count += 1
                                user_changed = True

                    self_op = TenantOperation.PERSONAL_SETTINGS_MANAGE
                    if self_op in desired_ops:
                        if self._grant_permission_internal(
                            uow,
                            actor_id=actor_user_id,
                            tenant_id=parsed_tenant,
                            target_user=target,
                            operation=self_op,
                            target_scope=PermissionTargetScope.SELF,
                            store_id=None,
                            conditions=None,
                            reason="job_title_default_apply",
                            now=now,
                        ):
                            granted_count += 1
                            user_changed = True
                    elif self._revoke_permission_internal(
                        uow,
                        actor_id=actor_user_id,
                        tenant_id=parsed_tenant,
                        target_user_id=target.id,
                        operation=self_op,
                        store_id=None,
                        reason="job_title_default_apply",
                        now=now,
                    ):
                        revoked_count += 1
                        user_changed = True

                    if user_changed:
                        updated_user_ids.append(target.id.value)

                uow.commit()
                return ApplyJobTitleDefaultsResult(
                    job_title_id=title.id.value,
                    updated_user_ids=tuple(updated_user_ids),
                    granted_count=granted_count,
                    revoked_count=revoked_count,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_job_titles(self, actor_id: str, tenant_id: str) -> tuple[JobTitleView, ...]:
        """法人の職種と既定権限テンプレート一覧を返す（初期未登録時は冪等作成）。"""
        return self._list_job_titles(actor_id, tenant_id, as_vendor=False)

    def create_job_title(
        self, actor_id: str, tenant_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView:
        """法人管理者が自法人の新規職種と既定権限を作成する。"""
        return self._create_job_title(actor_id, tenant_id, input_data, as_vendor=False)

    def update_job_title(
        self, actor_id: str, tenant_id: str, job_title_id: str, input_data: UpdateJobTitleInput
    ) -> JobTitleView:
        """職種名と既定権限を更新する（既存アカウントの保存済み権限は維持する）。"""
        return self._update_job_title(
            actor_id, tenant_id, job_title_id, input_data, as_vendor=False
        )

    def apply_job_title_defaults(
        self,
        actor_id: str,
        tenant_id: str,
        job_title_id: str,
        input_data: ApplyJobTitleDefaultsInput,
    ) -> ApplyJobTitleDefaultsResult:
        """職種の現在の既定権限を、指定または該当する既存アカウントへ明示的に反映する。"""
        return self._apply_job_title_defaults(
            actor_id, tenant_id, job_title_id, input_data, as_vendor=False
        )

    def list_vendor_job_titles(
        self, actor_id: str, corporation_id: str
    ) -> tuple[JobTitleView, ...]:
        """ベンダー向けに対象法人の職種と既定権限テンプレート一覧を返す。"""
        return self._list_job_titles(actor_id, corporation_id, as_vendor=True)

    def create_vendor_job_title(
        self, actor_id: str, corporation_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView:
        """ベンダーが対象法人の新規職種と既定権限を作成する。"""
        return self._create_job_title(actor_id, corporation_id, input_data, as_vendor=True)

    def update_vendor_job_title(
        self,
        actor_id: str,
        corporation_id: str,
        job_title_id: str,
        input_data: UpdateJobTitleInput,
    ) -> JobTitleView:
        """ベンダーが対象法人の職種名と既定権限を更新する。"""
        return self._update_job_title(
            actor_id, corporation_id, job_title_id, input_data, as_vendor=True
        )

    def apply_vendor_job_title_defaults(
        self,
        actor_id: str,
        corporation_id: str,
        job_title_id: str,
        input_data: ApplyJobTitleDefaultsInput,
    ) -> ApplyJobTitleDefaultsResult:
        """ベンダーが対象法人の職種既定権限を既存アカウントへ明示的に反映する。"""
        return self._apply_job_title_defaults(
            actor_id, corporation_id, job_title_id, input_data, as_vendor=True
        )

    def list_accounts_access(
        self, actor_id: str, tenant_id: str
    ) -> tuple[TenantAccountAccessView, ...]:
        """管理者権限に応じて自法人アカウント一覧と操作権限を返す。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_management_reader(ctx)

                users = uow.tenant_access.list_tenant_users(parsed_tenant)
                corp_id = CorporationId(parsed_tenant.value)
                staff_by_user = {s.user_id.value: s for s in uow.staff.list_for(corp_id)}
                roles = uow.role_assignments.list_active_for_users([u.id for u in users], now)
                corp_admin_ids = {
                    r.user_id.value
                    for r in roles
                    if r.role == RoleName.TENANT_ADMIN
                    and r.scope == AuthScope.tenant(parsed_tenant)
                }
                corp_viewer_ids = {
                    r.user_id.value
                    for r in roles
                    if r.role == RoleName.TENANT_VIEWER
                    and r.scope == AuthScope.tenant(parsed_tenant)
                }
                store_admins_by_user: dict[str, list[str]] = {}
                for grant in uow.tenant_access.list_active_store_admins_for_tenant(parsed_tenant):
                    store_admins_by_user.setdefault(grant.user_id.value, []).append(
                        grant.store_id.value
                    )
                job_titles_by_user = uow.tenant_access.list_account_job_titles(parsed_tenant)
                perms_by_user: dict[str, list[OperationPermission]] = {}
                for perm in uow.tenant_access.list_active_permissions_for_tenant(parsed_tenant):
                    perms_by_user.setdefault(perm.user_id.value, []).append(perm)

                visible_filter = (
                    None if (ctx.is_corp_admin or ctx.is_corp_viewer) else ctx.managed_store_ids
                )
                today = now.value.astimezone(JAPAN_TIME).date()
                return tuple(
                    _build_account_view(
                        user=user,
                        staff=staff_by_user.get(user.id.value),
                        is_corp_admin=user.id.value in corp_admin_ids,
                        is_corp_viewer=user.id.value in corp_viewer_ids,
                        managed_store_ids=store_admins_by_user.get(user.id.value, []),
                        store_names=store_names,
                        job_title=job_titles_by_user.get(user.id.value),
                        permissions=perms_by_user.get(user.id.value, []),
                        visible_store_filter=visible_filter,
                        assignment_categories_by_store=_staff_assignment_categories(
                            uow, staff_by_user.get(user.id.value), today
                        ),
                    )
                    for user in users
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _get_account_access(
        self, actor_id: str, tenant_id: str, target_user_id: str, *, as_vendor: bool
    ) -> TenantAccountAccessView:
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    visible_filter: frozenset[str] | None = None
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_management_reader(ctx)
                    visible_filter = (
                        None if (ctx.is_corp_admin or ctx.is_corp_viewer) else ctx.managed_store_ids
                    )
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=visible_filter,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _set_account_job_title(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        job_title_id: str | None,
        *,
        as_vendor: bool,
    ) -> TenantAccountAccessView:
        try:
            now = AwareDatetime(self._clock.now())
            parsed_job_title_id = JobTitleId.parse(job_title_id) if job_title_id else None
            with self._uow() as uow:
                if as_vendor:
                    actor, parsed_tenant = _resolve_vendor_actor(uow, actor_id, tenant_id, now)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    actor_user_id = actor.id
                else:
                    parsed_tenant = TenantId.parse(tenant_id)
                    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    _require_corp_admin(ctx)
                    actor_user_id = ctx.user.id
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if parsed_job_title_id is not None and (
                    uow.tenant_access.get_job_title(parsed_tenant, parsed_job_title_id) is None
                ):
                    raise ApplicationNotFoundError("指定された職種が見つかりません。")
                uow.tenant_access.set_account_job_title(
                    parsed_tenant, target.id, parsed_job_title_id, actor_user_id, now
                )
                uow.commit()
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=None,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_account_access(
        self, actor_id: str, tenant_id: str, target_user_id: str
    ) -> TenantAccountAccessView:
        """対象アカウントの現在の職種・管理者区分・操作権限を返す。"""
        return self._get_account_access(actor_id, tenant_id, target_user_id, as_vendor=False)

    def set_account_job_title(
        self, actor_id: str, tenant_id: str, target_user_id: str, job_title_id: str | None
    ) -> TenantAccountAccessView:
        """アカウントの職種紐付けを更新する（保存済み権限は変更しない）。"""
        return self._set_account_job_title(
            actor_id, tenant_id, target_user_id, job_title_id, as_vendor=False
        )

    def get_vendor_account_access(
        self, actor_id: str, corporation_id: str, target_user_id: str
    ) -> TenantAccountAccessView:
        """ベンダー向けに対象アカウントの職種・管理者区分・操作権限を返す。"""
        return self._get_account_access(actor_id, corporation_id, target_user_id, as_vendor=True)

    def set_vendor_account_job_title(
        self, actor_id: str, corporation_id: str, target_user_id: str, job_title_id: str | None
    ) -> TenantAccountAccessView:
        """ベンダーが対象アカウントの職種紐付けを更新する。"""
        return self._set_account_job_title(
            actor_id, corporation_id, target_user_id, job_title_id, as_vendor=True
        )

    def grant_store_admin(
        self, actor_id: str, tenant_id: str, target_user_id: str, store_id: str
    ) -> TenantAccountAccessView:
        """法人管理者が対象店舗の店舗管理者権限を付与し監査記録を残す。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_store_id = StoreId.parse(store_id)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_admin(ctx)
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if target.status != UserStatus.ACTIVE:
                    raise ApplicationConflictError(
                        "利用停止中のアカウントには店舗管理者権限を付与できません。"
                    )
                target_roles = uow.role_assignments.list_active_for_user(target.id, now)
                if any(
                    r.role == RoleName.TENANT_VIEWER and r.scope == AuthScope.tenant(parsed_tenant)
                    for r in target_roles
                ):
                    raise ApplicationValidationError(
                        "法人一般者（閲覧専用）には店舗管理者権限を付与できません。",
                        code="INVALID_PERMISSION_TARGET",
                    )
                if not uow.tenant_access.store_belongs_to_tenant(parsed_tenant, parsed_store_id):
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")
                _require_full_store_mode(uow, parsed_store_id)
                if (
                    uow.tenant_access.get_active_store_admin(
                        parsed_tenant, target.id, parsed_store_id
                    )
                    is None
                ):
                    grant = StoreAdminGrant(
                        id=StoreAdminGrantId(self._ids.new_id()),
                        tenant_id=parsed_tenant,
                        user_id=target.id,
                        store_id=parsed_store_id,
                        granted_by=ctx.user.id,
                        granted_at=now,
                    )
                    uow.tenant_access.add_store_admin(grant)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant,
                            actor_user_id=ctx.user.id,
                            target_user_id=target.id,
                            action=AuditAction.GRANT,
                            permission="store_admin",
                            target_scope=PermissionTargetScope.STORE,
                            store_id=parsed_store_id,
                            reason="manual_grant",
                            occurred_at=now,
                        )
                    )
                    uow.commit()
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=None,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def revoke_store_admin(
        self, actor_id: str, tenant_id: str, target_user_id: str, store_id: str
    ) -> TenantAccountAccessView:
        """法人管理者が対象店舗の店舗管理者権限（および同店舗設定変更権限）を取り消す。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_store_id = StoreId.parse(store_id)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_admin(ctx)
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if not uow.tenant_access.store_belongs_to_tenant(parsed_tenant, parsed_store_id):
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")
                existing = uow.tenant_access.get_active_store_admin(
                    parsed_tenant, target.id, parsed_store_id
                )
                if existing is not None:
                    revoked = existing.revoke(actor_id=ctx.user.id, at=now)
                    uow.tenant_access.save_store_admin(revoked)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant,
                            actor_user_id=ctx.user.id,
                            target_user_id=target.id,
                            action=AuditAction.REVOKE,
                            permission="store_admin",
                            target_scope=PermissionTargetScope.STORE,
                            store_id=parsed_store_id,
                            reason="manual_revoke",
                            occurred_at=now,
                        )
                    )
                    # 店舗管理者権限の取消に伴い、当該店舗の店舗設定変更権限も失効させる。
                    self._revoke_permission_internal(
                        uow,
                        actor_id=ctx.user.id,
                        tenant_id=parsed_tenant,
                        target_user_id=target.id,
                        operation=TenantOperation.STORE_SETTINGS_MANAGE,
                        store_id=parsed_store_id,
                        reason="store_admin_revoked",
                        now=now,
                    )
                    uow.commit()
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=None,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def set_corporation_role(
        self, actor_id: str, tenant_id: str, target_user_id: str, role: CorporationRoleLiteral
    ) -> TenantAccountAccessView:
        """法人管理者が対象アカウントの法人権限区分（法人管理者・法人一般者・なし）を更新する。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_admin(ctx)
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if role != "none" and not target.is_active_at(now):
                    raise ApplicationConflictError(
                        "利用停止中または有効期限切れのアカウントには法人権限を付与できません。"
                    )

                scope = AuthScope.tenant(parsed_tenant)
                active_roles = uow.role_assignments.list_active_for_user(target.id, now)
                admin_assignments = [
                    r for r in active_roles if r.role == RoleName.TENANT_ADMIN and r.scope == scope
                ]
                viewer_assignments = [
                    r for r in active_roles if r.role == RoleName.TENANT_VIEWER and r.scope == scope
                ]

                changed = False
                if role != "corporation_admin" and admin_assignments:
                    ensure_not_last_active_corporation_admin(
                        uow,
                        parsed_tenant,
                        target.id,
                        now,
                        message="最後の有効な法人管理者の権限は剥奪・降格できません。",
                    )
                    for assignment in admin_assignments:
                        assignment.revoke(now)
                        uow.role_assignments.save(assignment)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant,
                            actor_user_id=ctx.user.id,
                            target_user_id=target.id,
                            action=AuditAction.REVOKE,
                            permission="corporation_admin",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="corporation_role_update",
                            occurred_at=now,
                        )
                    )
                    changed = True

                if role != "corporation_viewer" and viewer_assignments:
                    for assignment in viewer_assignments:
                        assignment.revoke(now)
                        uow.role_assignments.save(assignment)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant,
                            actor_user_id=ctx.user.id,
                            target_user_id=target.id,
                            action=AuditAction.REVOKE,
                            permission="corporation_viewer",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="corporation_role_update",
                            occurred_at=now,
                        )
                    )
                    changed = True

                if role == "corporation_admin" and not admin_assignments:
                    uow.role_assignments.add(
                        RoleAssignment.grant_to_user(
                            assignment_id=RoleAssignmentId(self._ids.new_id()),
                            user=target,
                            role=RoleName.TENANT_ADMIN,
                            scope=scope,
                            valid_from=now,
                            valid_to=None,
                            granted_at=now,
                            granted_by=ctx.user.id,
                        )
                    )
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant,
                            actor_user_id=ctx.user.id,
                            target_user_id=target.id,
                            action=AuditAction.GRANT,
                            permission="corporation_admin",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="corporation_role_update",
                            occurred_at=now,
                        )
                    )
                    changed = True

                if role == "corporation_viewer":
                    if not viewer_assignments:
                        uow.role_assignments.add(
                            RoleAssignment.grant_to_user(
                                assignment_id=RoleAssignmentId(self._ids.new_id()),
                                user=target,
                                role=RoleName.TENANT_VIEWER,
                                scope=scope,
                                valid_from=now,
                                valid_to=None,
                                granted_at=now,
                                granted_by=ctx.user.id,
                            )
                        )
                        uow.tenant_access.add_audit_log(
                            PermissionAuditLog(
                                id=PermissionAuditLogId(self._ids.new_id()),
                                tenant_id=parsed_tenant,
                                actor_user_id=ctx.user.id,
                                target_user_id=target.id,
                                action=AuditAction.GRANT,
                                permission="corporation_viewer",
                                target_scope=PermissionTargetScope.CORPORATION,
                                store_id=None,
                                reason="corporation_role_update",
                                occurred_at=now,
                            )
                        )
                        changed = True
                    # 法人一般者（閲覧専用）へ変更時は店舗管理者・店舗設定変更権限を失効させる。
                    for revoked_grant in uow.tenant_access.revoke_all_store_admins_for_user(
                        parsed_tenant, target.id, ctx.user.id, now
                    ):
                        uow.tenant_access.add_audit_log(
                            PermissionAuditLog(
                                id=PermissionAuditLogId(self._ids.new_id()),
                                tenant_id=parsed_tenant,
                                actor_user_id=ctx.user.id,
                                target_user_id=target.id,
                                action=AuditAction.REVOKE,
                                permission="store_admin",
                                target_scope=PermissionTargetScope.STORE,
                                store_id=revoked_grant.store_id,
                                reason="corporation_viewer_assigned",
                                occurred_at=now,
                            )
                        )
                        changed = True
                    for perm in uow.tenant_access.list_active_permissions_for_user(
                        parsed_tenant, target.id
                    ):
                        if (
                            perm.operation == TenantOperation.STORE_SETTINGS_MANAGE
                            and perm.store_id is not None
                            and self._revoke_permission_internal(
                                uow,
                                actor_id=ctx.user.id,
                                tenant_id=parsed_tenant,
                                target_user_id=target.id,
                                operation=TenantOperation.STORE_SETTINGS_MANAGE,
                                store_id=perm.store_id,
                                reason="corporation_viewer_assigned",
                                now=now,
                            )
                        ):
                            changed = True

                if changed:
                    uow.commit()
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=None,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def grant_permission(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        spec: DirectPermissionSpec,
    ) -> TenantAccountAccessView:
        """許可された範囲内で個人アカウントへ直接操作権限を付与し監査記録を残す。"""
        try:
            now = AwareDatetime(self._clock.now())
            operation, target_scope, store_id, conditions, valid_from, valid_to = _parse_spec(spec)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_or_store_admin(ctx)
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if target.status != UserStatus.ACTIVE:
                    raise ApplicationConflictError(
                        "利用停止中のアカウントには操作権限を付与できません。"
                    )
                self._authorize_permission_mutation(
                    uow,
                    ctx,
                    target_user=target,
                    operation=operation,
                    store_id=store_id,
                    is_grant=True,
                    now=now,
                    valid_from=valid_from,
                )
                if self._grant_permission_internal(
                    uow,
                    actor_id=ctx.user.id,
                    tenant_id=parsed_tenant,
                    target_user=target,
                    operation=operation,
                    target_scope=target_scope,
                    store_id=store_id,
                    conditions=conditions,
                    reason="manual_grant",
                    now=now,
                    valid_from=valid_from,
                    valid_to=valid_to,
                ):
                    uow.commit()
                visible_filter = None if ctx.is_corp_admin else ctx.managed_store_ids
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=visible_filter,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def revoke_permission(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        spec: DirectPermissionSpec,
    ) -> TenantAccountAccessView:
        """許可された範囲内で個人アカウントの直接操作権限を取り消し監査記録を残す。"""
        try:
            now = AwareDatetime(self._clock.now())
            operation, _, store_id, _, _, _ = _parse_spec(spec)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_or_store_admin(ctx)
                target = _require_target_user(uow, parsed_tenant, target_user_id)
                self._authorize_permission_mutation(
                    uow,
                    ctx,
                    target_user=target,
                    operation=operation,
                    store_id=store_id,
                    is_grant=False,
                    now=now,
                )
                if self._revoke_permission_internal(
                    uow,
                    actor_id=ctx.user.id,
                    tenant_id=parsed_tenant,
                    target_user_id=target.id,
                    operation=operation,
                    store_id=store_id,
                    reason="manual_revoke",
                    now=now,
                ):
                    uow.commit()
                visible_filter = None if ctx.is_corp_admin else ctx.managed_store_ids
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=visible_filter,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def sync_account_permissions(
        self,
        actor_id: str,
        tenant_id: str,
        target_user_id: str,
        input_data: SyncAccountPermissionsInput,
    ) -> TenantAccountAccessView:
        """管理者確認後の操作権限セットを対象範囲に対して一括同期する。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_specs = [_parse_spec(item) for item in input_data.permissions]
            scope_store = (
                StoreId.parse(input_data.scope_store_id)
                if input_data.scope_store_id is not None
                else None
            )
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corp_or_store_admin(ctx)

                if scope_store is None:
                    _require_corp_admin(ctx)
                elif not ctx.is_corp_admin:
                    if scope_store.value not in ctx.managed_store_ids:
                        raise ApplicationAuthorizationError(
                            "管理対象外の店舗に対して操作権限を変更できません。",
                            code="INSUFFICIENT_PERMISSION_SCOPE",
                        )
                elif not uow.tenant_access.store_belongs_to_tenant(parsed_tenant, scope_store):
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")

                target = _require_target_user(uow, parsed_tenant, target_user_id)
                if target.status != UserStatus.ACTIVE:
                    raise ApplicationConflictError(
                        "利用停止中のアカウントには操作権限を保存できません。"
                    )

                current_perms = uow.tenant_access.list_active_permissions_for_user(
                    parsed_tenant, target.id
                )
                current_map: dict[tuple[TenantOperation, str | None], OperationPermission] = {}
                for perm in current_perms:
                    if scope_store is not None:
                        if perm.store_id != scope_store:
                            continue
                        if (
                            not ctx.is_corp_admin
                            and perm.operation == TenantOperation.STORE_SETTINGS_MANAGE
                        ):
                            continue
                    current_map[
                        (perm.operation, perm.store_id.value if perm.store_id else None)
                    ] = perm

                desired_map: dict[
                    tuple[TenantOperation, str | None],
                    tuple[
                        PermissionTargetScope,
                        StoreId | None,
                        dict[str, bool | str],
                        date | None,
                        date | None,
                    ],
                ] = {}
                for raw_spec, (
                    operation,
                    target_scope,
                    store_id,
                    conditions,
                    valid_from,
                    valid_to,
                ) in zip(input_data.permissions, parsed_specs, strict=True):
                    if scope_store is not None and (
                        target_scope != PermissionTargetScope.STORE or store_id != scope_store
                    ):
                        raise ApplicationAuthorizationError(
                            "指定店舗範囲外の権限は一括変更できません。",
                            code="INSUFFICIENT_PERMISSION_SCOPE",
                        )
                    key = (operation, store_id.value if store_id is not None else None)
                    existing_for_key = current_map.get(key)
                    if existing_for_key is not None:
                        effective_valid_from = (
                            valid_from if raw_spec.valid_from_set else existing_for_key.valid_from
                        )
                        effective_valid_to = (
                            valid_to if raw_spec.valid_to_set else existing_for_key.valid_to
                        )
                    else:
                        effective_valid_from = valid_from
                        effective_valid_to = valid_to
                    if (
                        effective_valid_from is not None
                        and effective_valid_to is not None
                        and effective_valid_from > effective_valid_to
                    ):
                        raise ApplicationValidationError(
                            "操作権限の有効開始日は有効終了日以前の日付を指定してください。"
                        )
                    self._authorize_permission_mutation(
                        uow,
                        ctx,
                        target_user=target,
                        operation=operation,
                        store_id=store_id,
                        is_grant=True,
                        now=now,
                        valid_from=effective_valid_from,
                    )
                    desired_map[key] = (
                        target_scope,
                        store_id,
                        conditions,
                        effective_valid_from,
                        effective_valid_to,
                    )

                changed = False
                for key, perm in current_map.items():
                    if key not in desired_map and self._revoke_permission_internal(
                        uow,
                        actor_id=ctx.user.id,
                        tenant_id=parsed_tenant,
                        target_user_id=target.id,
                        operation=perm.operation,
                        store_id=perm.store_id,
                        reason="admin_sync",
                        now=now,
                    ):
                        changed = True

                for key, (
                    target_scope,
                    store_id,
                    conditions,
                    valid_from,
                    valid_to,
                ) in desired_map.items():
                    operation, _ = key
                    existing_perm = current_map.get(key)
                    if existing_perm is None:
                        if self._grant_permission_internal(
                            uow,
                            actor_id=ctx.user.id,
                            tenant_id=parsed_tenant,
                            target_user=target,
                            operation=operation,
                            target_scope=target_scope,
                            store_id=store_id,
                            conditions=conditions,
                            reason="admin_sync",
                            now=now,
                            valid_from=valid_from,
                            valid_to=valid_to,
                        ):
                            changed = True
                        continue

                    desired_normalized = normalize_permission_conditions(operation, conditions)
                    if (
                        existing_perm.conditions != desired_normalized
                        or existing_perm.valid_from != valid_from
                        or existing_perm.valid_to != valid_to
                    ):
                        if self._revoke_permission_internal(
                            uow,
                            actor_id=ctx.user.id,
                            tenant_id=parsed_tenant,
                            target_user_id=target.id,
                            operation=operation,
                            store_id=store_id,
                            reason="admin_sync",
                            now=now,
                        ):
                            changed = True
                        if self._grant_permission_internal(
                            uow,
                            actor_id=ctx.user.id,
                            tenant_id=parsed_tenant,
                            target_user=target,
                            operation=operation,
                            target_scope=target_scope,
                            store_id=store_id,
                            conditions=conditions,
                            reason="admin_sync",
                            now=now,
                            valid_from=valid_from,
                            valid_to=valid_to,
                        ):
                            changed = True

                if changed:
                    uow.commit()
                visible_filter = None if ctx.is_corp_admin else ctx.managed_store_ids
                return self._assemble_single_account(
                    uow,
                    tenant_id=parsed_tenant,
                    target=target,
                    now=now,
                    store_names=store_names,
                    visible_store_filter=visible_filter,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_audit_logs(
        self, actor_id: str, tenant_id: str, query: ListPermissionAuditLogsQuery
    ) -> tuple[PermissionAuditLogView, ...]:
        """管理対象範囲内の権限変更監査記録を照会する。"""
        try:
            now = AwareDatetime(self._clock.now())
            target_uid = (
                UserId.parse(query.target_user_id) if query.target_user_id is not None else None
            )
            store_id = StoreId.parse(query.store_id) if query.store_id is not None else None
            limit = min(max(query.limit, 1), 500)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_management_reader(ctx)

                allowed_store_ids: tuple[StoreId, ...] | None = None
                if not (ctx.is_corp_admin or ctx.is_corp_viewer):
                    if store_id is not None and store_id.value not in ctx.managed_store_ids:
                        raise ApplicationAuthorizationError(
                            "管理対象外の店舗の監査記録は照会できません。",
                            code="INSUFFICIENT_PERMISSION_SCOPE",
                        )
                    allowed_store_ids = tuple(StoreId(sid) for sid in sorted(ctx.managed_store_ids))

                logs = uow.tenant_access.list_audit_logs(
                    parsed_tenant,
                    target_user_id=target_uid,
                    store_id=store_id,
                    allowed_store_ids=allowed_store_ids,
                    limit=limit,
                )
                return tuple(_to_audit_log_view(item) for item in logs)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_comprehensive_audit_logs(
        self, actor_id: str, tenant_id: str, query: ListComprehensiveAuditLogsQuery
    ) -> tuple[ComprehensiveAuditLogView, ...]:
        """自法人の包括的監査ログを照会する（法人管理者・法人一般者・情報セキュリティ責任者）。"""
        try:
            now = AwareDatetime(self._clock.now())
            op_type = (
                AuditOperationType(query.operation_type)
                if query.operation_type is not None
                else None
            )
            actor_filter = (
                UserId.parse(query.actor_user_id) if query.actor_user_id is not None else None
            )
            store_filter = StoreId.parse(query.store_id) if query.store_id is not None else None
            limit = min(max(query.limit, 1), 500)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                is_officer = uow.tenant_access.is_active_security_officer(
                    parsed_tenant, ctx.user.id, now
                )
                if not (ctx.is_corp_admin or ctx.is_corp_viewer or is_officer):
                    raise ApplicationAuthorizationError(
                        "包括的監査ログは法人管理者・法人一般者または情報セキュリティ責任者のみ照会できます。",
                        code="INSUFFICIENT_PERMISSION_SCOPE",
                    )
                users_by_id = {
                    u.id.value: u.display_name.value
                    for u in uow.tenant_access.list_tenant_users(parsed_tenant)
                }
                logs = uow.tenant_access.list_comprehensive_audit_logs(
                    parsed_tenant,
                    operation_type=op_type,
                    actor_user_id=actor_filter,
                    store_id=store_filter,
                    proxy_only=query.proxy_only,
                    only_anomalies=query.only_anomalies,
                    limit=limit,
                )
                return tuple(
                    _to_comprehensive_audit_log_view(item, users_by_id, store_names)
                    for item in logs
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_suspicious_access_report(
        self, actor_id: str, tenant_id: str
    ) -> SuspiciousAccessReportView:
        """不審アクセス検知ビューと定期レビュー履歴を取得する。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                is_officer = uow.tenant_access.is_active_security_officer(
                    parsed_tenant, ctx.user.id, now
                )
                if not (ctx.is_corp_admin or ctx.is_corp_viewer or is_officer):
                    raise ApplicationAuthorizationError(
                        "不審アクセス検知ビューは法人管理者・法人一般者または情報セキュリティ責任者のみ照会できます。",
                        code="INSUFFICIENT_PERMISSION_SCOPE",
                    )
                tenant_users = uow.tenant_access.list_tenant_users(parsed_tenant)
                users_by_id = {u.id.value: u for u in tenant_users}
                user_names = {u.id.value: u.display_name.value for u in tenant_users}
                recent_logs = uow.tenant_access.list_comprehensive_audit_logs(
                    parsed_tenant, limit=500
                )
                unconfirmed_proxies = uow.tenant_access.list_unconfirmed_proxy_drafts(parsed_tenant)
                reviews = uow.tenant_access.list_audit_review_records(parsed_tenant, limit=50)

                legacy_patient_ids = tuple(
                    log.patient_id
                    for log in recent_logs
                    if log.operation_type == AuditOperationType.READ
                    and log.patient_id is not None
                    and not (log.resource_id or "").startswith("pat_")
                )
                public_refs_by_patient_id = uow.tenant_access.get_patient_public_refs_by_ids(
                    parsed_tenant, legacy_patient_ids
                )

                items = _detect_suspicious_access(
                    recent_logs=recent_logs,
                    unconfirmed_proxies=unconfirmed_proxies,
                    users_by_id=users_by_id,
                    user_names=user_names,
                    store_names=store_names,
                    public_refs_by_patient_id=public_refs_by_patient_id,
                )
                summary = SuspiciousAccessSummaryView(
                    total_count=len(items),
                    off_hours_count=sum(
                        1 for item in items if item.anomaly_type == "off_hours_access"
                    ),
                    inactive_account_count=sum(
                        1 for item in items if item.anomaly_type == "inactive_account_access"
                    ),
                    unconfirmed_proxy_draft_count=sum(
                        1 for item in items if item.anomaly_type == "unconfirmed_proxy_draft"
                    ),
                    bulk_patient_read_count=sum(
                        1 for item in items if item.anomaly_type == "bulk_patient_read"
                    ),
                    repeated_denied_count=sum(
                        1 for item in items if item.anomaly_type == "repeated_denied_access"
                    ),
                )
                review_views = tuple(
                    AuditReviewRecordView(
                        id=rec.id.value,
                        reviewer_user_id=rec.reviewer_user_id.value,
                        reviewer_display_name=user_names.get(rec.reviewer_user_id.value),
                        period_from=rec.period_from,
                        period_to=rec.period_to,
                        summary_note=rec.summary_note,
                        reviewed_at=rec.reviewed_at.value,
                    )
                    for rec in reviews
                )
                return SuspiciousAccessReportView(
                    summary=summary,
                    items=items,
                    reviews=review_views,
                    can_record_review=ctx.is_corp_admin or is_officer,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def create_audit_review(
        self, actor_id: str, tenant_id: str, input_data: CreateAuditReviewInput
    ) -> AuditReviewRecordView:
        """不審アクセス定期レビュー記録を登録する（法人管理者または情報セキュリティ責任者のみ）。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                is_officer = uow.tenant_access.is_active_security_officer(
                    parsed_tenant, ctx.user.id, now
                )
                if not (ctx.is_corp_admin or is_officer):
                    raise ApplicationAuthorizationError(
                        "定期レビュー記録の登録は法人管理者または情報セキュリティ責任者のみ実行できます。",
                        code="INSUFFICIENT_PERMISSION_SCOPE",
                    )
                record = AuditReviewRecord(
                    id=AuditReviewRecordId(self._ids.new_id()),
                    tenant_id=parsed_tenant,
                    reviewer_user_id=ctx.user.id,
                    period_from=input_data.period_from,
                    period_to=input_data.period_to,
                    summary_note=input_data.summary_note,
                    reviewed_at=now,
                )
                uow.tenant_access.add_audit_review_record(record)
                uow.commit()
                return AuditReviewRecordView(
                    id=record.id.value,
                    reviewer_user_id=record.reviewer_user_id.value,
                    reviewer_display_name=ctx.user.display_name.value,
                    period_from=record.period_from,
                    period_to=record.period_to,
                    summary_note=record.summary_note,
                    reviewed_at=record.reviewed_at.value,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def request_delegated_support_session(
        self, actor_id: str, tenant_id: str, input_data: CreateDelegatedSupportSessionInput
    ) -> DelegatedSupportSessionView:
        """法人管理者が保守代行セッションの発行要求を作成する（承認待ち状態）。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corporation_admin(ctx)
                vendor_uid = UserId.parse(input_data.vendor_user_id)
                vendor = uow.users.get_by_id(vendor_uid)
                if (
                    vendor is None
                    or vendor.affiliation != AuthScope.vendor()
                    or not vendor.is_active_at(now)
                ):
                    raise ApplicationValidationError(
                        "保守代行者には有効なベンダーユーザーを指定してください。",
                        code="INVALID_DELEGATED_SUPPORT_USER",
                    )
                operations = _parse_delegated_operations(input_data.allowed_operations)
                store_id = (
                    StoreId.parse(input_data.store_id) if input_data.store_id is not None else None
                )
                if store_id is not None and not uow.tenant_access.store_belongs_to_tenant(
                    parsed_tenant, store_id
                ):
                    raise ApplicationValidationError(
                        "対象店舗は自法人に所属している必要があります。",
                        code="INVALID_DELEGATED_SUPPORT_SCOPE",
                    )
                valid_from = AwareDatetime(input_data.valid_from)
                valid_to = AwareDatetime(input_data.valid_to)
                if valid_to.value <= now.value:
                    raise ApplicationValidationError(
                        "保守代行セッションの有効期限は現在時刻より後に設定してください。",
                        code="INVALID_DELEGATED_SUPPORT_PERIOD",
                    )
                for existing in uow.tenant_access.list_delegated_support_sessions(
                    parsed_tenant, limit=100
                ):
                    if existing.vendor_user_id == vendor_uid and existing.status in (
                        DelegatedSupportStatus.REQUESTED,
                        DelegatedSupportStatus.APPROVED,
                        DelegatedSupportStatus.ACTIVE,
                    ):
                        raise ApplicationConflictError(
                            "この保守代行者には未完了の保守代行セッションが既にあります。",
                            code="DELEGATED_SUPPORT_SESSION_CONFLICT",
                        )
                session = DelegatedSupportSession.request(
                    session_id=DelegatedSupportSessionId(self._ids.new_id()),
                    tenant_id=parsed_tenant,
                    vendor_user_id=vendor_uid,
                    requested_by=ctx.user.id,
                    reason=input_data.reason,
                    allowed_operations=operations,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    requested_at=now,
                    store_id=store_id,
                )
                uow.tenant_access.add_delegated_support_session(session)
                self._record_delegated_support_audit(
                    uow,
                    session=session,
                    actor_id=ctx.user.id,
                    action="request",
                    outcome=AuditOutcome.SUCCESS,
                    now=now,
                )
                uow.commit()
                vendor_names = {
                    uid.value: user.display_name.value
                    for uid, user in uow.users.list_by_ids([vendor_uid]).items()
                }
                return _to_delegated_support_session_view(session, vendor_names, store_names)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_delegated_support_sessions(
        self, actor_id: str, tenant_id: str, query: ListDelegatedSupportSessionsQuery
    ) -> tuple[DelegatedSupportSessionView, ...]:
        """自法人の保守代行セッション一覧を照会する（法人管理者・法人一般者・情報セキュリティ責任者）。"""
        try:
            now = AwareDatetime(self._clock.now())
            status = DelegatedSupportStatus(query.status) if query.status is not None else None
            limit = min(max(query.limit, 1), 500)
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                is_officer = uow.tenant_access.is_active_security_officer(
                    parsed_tenant, ctx.user.id, now
                )
                if not (ctx.is_corp_admin or ctx.is_corp_viewer or is_officer):
                    raise ApplicationAuthorizationError(
                        "保守代行セッション一覧は法人管理者・法人一般者または情報セキュリティ責任者のみ照会できます。",
                        code="INSUFFICIENT_PERMISSION_SCOPE",
                    )
                sessions = uow.tenant_access.list_delegated_support_sessions(
                    parsed_tenant, status=status, limit=limit
                )
                vendor_ids = list({session.vendor_user_id for session in sessions})
                vendor_names = (
                    {
                        uid.value: user.display_name.value
                        for uid, user in uow.users.list_by_ids(vendor_ids).items()
                    }
                    if vendor_ids
                    else {}
                )
                return tuple(
                    _to_delegated_support_session_view(session, vendor_names, store_names)
                    for session in sessions
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_own_delegated_support_sessions(
        self, actor_id: str, corporation_id: str
    ) -> tuple[DelegatedSupportSessionView, ...]:
        """ベンダーユーザーが対象法人の自身の保守代行セッション一覧を照会する。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                actor, parsed_tenant = _resolve_vendor_actor(uow, actor_id, corporation_id, now)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                sessions = uow.tenant_access.list_delegated_support_sessions(
                    parsed_tenant, vendor_user_id=actor.id, limit=100
                )
                vendor_names = {actor.id.value: actor.display_name.value}
                return tuple(
                    _to_delegated_support_session_view(session, vendor_names, store_names)
                    for session in sessions
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _load_delegated_support_session(
        self,
        uow: TenantAccessUnitOfWork,
        tenant_id: TenantId,
        session_id: str,
    ) -> DelegatedSupportSession:
        session = uow.tenant_access.get_delegated_support_session(
            tenant_id, DelegatedSupportSessionId.parse(session_id)
        )
        if session is None:
            raise ApplicationNotFoundError("対象の保守代行セッションが見つかりません。")
        return session

    def _record_delegated_support_audit(
        self,
        uow: TenantAccessUnitOfWork,
        *,
        session: DelegatedSupportSession,
        actor_id: UserId,
        action: str,
        outcome: AuditOutcome,
        now: AwareDatetime,
        operation: DelegatedSupportOperation | None = None,
        store_id: StoreId | None = None,
    ) -> None:
        """保守代行セッションのライフサイクル・利用判定を包括的監査ログへ記録する。"""
        after_summary: dict[str, object] = {
            "delegated_support_session_id": session.id.value,
            "action": action,
            "status": session.status.value,
            "vendor_user_id": session.vendor_user_id.value,
            "reason": session.reason,
            "allowed_operations": [op.value for op in session.allowed_operations],
            "valid_from": session.valid_from.value.isoformat(),
            "valid_to": session.valid_to.value.isoformat(),
        }
        effective_store = store_id if operation is not None else session.store_id
        uow.tenant_access.add_comprehensive_audit_log(
            AuditLog(
                id=AuditLogId(self._ids.new_id()),
                tenant_id=session.tenant_id,
                actor_user_id=actor_id,
                operation_type=AuditOperationType.MAINTENANCE,
                resource_type="delegated_support_session",
                resource_id=session.id.value,
                store_id=effective_store,
                outcome=outcome,
                after_summary=after_summary,
                anomaly_flags=(
                    (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else ()
                ),
                occurred_at=now,
            )
        )

    def _transition_delegated_support_session(
        self,
        *,
        actor_id: str,
        tenant_id: str,
        session_id: str,
        action: str,
    ) -> DelegatedSupportSessionView:
        """法人管理者による保守代行セッションの状態遷移（承認・開始・終了・取消）を実行する。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                _require_corporation_admin(ctx)
                session = self._load_delegated_support_session(uow, parsed_tenant, session_id)
                if action == "approve":
                    session.approve(approver_id=ctx.user.id, at=now)
                elif action == "start":
                    session.start(at=now)
                elif action == "end":
                    session.end(actor_id=ctx.user.id, at=now)
                elif action == "revoke":
                    session.revoke(actor_id=ctx.user.id, at=now)
                else:
                    raise ApplicationValidationError(
                        "不明な保守代行セッション操作です。",
                        code="INVALID_DELEGATED_SUPPORT_STATE",
                    )
                uow.tenant_access.save_delegated_support_session(session)
                self._record_delegated_support_audit(
                    uow,
                    session=session,
                    actor_id=ctx.user.id,
                    action=action,
                    outcome=AuditOutcome.SUCCESS,
                    now=now,
                )
                uow.commit()
                vendor_names = {
                    uid.value: user.display_name.value
                    for uid, user in uow.users.list_by_ids([session.vendor_user_id]).items()
                }
                return _to_delegated_support_session_view(session, vendor_names, store_names)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def approve_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView:
        """法人管理者が保守代行セッションの発行要求を承認する。"""
        return self._transition_delegated_support_session(
            actor_id=actor_id,
            tenant_id=tenant_id,
            session_id=session_id,
            action="approve",
        )

    def start_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView:
        """法人管理者が承認済みの保守代行セッションを開始する。"""
        return self._transition_delegated_support_session(
            actor_id=actor_id,
            tenant_id=tenant_id,
            session_id=session_id,
            action="start",
        )

    def end_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView:
        """法人管理者が実行中の保守代行セッションを終了する。"""
        return self._transition_delegated_support_session(
            actor_id=actor_id,
            tenant_id=tenant_id,
            session_id=session_id,
            action="end",
        )

    def revoke_delegated_support_session(
        self, actor_id: str, tenant_id: str, session_id: str
    ) -> DelegatedSupportSessionView:
        """法人管理者が保守代行セッションを取り消す。"""
        return self._transition_delegated_support_session(
            actor_id=actor_id,
            tenant_id=tenant_id,
            session_id=session_id,
            action="revoke",
        )

    def authorize_delegated_support_use(
        self,
        actor_id: str,
        tenant_id: str,
        session_id: str,
        input_data: AuthorizeDelegatedSupportUseInput,
    ) -> DelegatedSupportAuthorizationView:
        """保守代行セッションを利用した操作実行の可否を検証し、結果を監査記録する。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                try:
                    operation = DelegatedSupportOperation(input_data.operation)
                except ValueError as exc:
                    raise ApplicationValidationError(
                        "保守代行で許可できる操作は read・search・maintenance のみです。",
                        code="INVALID_DELEGATED_SUPPORT_OPERATION",
                    ) from exc
                store_id = (
                    StoreId.parse(input_data.store_id) if input_data.store_id is not None else None
                )
                actor_uid = UserId.parse(actor_id)
                session = self._load_delegated_support_session(uow, parsed_tenant, session_id)
                actor = uow.users.get_by_id(actor_uid)
                is_vendor_owner = actor_uid == session.vendor_user_id
                if not is_vendor_owner:
                    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                    if not ctx.is_corp_admin:
                        raise ApplicationAuthorizationError(
                            "この保守代行セッションの利用可否は法人管理者または対象の保守代行者のみ確認できます。",
                            code="INSUFFICIENT_PERMISSION_SCOPE",
                        )
                elif actor is None or not actor.is_active_at(now):
                    raise ApplicationAuthorizationError(
                        "有効な保守代行者アカウントが必要です。",
                        code="INSUFFICIENT_PERMISSION_SCOPE",
                    )
                if store_id is not None and not uow.tenant_access.store_belongs_to_tenant(
                    parsed_tenant, store_id
                ):
                    raise ApplicationValidationError(
                        "対象店舗は自法人に所属している必要があります。",
                        code="INVALID_DELEGATED_SUPPORT_SCOPE",
                    )
                try:
                    # 保守代行者本人による利用は本人性も検証し、法人管理者による確認は
                    # セッションの利用可能性（対象範囲・期限・許可操作）の検証に限定する。
                    session.authorize_use(
                        vendor_user_id=actor_uid if is_vendor_owner else session.vendor_user_id,
                        tenant_id=parsed_tenant,
                        operation=operation,
                        store_id=store_id,
                        now=now,
                    )
                except DomainError as exc:
                    self._record_delegated_support_audit(
                        uow,
                        session=session,
                        actor_id=actor_uid,
                        action="authorize_denied",
                        outcome=AuditOutcome.DENIED,
                        now=now,
                        operation=operation,
                        store_id=store_id,
                    )
                    uow.commit()
                    raise from_domain_error(exc) from exc
                self._record_delegated_support_audit(
                    uow,
                    session=session,
                    actor_id=actor_uid,
                    action="authorize",
                    outcome=AuditOutcome.SUCCESS,
                    now=now,
                    operation=operation,
                    store_id=store_id,
                )
                uow.commit()
                return DelegatedSupportAuthorizationView(
                    session_id=session.id.value,
                    allowed=True,
                    status=cast(DelegatedSupportStatusLiteral, session.status.value),
                    valid_from=session.valid_from.value,
                    valid_to=session.valid_to.value,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_store_closed_view_option(self, store_id: str) -> StoreClosedViewOptionView:
        """店舗の閉店・休止店舗閲覧オプション設定を取得する（ベンダー向け）。"""
        try:
            parsed_store_id = StoreId.parse(store_id)
            with self._uow() as uow:
                record = uow.tenant_access.get_store_access_record(parsed_store_id)
                if record is None:
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")
                return _to_closed_view_option_view(record)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def set_store_closed_view_option(
        self, actor_id: str, store_id: str, *, enabled: bool
    ) -> StoreClosedViewOptionView:
        """店舗の閉店・休止店舗閲覧オプションを更新する（ベンダー向け）。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_actor = UserId.parse(actor_id)
            parsed_store_id = StoreId.parse(store_id)
            with self._uow() as uow:
                record = uow.tenant_access.get_store_access_record(parsed_store_id)
                if record is None:
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")
                if enabled and record.business_status == StoreBusinessState.PREPARATION_CANCELLED:
                    raise ApplicationValidationError(
                        "準備中止の店舗には閲覧オプションを設定できません。",
                        code="INVALID_STORE_OPTION",
                    )
                uow.tenant_access.upsert_closed_view_option(
                    parsed_store_id,
                    enabled=enabled,
                    updated_by=parsed_actor,
                    updated_at=now,
                )
                uow.commit()
                updated = uow.tenant_access.get_store_access_record(parsed_store_id)
                assert updated is not None
                return _to_closed_view_option_view(updated)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_accessible_stores(self, actor_id: str, tenant_id: str) -> TenantStoresLandingView:
        """ログイン直後遷移および店舗一覧向けに、ロール・営業状態・閲覧オプションで絞った店舗一覧を返す。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                parsed_tenant = TenantId.parse(tenant_id)
                records = uow.tenant_access.list_tenant_stores(parsed_tenant)
                store_names = {rec.store_id.value: rec.name for rec in records}
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                user_perms = uow.tenant_access.list_active_permissions_for_user(
                    parsed_tenant, ctx.user.id
                )
                perms_by_store: dict[str, list[TenantOperation]] = {}
                for perm in user_perms:
                    if (
                        perm.is_active_at(now)
                        and perm.target_scope == PermissionTargetScope.STORE
                        and perm.store_id is not None
                    ):
                        perms_by_store.setdefault(perm.store_id.value, []).append(perm.operation)

                accessible: list[AccessibleStoreView] = []
                for rec in records:
                    mode = _store_access_mode(rec)
                    if mode == StoreAccessMode.DENIED:
                        continue
                    sid = rec.store_id.value
                    is_store_admin = sid in ctx.managed_store_ids
                    raw_ops = perms_by_store.get(sid, [])
                    effective_ops = tuple(
                        cast(TenantOperationLiteral, op.value)
                        for op in raw_ops
                        if op.is_allowed_in_store_mode(mode)
                    )
                    if not (ctx.is_corp_admin or ctx.is_corp_viewer):
                        if mode == StoreAccessMode.READ_ONLY:
                            if TenantOperation.MEDICATION_HISTORY_READ.value not in effective_ops:
                                continue
                        elif not is_store_admin and not effective_ops:
                            continue

                    store_access_mode = StoreAccessMode.READ_ONLY if ctx.is_corp_viewer else mode
                    accessible.append(
                        AccessibleStoreView(
                            id=sid,
                            name=rec.name,
                            brand_name=rec.brand_name,
                            business_status=cast(
                                StoreBusinessStatusLiteral, rec.business_status.value
                            ),
                            closed_store_view_enabled=rec.closed_store_view_enabled,
                            access_mode=cast(
                                AccessibleStoreAccessModeLiteral, store_access_mode.value
                            ),
                            is_store_admin=is_store_admin,
                            permissions=effective_ops,
                        )
                    )

                stores_tuple = tuple(accessible)
                if ctx.is_corp_admin or ctx.is_corp_viewer:
                    recommended_route = "/tenant"
                    empty_kind: LandingEmptyStateKind = (
                        "corporation_admin_empty" if not stores_tuple else "none"
                    )
                elif not stores_tuple:
                    recommended_route = "/tenant"
                    empty_kind = "store_user_no_stores"
                else:
                    last_store_id = uow.tenant_access.get_last_store_visit(
                        parsed_tenant, ctx.user.id
                    )
                    available_ids = {store.id for store in stores_tuple}
                    if last_store_id in available_ids:
                        recommended_route = f"/tenant/stores/{last_store_id}"
                    elif len(stores_tuple) == 1:
                        recommended_route = f"/tenant/stores/{stores_tuple[0].id}"
                    else:
                        recommended_route = "/tenant"
                    empty_kind = "none"

                return TenantStoresLandingView(
                    admin_tier=cast(AdminTierLiteral, ctx.admin_tier.value),
                    is_corporation_admin=ctx.is_corp_admin,
                    is_corporation_viewer=ctx.is_corp_viewer,
                    stores=stores_tuple,
                    recommended_route=recommended_route,
                    empty_state_kind=empty_kind,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_accessible_store(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> TenantStoreDetailView:
        """対象店舗へのアクセス可否をサーバーで検証し、許可時のみ店舗詳細を返す。"""
        return self._visit_accessible_store(actor_id, tenant_id, store_id, record_visit=False)

    def record_store_visit(self, actor_id: str, tenant_id: str, store_id: str) -> None:
        """対象アカウントの店舗訪問を、現在の閲覧権限を確認して保存する。"""
        self._visit_accessible_store(actor_id, tenant_id, store_id, record_visit=True)

    def _visit_accessible_store(
        self, actor_id: str, tenant_id: str, store_id: str, *, record_visit: bool
    ) -> TenantStoreDetailView:
        try:
            now = AwareDatetime(self._clock.now())
            parsed_tenant = TenantId.parse(tenant_id)
            parsed_store_id = StoreId.parse(store_id)
            with self._uow() as uow:
                store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                record = uow.tenant_access.get_store_access_record(parsed_store_id)
                if record is None or record.tenant_id != parsed_tenant:
                    raise ApplicationAuthorizationError(
                        "指定された店舗にアクセスする権限がありません。",
                        code="STORE_ACCESS_DENIED",
                    )
                mode = _store_access_mode(record)
                if mode == StoreAccessMode.DENIED:
                    raise ApplicationAuthorizationError(
                        "指定された店舗にアクセスする権限がありません。",
                        code="STORE_ACCESS_DENIED",
                    )
                user_perms = uow.tenant_access.list_active_permissions_for_user(
                    parsed_tenant, ctx.user.id
                )
                raw_ops = [
                    perm.operation
                    for perm in user_perms
                    if perm.is_active_at(now)
                    and perm.target_scope == PermissionTargetScope.STORE
                    and perm.store_id == parsed_store_id
                ]
                effective_ops = tuple(
                    cast(TenantOperationLiteral, op.value)
                    for op in raw_ops
                    if op.is_allowed_in_store_mode(mode)
                )
                is_store_admin = parsed_store_id.value in ctx.managed_store_ids
                if not (ctx.is_corp_admin or ctx.is_corp_viewer):
                    if mode == StoreAccessMode.READ_ONLY:
                        if TenantOperation.MEDICATION_HISTORY_READ.value not in effective_ops:
                            raise ApplicationAuthorizationError(
                                "指定された店舗にアクセスする権限がありません。",
                                code="STORE_ACCESS_DENIED",
                            )
                    elif not is_store_admin and not effective_ops:
                        raise ApplicationAuthorizationError(
                            "指定された店舗にアクセスする権限がありません。",
                            code="STORE_ACCESS_DENIED",
                        )

                    if record_visit:
                        uow.tenant_access.save_last_store_visit(
                            parsed_tenant, ctx.user.id, parsed_store_id
                        )
                        uow.commit()

                detail_access_mode = StoreAccessMode.READ_ONLY if ctx.is_corp_viewer else mode
                return TenantStoreDetailView(
                    id=record.store_id.value,
                    name=record.name,
                    brand_name=record.brand_name,
                    business_status=cast(StoreBusinessStatusLiteral, record.business_status.value),
                    closed_store_view_enabled=record.closed_store_view_enabled,
                    access_mode=cast(AccessibleStoreAccessModeLiteral, detail_access_mode.value),
                    can_edit=(mode == StoreAccessMode.FULL and not ctx.is_corp_viewer),
                    is_corporation_admin=ctx.is_corp_admin,
                    is_corporation_viewer=ctx.is_corp_viewer,
                    is_store_admin=is_store_admin,
                    permissions=effective_ops,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    @staticmethod
    def _to_vendor_default_job_title_view(row: dict[str, object]) -> JobTitleView:
        raw_ops = row.get("default_operations")
        ops = (
            tuple(cast(JobTitleDefaultOperationLiteral, str(op)) for op in raw_ops)
            if isinstance(raw_ops, list)
            else ()
        )
        raw_key = row.get("system_key")
        system_key = (
            cast(
                Literal["pharmacist", "clerk", "dietitian", "dispensing_assistant"],
                str(raw_key),
            )
            if raw_key is not None
            else None
        )
        return JobTitleView(
            id=str(row["id"]),
            name=str(row["name"]),
            system_key=system_key,
            default_operations=ops,
            created_at=datetime.fromisoformat(str(row["created_at"])),
            updated_at=datetime.fromisoformat(str(row["updated_at"])),
        )

    def list_vendor_default_job_titles(self, actor_id: str) -> tuple[JobTitleView, ...]:
        """ベンダー管理のデフォルト職種・既定権限一覧を返す。"""
        try:
            with self._uow() as uow:
                rows = uow.tenant_access.list_vendor_default_job_titles()
                if not rows:
                    now = AwareDatetime(self._clock.now())
                    for system_key, name, default_operations in INITIAL_JOB_TITLE_TEMPLATES:
                        uow.tenant_access.insert_vendor_default_job_title(
                            default_job_title_id=self._ids.new_id(),
                            name=name,
                            system_key=system_key,
                            default_operations=[op.value for op in default_operations],
                            now=now,
                        )
                    uow.commit()
                    rows = uow.tenant_access.list_vendor_default_job_titles()
                return tuple(self._to_vendor_default_job_title_view(row) for row in rows)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def create_vendor_default_job_title(
        self, actor_id: str, input_data: CreateJobTitleInput
    ) -> JobTitleView:
        """ベンダー管理のデフォルト職種・既定権限を作成する。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_name = JobTitleName.parse(input_data.name)
            parsed_ops = [
                TenantOperation(op).value for op in dict.fromkeys(input_data.default_operations)
            ]
            new_id = self._ids.new_id()
            with self._uow() as uow:
                uow.tenant_access.insert_vendor_default_job_title(
                    default_job_title_id=new_id,
                    name=parsed_name.value,
                    system_key=None,
                    default_operations=parsed_ops,
                    now=now,
                )
                created = uow.tenant_access.get_vendor_default_job_title(new_id)
                uow.commit()
                if created is None:
                    raise ApplicationNotFoundError(
                        "デフォルト職種が見つかりません。",
                        code="JOB_TITLE_NOT_FOUND",
                    )
                return self._to_vendor_default_job_title_view(created)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def update_vendor_default_job_title(
        self, actor_id: str, default_job_title_id: str, input_data: UpdateJobTitleInput
    ) -> JobTitleView:
        """ベンダー管理のデフォルト職種・既定権限を更新する。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_name = JobTitleName.parse(input_data.name)
            parsed_ops = [
                TenantOperation(op).value for op in dict.fromkeys(input_data.default_operations)
            ]
            with self._uow() as uow:
                existing = uow.tenant_access.get_vendor_default_job_title(default_job_title_id)
                if existing is None:
                    raise ApplicationNotFoundError(
                        "デフォルト職種が見つかりません。",
                        code="JOB_TITLE_NOT_FOUND",
                    )
                uow.tenant_access.update_vendor_default_job_title(
                    default_job_title_id=default_job_title_id,
                    name=parsed_name.value,
                    default_operations=parsed_ops,
                    now=now,
                )
                updated = uow.tenant_access.get_vendor_default_job_title(default_job_title_id)
                uow.commit()
                if updated is None:
                    raise ApplicationNotFoundError(
                        "デフォルト職種が見つかりません。",
                        code="JOB_TITLE_NOT_FOUND",
                    )
                return self._to_vendor_default_job_title_view(updated)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def delete_vendor_default_job_title(self, actor_id: str, default_job_title_id: str) -> None:
        """ベンダー管理のデフォルト職種・既定権限を削除する。"""
        try:
            with self._uow() as uow:
                existing = uow.tenant_access.get_vendor_default_job_title(default_job_title_id)
                if existing is None:
                    raise ApplicationNotFoundError(
                        "デフォルト職種が見つかりません。",
                        code="JOB_TITLE_NOT_FOUND",
                    )
                uow.tenant_access.delete_vendor_default_job_title(default_job_title_id)
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc


_BULK_PATIENT_READ_THRESHOLD = 20
_REPEATED_DENIED_THRESHOLD = 3
_DETECTION_WINDOW = timedelta(hours=1)


def _bulk_read_patient_key(
    log: AuditLog, public_refs_by_patient_id: Mapping[str, str] | None = None
) -> str | None:
    """大量患者閲覧の集計キー。両経路・新旧ログとも公開参照キーを優先し二重計上を防ぐ。

    患者詳細は内部IDを監査に残さない（patient_id=None）ため、患者詳細と既存
    patient_history の双方で公開参照キーを同一の集計キーとして使う。
    デプロイ前の旧 patient_history ログ（resource_id が内部ID）は、対応表があれば
    公開参照キーへ変換して新旧ログの二重計上を防ぐ。
    """
    mapping = public_refs_by_patient_id or {}
    if log.resource_type == "patient_detail" and log.resource_id:
        return log.resource_id
    if log.resource_type == "patient_history":
        if log.resource_id and log.resource_id.startswith("pat_"):
            return log.resource_id
        if log.patient_id is not None:
            return mapping.get(log.patient_id, log.resource_id or log.patient_id)
        return log.resource_id or None
    if log.patient_id is not None:
        return mapping.get(log.patient_id, log.patient_id)
    return None


def _to_comprehensive_audit_log_view(
    item: AuditLog,
    user_names: Mapping[str, str],
    store_names: Mapping[str, str],
) -> ComprehensiveAuditLogView:
    store_id_val = item.store_id.value if item.store_id else None
    behalf_val = item.on_behalf_of_user_id.value if item.on_behalf_of_user_id else None
    return ComprehensiveAuditLogView(
        id=item.id.value,
        actor_user_id=item.actor_user_id.value,
        actor_display_name=user_names.get(item.actor_user_id.value),
        on_behalf_of_user_id=behalf_val,
        on_behalf_of_display_name=user_names.get(behalf_val) if behalf_val else None,
        operation_type=cast(AuditOperationTypeLiteral, item.operation_type.value),
        resource_type=item.resource_type,
        resource_id=item.resource_id,
        store_id=store_id_val,
        store_name=store_names.get(store_id_val) if store_id_val else None,
        patient_id=item.patient_id,
        outcome=cast(AuditOutcomeLiteral, item.outcome.value),
        before_summary=dict(item.before_summary) if item.before_summary is not None else None,
        after_summary=dict(item.after_summary) if item.after_summary is not None else None,
        anomaly_flags=tuple(
            cast(AuditAnomalyTypeLiteral, flag.value) for flag in item.anomaly_flags
        ),
        occurred_at=item.occurred_at.value,
    )


def _detect_suspicious_access(
    *,
    recent_logs: Sequence[AuditLog],
    unconfirmed_proxies: Sequence[UnconfirmedProxyDraftRecord],
    users_by_id: Mapping[str, User],
    user_names: Mapping[str, str],
    store_names: Mapping[str, str],
    public_refs_by_patient_id: Mapping[str, str] | None = None,
) -> tuple[SuspiciousAccessItemView, ...]:
    """直近の包括的監査ログと未確定代行下書きから不審アクセス項目を抽出する。"""
    detected: list[SuspiciousAccessItemView] = []

    # 1. 未承認放置の代行入力下書きを検知する。
    for proxy in unconfirmed_proxies:
        detected.append(
            SuspiciousAccessItemView(
                anomaly_type="unconfirmed_proxy_draft",
                severity="high",
                actor_user_id=proxy.author_user_id.value,
                actor_display_name=user_names.get(proxy.author_user_id.value),
                on_behalf_of_user_id=proxy.on_behalf_of_user_id.value,
                on_behalf_of_display_name=user_names.get(proxy.on_behalf_of_user_id.value),
                store_id=proxy.store_id.value,
                store_name=store_names.get(proxy.store_id.value),
                resource_id=proxy.event_id,
                detail=(
                    f"代行入力された薬歴下書き（患者ID: {proxy.patient_id}）が"
                    "未確定のまま残っています。"
                ),
                occurred_at=proxy.created_at.value,
            )
        )

    # 2. ログ単位の異常（営業時間外・退職者/無効化 ID アクセス）を検知する。
    reads_by_actor: dict[str, list[AuditLog]] = {}
    denied_by_actor: dict[str, list[AuditLog]] = {}

    for log in recent_logs:
        actor_id = log.actor_user_id.value
        store_id_val = log.store_id.value if log.store_id else None
        behalf_val = log.on_behalf_of_user_id.value if log.on_behalf_of_user_id else None
        actor_user = users_by_id.get(actor_id)
        occurred_jst_date = log.occurred_at.value.astimezone(JAPAN_TIME).date()

        is_inactive_flag = AuditAnomalyType.INACTIVE_ACCOUNT_ACCESS in log.anomaly_flags
        is_expired_at_time = (
            actor_user is not None
            and actor_user.valid_until is not None
            and actor_user.valid_until < occurred_jst_date
        )
        if is_inactive_flag or is_expired_at_time:
            detected.append(
                SuspiciousAccessItemView(
                    anomaly_type="inactive_account_access",
                    severity="high",
                    actor_user_id=actor_id,
                    actor_display_name=user_names.get(actor_id),
                    on_behalf_of_user_id=behalf_val,
                    on_behalf_of_display_name=user_names.get(behalf_val) if behalf_val else None,
                    store_id=store_id_val,
                    store_name=store_names.get(store_id_val) if store_id_val else None,
                    resource_id=log.resource_id,
                    detail=(
                        "無効化または利用期限切れのアカウントによる操作"
                        f"（{log.operation_type.value} / {log.outcome.value}）が記録されました。"
                    ),
                    occurred_at=log.occurred_at.value,
                )
            )

        if AuditAnomalyType.OFF_HOURS_ACCESS in log.anomaly_flags or is_off_hours_jst(
            log.occurred_at
        ):
            detected.append(
                SuspiciousAccessItemView(
                    anomaly_type="off_hours_access",
                    severity="medium",
                    actor_user_id=actor_id,
                    actor_display_name=user_names.get(actor_id),
                    on_behalf_of_user_id=behalf_val,
                    on_behalf_of_display_name=user_names.get(behalf_val) if behalf_val else None,
                    store_id=store_id_val,
                    store_name=store_names.get(store_id_val) if store_id_val else None,
                    resource_id=log.resource_id,
                    detail=(
                        "営業時間外（深夜帯）の操作"
                        f"（{log.operation_type.value} / {log.resource_type}）が記録されました。"
                    ),
                    occurred_at=log.occurred_at.value,
                )
            )

        if (
            log.operation_type == AuditOperationType.READ
            and _bulk_read_patient_key(log, public_refs_by_patient_id) is not None
        ):
            reads_by_actor.setdefault(actor_id, []).append(log)
        if log.outcome == AuditOutcome.DENIED:
            denied_by_actor.setdefault(actor_id, []).append(log)

    # 3. 1 時間スライディングウィンドウ内の大量患者閲覧を検知する。
    for actor_id, actor_reads in reads_by_actor.items():
        if len(actor_reads) < _BULK_PATIENT_READ_THRESHOLD:
            continue
        sorted_reads = sorted(actor_reads, key=lambda x: x.occurred_at.value)
        best_count = 0
        best_latest: AuditLog | None = None
        patient_counts: dict[str, int] = {}
        left = 0
        for right, current in enumerate(sorted_reads):
            current_key = _bulk_read_patient_key(current, public_refs_by_patient_id)
            if current_key is not None:
                patient_counts[current_key] = patient_counts.get(current_key, 0) + 1
            window_start = current.occurred_at.value - _DETECTION_WINDOW
            while left <= right and sorted_reads[left].occurred_at.value < window_start:
                leaving_pid = _bulk_read_patient_key(sorted_reads[left], public_refs_by_patient_id)
                if leaving_pid is not None:
                    remaining = patient_counts[leaving_pid] - 1
                    if remaining <= 0:
                        del patient_counts[leaving_pid]
                    else:
                        patient_counts[leaving_pid] = remaining
                left += 1
            distinct_count = len(patient_counts)
            if distinct_count >= _BULK_PATIENT_READ_THRESHOLD and distinct_count >= best_count:
                best_count = distinct_count
                best_latest = current
        if best_latest is not None:
            store_id_val = best_latest.store_id.value if best_latest.store_id else None
            detected.append(
                SuspiciousAccessItemView(
                    anomaly_type="bulk_patient_read",
                    severity="high",
                    actor_user_id=actor_id,
                    actor_display_name=user_names.get(actor_id),
                    on_behalf_of_user_id=None,
                    on_behalf_of_display_name=None,
                    store_id=store_id_val,
                    store_name=store_names.get(store_id_val) if store_id_val else None,
                    resource_id=best_latest.resource_id,
                    detail=(f"1 時間以内に {best_count} 名の患者薬歴を連続閲覧しました。"),
                    occurred_at=best_latest.occurred_at.value,
                )
            )

    # 4. 1 時間スライディングウィンドウ内の連続拒否（外部侵入痕跡・権限外試行）を検知する。
    for actor_id, actor_denied in denied_by_actor.items():
        if len(actor_denied) < _REPEATED_DENIED_THRESHOLD:
            continue
        sorted_denied = sorted(actor_denied, key=lambda x: x.occurred_at.value)
        best_count = 0
        best_latest = None
        left = 0
        for right, current in enumerate(sorted_denied):
            window_start = current.occurred_at.value - _DETECTION_WINDOW
            while left <= right and sorted_denied[left].occurred_at.value < window_start:
                left += 1
            window_count = right - left + 1
            if window_count >= _REPEATED_DENIED_THRESHOLD and window_count >= best_count:
                best_count = window_count
                best_latest = current
        if best_latest is not None:
            store_id_val = best_latest.store_id.value if best_latest.store_id else None
            detected.append(
                SuspiciousAccessItemView(
                    anomaly_type="repeated_denied_access",
                    severity="high",
                    actor_user_id=actor_id,
                    actor_display_name=user_names.get(actor_id),
                    on_behalf_of_user_id=None,
                    on_behalf_of_display_name=None,
                    store_id=store_id_val,
                    store_name=store_names.get(store_id_val) if store_id_val else None,
                    resource_id=best_latest.resource_id,
                    detail=f"1 時間以内に {best_count} 件のアクセス拒否が発生しています。",
                    occurred_at=best_latest.occurred_at.value,
                )
            )

    detected.sort(key=lambda item: item.occurred_at, reverse=True)
    return tuple(detected)
