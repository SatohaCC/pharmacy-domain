"""SQLAlchemy を用いた AuthUnitOfWork 実装。"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
from types import TracebackType
from typing import Protocol, cast

from sqlalchemy import Connection, Engine, RootTransaction

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError
from app.application.medication_history.ports import (
    MedicationHistoryAuditLog,
    MedicationHistoryStoreRecord,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import (
    PasswordHash,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    AuditLog,
    JobTitle,
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
    is_off_hours_jst,
)
from app.domain.tenant_access.identifiers import (
    AuditLogId,
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.primitives import JobTitleName
from app.domain.tenant_access.value_objects import (
    INITIAL_JOB_TITLE_TEMPLATES,
    AuditAction,
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    PermissionTargetScope,
    StoreBusinessState,
    StoreSystemInputState,
    SystemJobTitleKey,
    TenantOperation,
    evaluate_store_access_mode,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.auth_refresh_session_repository import (
    SqlAlchemyRefreshSessionRepository,
)
from app.infrastructure.persistence.auth_role_assignment_repository import (
    SqlAlchemyRoleAssignmentRepository,
)
from app.infrastructure.persistence.auth_user_repository import SqlAlchemyAuthUserRepository
from app.infrastructure.persistence.database import (
    AUTH_WRITE_LOCK_KEY,
    STORE_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
)
from app.infrastructure.persistence.medication_history_repository import (
    SqlAlchemyMedicationHistoryRepository,
)
from app.infrastructure.persistence.staff_appointment_repository import (
    SqlAlchemyStaffAppointmentsRepository,
)
from app.infrastructure.persistence.staff_attendance_repository import (
    SqlAlchemyStaffAttendanceRepository,
)
from app.infrastructure.persistence.staff_family_pharmacist_repository import (
    SqlAlchemyFamilyPharmacistAssessmentRepository,
)
from app.infrastructure.persistence.staff_leave_repository import (
    SqlAlchemyStaffLeaveRepository,
)
from app.infrastructure.persistence.staff_professional_development_repository import (
    SqlAlchemyStaffProfessionalDevelopmentRepository,
)
from app.infrastructure.persistence.staff_qualification_repository import (
    SqlAlchemyStaffQualificationsRepository,
)
from app.infrastructure.persistence.staff_relations_repository import (
    SqlAlchemyStaffRelationsRepository,
)
from app.infrastructure.persistence.staff_repository import SqlAlchemyStaffRepository
from app.infrastructure.persistence.staff_schedule_repository import (
    SqlAlchemyStaffScheduleRepository,
)
from app.infrastructure.persistence.statutory_post_repository import (
    SqlAlchemyStatutoryPostRepository,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)
from app.infrastructure.persistence.terminal_certificate_repository import (
    SqlAlchemyTerminalCertificateRepository,
)


class SqlAlchemyAuthUnitOfWork:
    """1 操作ごとに独立したトランザクションを提供する共通認証 Unit of Work。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._users: SqlAlchemyAuthUserRepository
        self._role_assignments: SqlAlchemyRoleAssignmentRepository
        self._refresh_sessions: SqlAlchemyRefreshSessionRepository
        self._terminal_certificates: SqlAlchemyTerminalCertificateRepository

    @property
    def users(self) -> SqlAlchemyAuthUserRepository:
        """同一トランザクション内のユーザーリポジトリを返す。"""
        return self._users

    @property
    def role_assignments(self) -> SqlAlchemyRoleAssignmentRepository:
        """同一トランザクション内のロール付与リポジトリを返す。"""
        return self._role_assignments

    @property
    def refresh_sessions(self) -> SqlAlchemyRefreshSessionRepository:
        """同一トランザクション内のリフレッシュセッションリポジトリを返す。"""
        return self._refresh_sessions

    @property
    def terminal_certificates(self) -> SqlAlchemyTerminalCertificateRepository:
        """同一トランザクション内の端末証明書リポジトリを返す。"""
        return self._terminal_certificates

    def __enter__(self) -> SqlAlchemyAuthUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=AUTH_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "認証データの書き込みが競合しました。再試行してください。",
                    code="AUTH_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._users = SqlAlchemyAuthUserRepository(connection)
        self._role_assignments = SqlAlchemyRoleAssignmentRepository(connection)
        self._refresh_sessions = SqlAlchemyRefreshSessionRepository(connection)
        self._terminal_certificates = SqlAlchemyTerminalCertificateRepository(connection)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        try:
            if (
                not self._committed
                and self._transaction is not None
                and self._transaction.is_active
            ):
                self._transaction.rollback()
        finally:
            if self._connection is not None:
                self._connection.close()
            self._transaction = None
            self._connection = None

    def commit(self) -> None:
        """現在のトランザクションを確定する。"""
        if self._transaction is None:
            raise RuntimeError("トランザクションが開始されていません。")
        self._transaction.commit()
        self._committed = True

    def rollback(self) -> None:
        """現在のトランザクションを破棄する。"""
        if self._transaction is not None and self._transaction.is_active:
            self._transaction.rollback()

    def record_tenant_audit_event(
        self,
        *,
        audit_id: str,
        tenant_id: str,
        actor_user_id: str,
        operation_type: str,
        resource_type: str,
        outcome: str,
        occurred_at: datetime,
        resource_id: str | None = None,
        anomaly_flags: Sequence[str] = (),
        after_summary: Mapping[str, object] | None = None,
    ) -> None:
        """法人テナントの包括的監査ログを同一トランザクションへ追記する。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        aware_at = AwareDatetime(occurred_at)
        flags: list[AuditAnomalyType] = [AuditAnomalyType(flag) for flag in anomaly_flags]
        if is_off_hours_jst(aware_at):
            flags.append(AuditAnomalyType.OFF_HOURS_ACCESS)
        SqlAlchemyTenantAccessRepository(self._connection).add_comprehensive_audit_log(
            AuditLog(
                id=AuditLogId(audit_id),
                tenant_id=TenantId(tenant_id),
                actor_user_id=UserId(actor_user_id),
                operation_type=AuditOperationType(operation_type),
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=AuditOutcome(outcome),
                anomaly_flags=tuple(flags),
                after_summary=dict(after_summary) if after_summary is not None else None,
                occurred_at=aware_at,
            )
        )


class _StaffAffiliationRecord(Protocol):
    """staff Port の所属スコープ最小契約に対応する構造型。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


