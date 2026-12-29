"""同一グループ判定・施設基準届出の保存・参照ポート。"""

from collections.abc import Sequence
from datetime import date, datetime
from enum import StrEnum
from types import TracebackType
from typing import Protocol

from app.application.corporate.contracts import CorporationItem
from app.application.facility_compliance.contracts import FourPointSetView
from app.application.store.contracts import StoreItem
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.entities import (
    ComplianceAssessment,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardRequirementVersion,
    GroupAssessment,
    MedicalSafetyInspection,
    PeriodicRegulatoryReport,
)
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.repositories import (
    ComplianceAssessmentRepository,
    ExternalPerformanceSummaryRepository,
    FacilityStandardNotificationRepository,
    FacilityStandardRequirementVersionRepository,
    MedicalSafetyInspectionRepository,
    PeriodicRegulatoryReportRepository,
)
from app.domain.facility_compliance.value_objects import (
    DispensingPointInTime,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


class FacilityTenantRole(StrEnum):
    """施設基準・定期報告の認可判定に必要な法人ロールの最小語彙。

    auth コンテキストの RoleName と同じ文字列値を指す。共有認可語彙として
    foundation へ昇格させる候補だが、並行する他コンテキスト是正との競合を
    避けるため、本 Issue では facility_compliance 側の最小型として定義する。
    """

    TENANT_ADMIN = "tenant_admin"
    TENANT_VIEWER = "tenant_viewer"


class FacilityAuthScope(Protocol):
    """認可判定に必要な所属スコープの最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


def is_tenant_scope(scope: FacilityAuthScope, tenant_id: TenantId) -> bool:
    """所属スコープが指定法人テナントのスコープと一致するかを返す。"""
    return scope.scope_type == "tenant" and scope.tenant_id == tenant_id


class FacilityAuthUser(Protocol):
    """認可判定に必要な利用者の最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> FacilityAuthScope: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class FacilityRoleAssignment(Protocol):
    """認可判定に必要なロール付与の最小契約。"""

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> FacilityAuthScope: ...


class FacilityStoreAdminGrant(Protocol):
    """店舗管理者権限の有無判定に必要な付与の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...


class FacilityAuthUserRepository(Protocol):
    """書込経路の認可判定に必要な利用者参照の最小契約。"""

    def get_by_id(self, user_id: UserId) -> FacilityAuthUser | None: ...


class FacilityRoleAssignmentRepository(Protocol):
    """書込経路の認可判定に必要なロール付与参照の最小契約。"""

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[FacilityRoleAssignment]: ...


class FacilityTenantAccessRepository(Protocol):
    """書込経路の認可判定に実際に使う店舗管理者参照だけの最小契約。"""

    def get_active_store_admin(
        self, tenant_id: TenantId, user_id: UserId, store_id: StoreId
    ) -> FacilityStoreAdminGrant | None: ...


class FacilityAuthorizationReadGateway(Protocol):
    """参照系の認可検証に必要な読取ゲートウェイの最小契約。

    書込用トランザクション（排他ロック）を取得せず、アカウントの有効性・
    ロール・店舗管理権限を検証する。書込操作の認可には使わない。
    """

    def get_user(self, user_id: str) -> FacilityAuthUser | None: ...

    def list_active_roles_for_user(
        self, user_id: str, now: datetime
    ) -> Sequence[FacilityRoleAssignment]: ...

    def get_active_store_admin(
        self, tenant_id: str, user_id: str, store_id: str
    ) -> FacilityStoreAdminGrant | None: ...

    def list_active_store_admins_for_user(
        self, tenant_id: str, user_id: str
    ) -> Sequence[FacilityStoreAdminGrant]: ...


class GroupAssessmentUnitOfWork(Protocol):
    """判定の追記と監査ログを同じ書込境界に置く。"""

    @property
    def assessments(self) -> GroupAssessmentRepositoryPort:
        """同一トランザクション内の判定リポジトリを返す。"""
        ...

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        on_behalf_of_user_id: str | None,
        operation_type: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        outcome: str,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
    ) -> None:
        """包括監査ログを追記する。"""
        ...

    def find_active_delegated_session(
        self, *, vendor_user_id: str, tenant_id: str, at: AwareDatetime
    ) -> str | None:
        """有効な保守代行セッションの代行元ユーザーIDを返す。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def __enter__(self) -> GroupAssessmentUnitOfWork:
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


class GroupAssessmentUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成する。"""

    def __call__(self) -> GroupAssessmentUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class GroupAssessmentRepositoryPort(Protocol):
    """判定集約の追記・取得を担う。"""

    def add(
        self, assessment: GroupAssessment, *, recorded_by: str | None, evidence: str | None
    ) -> None: ...

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None: ...

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]: ...


class FacilityStandardRepositoryPort(
    FacilityStandardRequirementVersionRepository,
    ExternalPerformanceSummaryRepository,
    ComplianceAssessmentRepository,
    FacilityStandardNotificationRepository,
    Protocol,
):
    """施設基準の追記・復元を担う。ドメインの保存ポートを束ねる。"""

    def is_verified_evidence(self, evidence_id: str, corporation_id: str) -> bool:
        """自法人の研修・地域活動実績の最新改訂が確認済みかを返す。"""
        ...


class FacilityComplianceUnitOfWork(Protocol):
    """施設基準の追記と監査ログを同じ書込境界に置く。"""

    @property
    def facility(self) -> FacilityStandardRepositoryPort:
        """同一トランザクション内の施設基準リポジトリを返す。"""
        ...

    @property
    def users(self) -> FacilityAuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        ...

    @property
    def role_assignments(self) -> FacilityRoleAssignmentRepository:
        """同一トランザクション内の権限割当リポジトリを返す。"""
        ...

    @property
    def tenant_access(self) -> FacilityTenantAccessRepository:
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

    def __enter__(self) -> FacilityComplianceUnitOfWork:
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


class FacilityComplianceUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成する。"""

    def __call__(self) -> FacilityComplianceUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class FacilityStoreLookupPort(Protocol):
    """対象店舗の所属法人を解決する。"""

    def get_store(self, store_id: str) -> StoreItem | None: ...


class FacilityCorporationLookupPort(Protocol):
    """同一グループ判定の対象法人の存在を確認する。"""

    def get_corporation(self, corporation_id: str) -> CorporationItem | None: ...


class FacilityStandardQueryGateway(Protocol):
    """施設基準の読取と確認済み実績の判定を担う。"""

    def get_version(
        self, version_id: FacilityStandardRequirementVersionId
    ) -> FacilityStandardRequirementVersion | None: ...

    def get_summary(
        self, summary_id: ExternalPerformanceSummaryId
    ) -> ExternalPerformanceSummary | None: ...

    def list_summaries_for_store(
        self, store_id: StoreId
    ) -> tuple[ExternalPerformanceSummary, ...]: ...

    def get_assessment(
        self, assessment_id: ComplianceAssessmentId
    ) -> ComplianceAssessment | None: ...

    def list_assessments(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[ComplianceAssessment, ...]: ...

    def get_notification(
        self, notification_id: FacilityStandardNotificationId
    ) -> FacilityStandardNotification | None: ...

    def list_notifications(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[FacilityStandardNotification, ...]: ...

    def is_verified_evidence(self, evidence_id: str, corporation_id: str) -> bool: ...


class GroupAssessmentQueryGateway(Protocol):
    """判定履歴の読取と4点セット復元を担う。"""

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None: ...

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]: ...

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: AwareDatetime | None,
    ) -> DispensingPointInTime | FourPointSetView | None: ...

    def get_audit_fields(
        self,
        assessment_id: GroupAssessmentId,
    ) -> tuple[str | None, str | None]:
        """判定に記録された根拠と記録者を返す。"""
        ...

    def list_audit_fields(
        self,
        assessment_ids: tuple[GroupAssessmentId, ...],
    ) -> dict[GroupAssessmentId, tuple[str | None, str | None]]:
        """判定ID一覧の根拠と記録者を一括で返す。"""
        ...


class PeriodicReportRepositoryPort(
    PeriodicRegulatoryReportRepository,
    MedicalSafetyInspectionRepository,
    Protocol,
):
    """定期行政報告・医療安全点検の追記・復元を担う。ドメインの保存ポートを束ねる。"""


class PeriodicReportUnitOfWork(Protocol):
    """報告・点検の追記と監査ログを同じ書込境界に置く。"""

    @property
    def periodic(self) -> PeriodicReportRepositoryPort:
        """同一トランザクション内の定期報告リポジトリを返す。"""
        ...

    @property
    def users(self) -> FacilityAuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        ...

    @property
    def role_assignments(self) -> FacilityRoleAssignmentRepository:
        """同一トランザクション内の権限割当リポジトリを返す。"""
        ...

    @property
    def tenant_access(self) -> FacilityTenantAccessRepository:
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

    def __enter__(self) -> PeriodicReportUnitOfWork:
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


class PeriodicReportUnitOfWorkFactory(Protocol):
    """操作ごとに独立した Unit of Work を生成する。"""

    def __call__(self) -> PeriodicReportUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class PeriodicReportQueryGateway(Protocol):
    """定期行政報告・医療安全点検の読取を担う。"""

    def get_report(
        self, report_id: PeriodicRegulatoryReportId
    ) -> PeriodicRegulatoryReport | None: ...

    def list_reports(
        self,
        *,
        store_id: StoreId | None = None,
        kind: PeriodicReportKind | None = None,
        status: PeriodicReportStatus | None = None,
    ) -> tuple[PeriodicRegulatoryReport, ...]: ...

    def get_inspection(
        self, inspection_id: MedicalSafetyInspectionId
    ) -> MedicalSafetyInspection | None: ...

    def list_inspections(
        self,
        *,
        store_id: StoreId | None = None,
    ) -> tuple[MedicalSafetyInspection, ...]: ...
