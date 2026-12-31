"""SQLAlchemy を用いた AuthUnitOfWork 実装。"""

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from types import TracebackType
from typing import cast

from sqlalchemy import Connection, Engine, RootTransaction

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError, ApplicationNotFoundError
from app.application.medication_history.ports import (
    MedicationHistoryAuditLog,
    MedicationHistoryStoreRecord,
)
from app.application.nsips.ports import NsipsStoreRecord
from app.application.tenant_access.contracts import StoreAccessModeLiteral
from app.application.tenant_access.ports import TenantAccessRole, TenantRoleAssignment
from app.domain.auth.entities import RoleAssignment
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import AuditLog, OperationPermission, is_off_hours_jst
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import (
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    StoreBusinessState,
    StoreSystemInputState,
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
from app.infrastructure.persistence.nsips_care_reception_gateway import (
    SqlAlchemyNsipsCareReceptionGateway,
)
from app.infrastructure.persistence.staff_account_adapters import (
    StaffAuthUserRepositoryAdapter,
    StaffRoleAssignmentRepositoryAdapter,
    StaffTenantAccessRepositoryAdapter,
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


class SqlAlchemyStaffUnitOfWork(SqlAlchemyAuthUnitOfWork):
    """認証とスタッフ登録・変更を原子的に確定する。"""

    @property
    def staff(self) -> SqlAlchemyStaffRepository:
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffRepository(self._connection)

    @property
    def users(self) -> StaffAuthUserRepositoryAdapter:
        """同一トランザクション内の staff 向け利用者リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return StaffAuthUserRepositoryAdapter(self._connection)

    @property
    def role_assignments(self) -> StaffRoleAssignmentRepositoryAdapter:
        """同一トランザクション内の staff 向けロール付与リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return StaffRoleAssignmentRepositoryAdapter(self._connection)

    @property
    def tenant_access(self) -> StaffTenantAccessRepositoryAdapter:
        """同一トランザクション内の法人アクセス管理リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return StaffTenantAccessRepositoryAdapter(self._connection)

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


class _TenantAccessRoleAssignmentAdapter(StaffRoleAssignmentRepositoryAdapter):
    """法人アクセス管理向けにロール付与・失効を適合させた境界（#910）。

    付与時は対象利用者を同一トランザクションで取得し、auth コンテキストの
    RoleAssignment.grant_to_user の不変条件（所属スコープ一致）をそのまま適用する。
    """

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
    ) -> None:
        user = SqlAlchemyAuthUserRepository(self._connection).get_by_id(user_id)
        if user is None:
            raise ApplicationNotFoundError("対象ユーザーが見つかりません。")
        self.add(
            RoleAssignment.grant_to_user(
                assignment_id=assignment_id,
                user=user,
                role=RoleName(role.value),
                scope=AuthScope.tenant(tenant_id),
                valid_from=valid_from,
                valid_to=None,
                granted_at=granted_at,
                granted_by=granted_by,
            )
        )

    def revoke_assignment(self, assignment: TenantRoleAssignment, now: AwareDatetime) -> None:
        assignment.revoke(now)
        self.save(cast(RoleAssignment, assignment))


class SqlAlchemyTenantAccessUnitOfWork(SqlAlchemyStaffUnitOfWork):
    """法人アクセス管理の変更を同一トランザクションで確定する。"""

    @property
    def role_assignments(self) -> _TenantAccessRoleAssignmentAdapter:
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return _TenantAccessRoleAssignmentAdapter(self._connection)

    def __enter__(self) -> SqlAlchemyTenantAccessUnitOfWork:
        super().__enter__()
        return self


class _MedicationHistoryTenantAccessAdapter(StaffTenantAccessRepositoryAdapter):
    """薬歴コンテキスト向けに適合させた法人アクセス境界。"""

    def store_access_mode(self, record: MedicationHistoryStoreRecord) -> StoreAccessModeLiteral:
        """店舗アクセス記録からアクセスモードの値文字列を返す。"""
        return cast(
            StoreAccessModeLiteral,
            evaluate_store_access_mode(
                StoreBusinessState(record.business_status),
                closed_view_option_enabled=record.closed_store_view_enabled,
                system_input_status=StoreSystemInputState(record.system_input_status),
            ).value,
        )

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


class _NsipsTenantAccessAdapter(_MedicationHistoryTenantAccessAdapter):
    """NSIPS コンテキスト向けに適合させた法人アクセス境界。"""

    def store_access_mode(self, record: NsipsStoreRecord) -> StoreAccessModeLiteral:
        """店舗アクセス記録からアクセスモードの値文字列を返す。"""
        return super().store_access_mode(cast(MedicationHistoryStoreRecord, record))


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

    @contextmanager
    def nested_transaction(self) -> Iterator[None]:
        """現在のトランザクション内にセーブポイントを張り、失敗時は内部変更のみ取り消す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        with self._connection.begin_nested():
            yield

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


class SqlAlchemyNsipsUnitOfWork(SqlAlchemyMedicationHistoryUnitOfWork):
    """NSIPS 取込台帳と薬歴受付への反映を同じトランザクションで確定する。"""

    @property
    def tenant_access(self) -> _NsipsTenantAccessAdapter:
        """NSIPS 認可向けに適合させた法人アクセス境界を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return _NsipsTenantAccessAdapter(self._connection)

    @property
    def nsips_import_files(self) -> SqlAlchemyMedicationHistoryRepository:
        """同一接続上の取込台帳リポジトリを返す。"""
        return self.medication_history

    @property
    def care_receptions(self) -> SqlAlchemyNsipsCareReceptionGateway:
        """同一接続上の薬歴受付 Gateway を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyNsipsCareReceptionGateway(self._connection)

    def __enter__(self) -> SqlAlchemyNsipsUnitOfWork:
        super().__enter__()
        return self


class SqlAlchemyAuthUnitOfWorkFactory:
    """操作ごとの SqlAlchemyAuthUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyAuthUnitOfWork:
        return SqlAlchemyAuthUnitOfWork(self._engine)