class _StaffUserRecord(Protocol):
    """staff Port のユーザー最小契約に対応する構造型。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> _StaffAffiliationRecord: ...

    @property
    def valid_until(self) -> date | None: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...

    def is_expired_at(self, as_of: AwareDatetime) -> bool: ...

    def would_be_expired_with(self, valid_until: date | None, as_of: AwareDatetime) -> bool: ...

    def set_valid_until(self, valid_until: date | None, at: AwareDatetime) -> None: ...

    def disable(self, at: AwareDatetime) -> None: ...


class _StaffStoreAccessRecord(Protocol):
    """staff Port の店舗アクセス記録最小契約に対応する構造型。"""

    @property
    def business_status(self) -> str: ...

    @property
    def closed_store_view_enabled(self) -> bool: ...

    @property
    def system_input_status(self) -> str: ...


class SqlAlchemyStaffAuthUserRepository(SqlAlchemyAuthUserRepository):
    """staff コンテキスト向けに適合させた認証ユーザー境界。

    記録値（文字列）から実 Entity / Primitive へ変換し、検証は
    auth コンテキストの不変条件で従前どおり行う。
    """

    def find_by_login_id_in_tenant(self, login_id: str, tenant_id: TenantId) -> User | None:
        """正規化済みログインIDで法人内ユーザーを取得する。"""
        return super().get_by_login_id_in_tenant(UserLoginId.parse(login_id), tenant_id)

    def add_tenant_user(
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
        must_change_password: bool,
    ) -> User:
        """法人ユーザーを生成して同一トランザクションへ追加する。"""
        user = User.create_tenant_user(
            actor_id=actor_id,
            user_id=user_id,
            tenant_id=tenant_id,
            login_id=UserLoginId.parse(login_id),
            email=UserEmail.parse(email) if email is not None else None,
            display_name=UserDisplayName(display_name),
            password_hash=PasswordHash(password_hash),
            now=now,
            valid_until=valid_until,
            must_change_password=must_change_password,
        )
        super().add(user)
        return user

    def update_display_name(
        self, user: _StaffUserRecord, display_name: str, at: AwareDatetime
    ) -> None:
        """表示名と更新日時を実 Entity へ反映する。"""
        entity = cast(User, user)
        entity.display_name = UserDisplayName(display_name)
        entity.updated_at = at

    def reset_password(
        self, user: _StaffUserRecord, password_hash: str, at: AwareDatetime
    ) -> None:
        """管理者によるパスワード再設定を実 Entity へ反映する。"""
        cast(User, user).reset_password(PasswordHash(password_hash), at)

    def save_user(self, user: _StaffUserRecord) -> None:
        """ユーザーの変更を保存する。"""
        super().save(cast(User, user))


class SqlAlchemyStaffRoleAssignmentRepository(SqlAlchemyRoleAssignmentRepository):
    """staff コンテキスト向けに適合させたロール付与境界。"""

    def list_active_user_ids_for_tenant_role(
        self, role: str, tenant_id: TenantId, now: AwareDatetime
    ) -> tuple[UserId, ...]:
        """指定法人スコープ・ロールの有効な付与を持つユーザーID一覧を返す。"""
        return super().list_active_user_ids_for_role(
            RoleName(role), AuthScope.tenant(tenant_id), now
        )

    def grant_role(
        self,
        *,
        assignment_id: RoleAssignmentId,
        user: _StaffUserRecord,
        role: str,
        valid_from: AwareDatetime,
        valid_to: AwareDatetime | None,
        granted_at: AwareDatetime,
        granted_by: UserId,
    ) -> None:
        """所属スコープ検証を経てロールを付与する。"""
        entity = cast(User, user)
        assignment = RoleAssignment.grant_to_user(
            assignment_id=assignment_id,
            user=entity,
            role=RoleName(role),
            scope=entity.affiliation,
            valid_from=valid_from,
            valid_to=valid_to,
            granted_at=granted_at,
            granted_by=granted_by,
        )
        super().add(assignment)


class SqlAlchemyStaffTenantAccessRepository(SqlAlchemyTenantAccessRepository):
    """staff コンテキスト向けに適合させた法人アクセス境界。

    付与・権限・監査ログは実 Entity へ変換してから保存するため、
    検証条件と保存内容は従前と同一である。
    """

    def store_access_mode(self, record: _StaffStoreAccessRecord) -> str:
        """店舗アクセス記録からアクセスモードの値文字列を返す。"""
        return evaluate_store_access_mode(
            StoreBusinessState(record.business_status),
            closed_view_option_enabled=record.closed_store_view_enabled,
            system_input_status=StoreSystemInputState(record.system_input_status),
        ).value

    def ensure_default_job_titles(
        self,
        tenant_id: TenantId,
        *,
        id_factory: Callable[[], str],
        now: AwareDatetime,
    ) -> None:
        """法人に初期職種が未登録であれば冪等に登録する。"""
        existing = self.list_job_titles(tenant_id)
        by_sys_key = {item.system_key for item in existing if item.system_key is not None}
        for raw_key, raw_name, ops in INITIAL_JOB_TITLE_TEMPLATES:
            if raw_key in by_sys_key:
                continue
            name = JobTitleName(raw_name)
            if self.get_job_title_by_name(tenant_id, name) is not None:
                continue
            self.add_job_title(
                JobTitle(
                    id=JobTitleId(id_factory()),
                    tenant_id=tenant_id,
                    name=name,
                    system_key=cast(SystemJobTitleKey, raw_key),
                    default_operations=ops,
                    created_at=now,
                    updated_at=now,
                )
            )

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> OperationPermission | None:
        """操作種別文字列で有効な操作権限を返す。"""
        return super().get_active_permission(
            tenant_id, user_id, TenantOperation(operation), store_id
        )

    def grant_store_admin(
        self,
        *,
        grant_id: StoreAdminGrantId,
        tenant_id: TenantId,
        user_id: UserId,
        store_id: StoreId,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> None:
        """店舗管理者付与を実 Entity へ変換して追加する。"""
        super().add_store_admin(
            StoreAdminGrant(
                id=grant_id,
                tenant_id=tenant_id,
                user_id=user_id,
                store_id=store_id,
                granted_by=granted_by,
                granted_at=granted_at,
            )
        )

    def grant_operation_permission(
        self,
        *,
        permission_id: OperationPermissionId,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        target_scope: str,
        store_id: StoreId | None,
        conditions: Mapping[str, bool | str],
        valid_from: date | None,
        valid_to: date | None,
        granted_by: UserId,
        granted_at: AwareDatetime,
    ) -> OperationPermission:
        """直接操作権限を実 Entity へ変換・検証して追加する。"""
        permission = OperationPermission(
            id=permission_id,
            tenant_id=tenant_id,
            user_id=user_id,
            operation=TenantOperation(operation),
            target_scope=PermissionTargetScope(target_scope),
            store_id=store_id,
            conditions=dict(conditions),
            valid_from=valid_from,
            valid_to=valid_to,
            granted_by=granted_by,
            granted_at=granted_at,
        )
        super().add_permission(permission)
        return permission

    def append_permission_audit_log(
        self,
        *,
        audit_log_id: PermissionAuditLogId,
        tenant_id: TenantId,
        actor_user_id: UserId,
        target_user_id: UserId,
        action: str,
        permission: str,
        target_scope: str,
        store_id: StoreId | None,
        conditions: Mapping[str, bool | str] | None = None,
        reason: str | None = None,
        occurred_at: AwareDatetime,
    ) -> None:
        """権限監査ログを実 Entity へ変換・検証して追記する。"""
        super().add_audit_log(
            PermissionAuditLog(
                id=audit_log_id,
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                target_user_id=target_user_id,
                action=AuditAction(action),
                permission=permission,
                target_scope=PermissionTargetScope(target_scope),
                store_id=store_id,
                conditions=dict(conditions) if conditions is not None else {},
                reason=reason,
                occurred_at=occurred_at,
            )
        )


class SqlAlchemyStaffUnitOfWork(SqlAlchemyAuthUnitOfWork):
    """認証とスタッフ登録・変更を原子的に確定する。"""

    @property
    def users(self) -> SqlAlchemyStaffAuthUserRepository:
        """同一トランザクション内の staff 向けユーザーリポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffAuthUserRepository(self._connection)

    @property
    def role_assignments(self) -> SqlAlchemyStaffRoleAssignmentRepository:
        """同一トランザクション内の staff 向けロール付与リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffRoleAssignmentRepository(self._connection)

    @property
    def staff(self) -> SqlAlchemyStaffRepository:
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffRepository(self._connection)

    @property
    def tenant_access(self) -> SqlAlchemyStaffTenantAccessRepository:
        """同一トランザクション内の法人アクセス管理リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffTenantAccessRepository(self._connection)

    @property
    def relations(self) -> SqlAlchemyStaffRelationsRepository:
        """同一トランザクション内の所属・配属履歴を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffRelationsRepository(self._connection)

    @property
    def qualifications(self) -> SqlAlchemyStaffQualificationsRepository:
        """同じ接続上の資格リポジトリ。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffQualificationsRepository(self._connection, self._audit_context)

    @property
    def professional_development(self) -> SqlAlchemyStaffProfessionalDevelopmentRepository:
        """同じ接続上の資格更新・研修・地域活動実績リポジトリ。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffProfessionalDevelopmentRepository(
            self._connection, self._audit_context
        )

    @property
    def staff_leave(self) -> SqlAlchemyStaffLeaveRepository:
        """同じ接続上の休業・復職記録リポジトリ。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffLeaveRepository(self._connection, self._audit_context)

    @property
    def family_pharmacist_assessments(
        self,
    ) -> SqlAlchemyFamilyPharmacistAssessmentRepository:
        """同じ接続上のかかりつけ薬剤師要件評価リポジトリ。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyFamilyPharmacistAssessmentRepository(self._connection, self._audit_context)

    @property
    def appointments(self) -> SqlAlchemyStaffAppointmentsRepository:
        """同じ接続上の就任リポジトリ。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffAppointmentsRepository(self._connection, self._audit_context)

    @property
    def attendance(self) -> SqlAlchemyStaffAttendanceRepository:
        """同じ接続上の勤務リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffAttendanceRepository(self._connection, self._audit_context)

    def set_audit(self, audit: AuditMetadata) -> None:
        """永続化する操作の監査情報を同一トランザクションに設定する。"""
        self._audit_context.current = audit

    @property
    def schedule(self) -> SqlAlchemyStaffScheduleRepository:
        assert self._connection is not None
        return SqlAlchemyStaffScheduleRepository(self._connection)

    @property
    def statutory_posts(self) -> SqlAlchemyStatutoryPostRepository:
        """同一トランザクション内の汎用法定ポストリポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStatutoryPostRepository(self._connection)

    def __enter__(self) -> SqlAlchemyStaffUnitOfWork:
        self._audit_context = AuditContext()
        super().__enter__()
        return self


