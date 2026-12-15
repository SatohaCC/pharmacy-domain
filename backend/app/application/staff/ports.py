"""スタッフの永続化と認証を同時に確定する境界。"""

from collections.abc import Callable
from datetime import date
from types import TracebackType
from typing import Protocol, Self

from app.application.auth.ports import AuthUnitOfWork
from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.staff.contracts import (
    StoredFamilyPharmacistAssessment,
    VendorTenantUserSummary,
)
from app.application.tenant_access.ports import TenantAccessRepository
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.repositories import AuthUserRepository, RoleAssignmentRepository
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.appointments import StaffAppointment
from app.domain.staff.attendance import WorkRecord, WorkSpan
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import (
    FamilyPharmacistAssessmentId,
    PharmacistRegulatoryNoticeId,
    StaffId,
)
from app.domain.staff.leave import StaffLeaveRecord
from app.domain.staff.professional_development import ProfessionalDevelopmentRecord
from app.domain.staff.qualifications import StaffQualification
from app.domain.staff.regulatory_notices import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
    PharmacistRegulatoryNotice,
)
from app.domain.staff.relations import StaffRelation
from app.domain.staff.repositories import PharmacistRegulatoryNoticeRepository
from app.domain.staff.statutory_posts import (
    StatutoryPostAssignment,
    StatutoryPostScope,
    StatutoryPostType,
)
from app.domain.store.identifiers import StoreId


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


class StaffUnitOfWork(AuthUnitOfWork, Protocol):
    """認証とスタッフ・アクセス権限を同一トランザクションで扱う。"""

    @property
    def staff(self) -> StaffRepository: ...

    @property
    def tenant_access(self) -> TenantAccessRepository: ...

    @property
    def statutory_posts(self) -> StatutoryPostRepository: ...

    @property
    def qualifications(self) -> StaffQualificationsRepository: ...

    @property
    def relations(self) -> StaffRelationsRepository: ...

    def __enter__(self) -> Self: ...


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
    def users(self) -> AuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        ...

    @property
    def role_assignments(self) -> RoleAssignmentRepository:
        """同一トランザクション内の権限割当リポジトリを返す。"""
        ...

    @property
    def tenant_access(self) -> TenantAccessRepository:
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