class _MedicationHistoryTenantAccessAdapter(SqlAlchemyStaffTenantAccessRepository):
    """薬歴コンテキスト向けに適合させた法人アクセス境界。"""

    def store_access_mode(self, record: MedicationHistoryStoreRecord) -> str:
        """店舗アクセス記録からアクセスモードの値文字列を返す。"""
        return evaluate_store_access_mode(
            StoreBusinessState(record.business_status),
            closed_view_option_enabled=record.closed_store_view_enabled,
            system_input_status=StoreSystemInputState(record.system_input_status),
        ).value

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> OperationPermission | None:
        """薬歴認可向けに操作種別文字列で有効な操作権限を返す。"""
        return super().get_active_permission(
            tenant_id, user_id, TenantOperation(operation), store_id
        )

    def add_comprehensive_audit_log(self, log: MedicationHistoryAuditLog) -> None:
        """薬歴向け最小契約の監査ログを包括監査ログとして追記する。"""
        super().add_comprehensive_audit_log(
            AuditLog(
                id=AuditLogId(log.id.value),
                tenant_id=log.tenant_id,
                actor_user_id=log.actor_user_id,
                operation_type=AuditOperationType(log.operation_type),
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                store_id=log.store_id,
                patient_id=log.patient_id,
                outcome=AuditOutcome(log.outcome),
                before_summary=log.before_summary,
                after_summary=log.after_summary,
                anomaly_flags=tuple(AuditAnomalyType(flag) for flag in log.anomaly_flags),
                occurred_at=log.occurred_at,
                on_behalf_of_user_id=log.on_behalf_of_user_id,
            )
        )


class SqlAlchemyMedicationHistoryUnitOfWork(SqlAlchemyStaffUnitOfWork):
    """薬歴の変更と認可条件を同じトランザクションで確定する。"""

    @property
    def tenant_access(self) -> _MedicationHistoryTenantAccessAdapter:
        """薬歴認可向けに適合させた法人アクセス境界を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return _MedicationHistoryTenantAccessAdapter(self._connection)

    def has_active_insurance_pharmacist_qualification(
        self, tenant_id: TenantId, user_id: UserId, now: AwareDatetime
    ) -> bool:
        """保険薬剤師資格が指定時点で有効かを返す。"""
        staff = self.staff.get_by_user(CorporationId(tenant_id.value), user_id)
        today = now.value.astimezone(JAPAN_TIME).date()
        return staff is not None and any(
            row.aggregate.kind.value == "保険薬剤師" and row.aggregate.period.contains(today)
            for row in self.qualifications.latest(staff.id, now)
        )

    @property
    def medication_history(self) -> SqlAlchemyMedicationHistoryRepository:
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyMedicationHistoryRepository(self._connection)

    def __enter__(self) -> SqlAlchemyMedicationHistoryUnitOfWork:
        super().__enter__()
        assert self._connection is not None
        if self._connection.dialect.name == "postgresql":
            try:
                self._connection.exec_driver_sql(
                    "SELECT pg_advisory_xact_lock(%s)", (STORE_WRITE_LOCK_KEY,)
                )
            except BaseException as exc:
                self.__exit__(type(exc), exc, exc.__traceback__)
                if is_write_lock_conflict(exc):
                    raise ApplicationConflictError(
                        "店舗データの変更と競合しました。再試行してください。"
                    ) from exc
                raise
        return self


class SqlAlchemyAuthUnitOfWorkFactory:
    """操作ごとの SqlAlchemyAuthUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyAuthUnitOfWork:
        return SqlAlchemyAuthUnitOfWork(self._engine)
