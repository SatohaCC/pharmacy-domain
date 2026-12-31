"""薬歴と設定の保存境界。"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from types import TracebackType
from typing import Protocol, Self

from app.application.tenant_access.contracts import (
    AuditAnomalyTypeLiteral,
    AuditOperationTypeLiteral,
    AuditOutcomeLiteral,
    StoreAccessModeLiteral,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import (
    CareEvent,
    CareEventLink,
    CustomEventType,
    FollowUpHandover,
    LabResult,
    MedicationRevision,
    PrescriptionAudit,
    PrescriptionInquiry,
    RemainingMedicationStatus,
)
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
    LabResultSeriesId,
    MedicationRevisionId,
    PrescriptionAuditId,
)
from app.domain.medication_history.value_objects import (
    CareSettings,
    ClinicalProfile,
    DailyProgressStatus,
    FooterItem,
    HistoryOrder,
    NsipsDifferenceConfirmation,
    PatientSex,
)
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.identifiers import AuditLogId

# 処方マトリクスの遡行 offset 上限。SQL 側の bigint 範囲に合わせ、サービス側の再計算でも
# 必ず同じ値で丸めることで、境界付近でも有効 offset がずれて総件数を誤って縮めない。
# int32 上限では総件数がそれを超える場合に最古窓へ届かず同じ窓を繰り返すため使わない。
# 有効な遡行位置はこの上限に加えて総件数由来の上限でも丸められる。
PRESCRIPTION_MATRIX_OFFSET_CAP = 9_223_372_036_854_775_807


class MedicationHistoryRepository(Protocol):
    def add_profile(
        self, tenant_id: TenantId, patient_id: CarePatientId, profile: ClinicalProfile
    ) -> None: ...

    def get_profile(
        self, tenant_id: TenantId, patient_id: CarePatientId
    ) -> ClinicalProfile | None: ...

    def get_profile_by_public_ref(
        self, tenant_id: TenantId, public_ref: str
    ) -> tuple[CarePatientId, ClinicalProfile] | None: ...

    def get_profiles(
        self, tenant_id: TenantId, patient_ids: Sequence[CarePatientId]
    ) -> dict[CarePatientId, ClinicalProfile]: ...

    def list_profiles_for_search(
        self,
        tenant_id: TenantId,
        *,
        visible_stores: tuple[StoreId, ...],
        scope_store_id: StoreId | None,
        birth_date: date | None,
        sex: PatientSex | None,
    ) -> dict[CarePatientId, ClinicalProfile]: ...

    def list_latest_actual_events_for_patients(
        self,
        tenant_id: TenantId,
        patient_ids: Sequence[CarePatientId],
        visible_stores: tuple[StoreId, ...],
        now: AwareDatetime,
    ) -> dict[CarePatientId, tuple[StoreId, AwareDatetime]]: ...

    def list_events_in_period(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime,
        end_utc: AwareDatetime,
    ) -> tuple[CareEvent, ...]: ...

    def list_events_for_text_search(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime | None,
        end_utc: AwareDatetime | None,
        event_type_id: str | None,
    ) -> tuple[CareEvent, ...]: ...

    def list_events_for_status_filter(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime,
        end_utc: AwareDatetime,
    ) -> tuple[CareEvent, ...]: ...

    def list_confirmed_revisions_for_events(
        self,
        tenant_id: TenantId,
        event_ids: Sequence[CareEventId],
    ) -> dict[CareEventId, tuple[MedicationRevision, ...]]: ...

    def list_daily_events_page(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        *,
        start_utc: AwareDatetime,
        end_utc: AwareDatetime,
        scheduled_only: bool,
        progress: DailyProgressStatus | None,
        page: int,
        page_size: int,
    ) -> tuple[tuple[CareEvent, ...], int]: ...

    def list_events_for_patients(
        self,
        tenant_id: TenantId,
        patient_ids: Sequence[CarePatientId],
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime | None = None,
    ) -> tuple[CareEvent, ...]: ...

    def list_events(
        self, tenant_id: TenantId, patient_id: CarePatientId, visible_stores: tuple[StoreId, ...]
    ) -> tuple[CareEvent, ...]: ...

    def list_events_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[CareEvent, ...], int]: ...

    def list_confirmed_actual_events(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        limit: int | None = 50,
        offset: int = 0,
    ) -> tuple[tuple[CareEvent, ...], int]: ...

    def list_prescription_matrix_window(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        requested_offset: int,
    ) -> tuple[tuple[tuple[int, CareEvent], ...], int]:
        """処方マトリクス用のスナップショットを1回の取得で返す。

        戻り値は最新順添字付きイベント列と総件数で、総件数・表示列・直前回比較元が
        同一スナップショットから算出される。巨大な requested_offset でも最新2件と
        遡行先最大3件（表示列の直前回を含む）だけを返し、全履歴を呼び出し元へ渡さない。
        requested_offset は PRESCRIPTION_MATRIX_OFFSET_CAP（SQL の bigint 上限）で
        丸められ、有効な遡行位置は min（丸め後の offset, max(0, 総件数 - 3)) として
        SQL とサービスで共有する。この上限は表示窓の上限ではないため、総件数由来の
        上限が上限以下の範囲では最古窓まで1刻みで遡行して到達できる。
        """

    def count_all_events_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int: ...

    def get_event(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> CareEvent | None: ...

    def get_event_by_receipt(
        self, tenant_id: TenantId, store_id: StoreId, receipt_id: str
    ) -> CareEvent | None: ...

    def add_event(self, event: CareEvent, *, source_receipt_id: str | None = None) -> None: ...
    def update_event(self, event: CareEvent) -> None: ...

    def get_event_by_public_ref(self, tenant_id: TenantId, public_ref: str) -> CareEvent | None: ...

    def update_event_csv_state(self, event: CareEvent, expected_version: int) -> None: ...

    def find_patient_by_external_id(
        self, tenant_id: TenantId, store_id: StoreId, kind: str, ref_a: str, ref_b: str
    ) -> CarePatientId | None: ...

    def save_profile(
        self, tenant_id: TenantId, patient_id: CarePatientId, profile: ClinicalProfile
    ) -> None: ...

    def link_external_id(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        kind: str,
        ref_a: str,
        ref_b: str,
        patient_id: CarePatientId,
        at: AwareDatetime,
    ) -> None: ...

    def get_settings(self, tenant_id: TenantId, store_id: StoreId | None) -> CareSettings: ...
    def add_settings(
        self,
        tenant_id: TenantId,
        store_id: StoreId | None,
        settings: CareSettings,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None: ...

    def list_custom_event_types(self, tenant_id: TenantId) -> tuple[CustomEventType, ...]: ...
    def add_custom_event_type(self, tenant_id: TenantId, event_type: CustomEventType) -> None: ...
    def stop_custom_event_type(self, tenant_id: TenantId, event_type_id: str) -> None: ...

    def get_personal_order(self, tenant_id: TenantId, user_id: UserId) -> HistoryOrder: ...
    def set_personal_order(
        self, tenant_id: TenantId, user_id: UserId, order: HistoryOrder
    ) -> None: ...
    def get_personal_footer(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[FooterItem, ...] | None: ...
    def set_personal_footer(
        self, tenant_id: TenantId, user_id: UserId, footer: tuple[FooterItem, ...] | None
    ) -> None: ...

    def get_event_any_store(
        self, tenant_id: TenantId, event_id: CareEventId
    ) -> CareEvent | None: ...
    def update_event_nsips_state(self, event: CareEvent, expected_version: int) -> None: ...

    def add_revision(self, revision: MedicationRevision) -> None: ...
    def confirm_revision(self, revision: MedicationRevision) -> None: ...
    def get_revision(
        self, tenant_id: TenantId, revision_id: MedicationRevisionId
    ) -> MedicationRevision | None: ...
    def list_revisions(
        self, tenant_id: TenantId, event_id: CareEventId, limit: int | None = None
    ) -> tuple[MedicationRevision, ...]: ...

    def add_nsips_confirmation(
        self, record_id: str, confirmation: NsipsDifferenceConfirmation
    ) -> None: ...

    def add_event_link(self, link: CareEventLink) -> None: ...
    def list_event_links(
        self, tenant_id: TenantId, event_id: CareEventId, limit: int | None = None
    ) -> tuple[CareEventLink, ...]: ...

    def add_follow_up_handover(self, handover: FollowUpHandover) -> None: ...

    def add_lab_result(self, lab_result: LabResult) -> None: ...

    def list_effective_lab_results_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        max_measured_on: date,
        page: int,
        page_size: int,
    ) -> tuple[tuple[LabResult, ...], int]: ...

    def get_latest_lab_result_by_series(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        series_id: LabResultSeriesId,
    ) -> LabResult | None: ...

    def has_active_lab_result_for_item_on_date(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        store_id: StoreId,
        item_name_normalized: str,
        measured_on: date,
        *,
        exclude_series_id: LabResultSeriesId | None = None,
    ) -> bool: ...

    def count_lab_results_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int: ...

    def add_prescription_audit(self, audit: PrescriptionAudit) -> None: ...

    def add_prescription_inquiry(self, inquiry: PrescriptionInquiry) -> None: ...

    def get_prescription_audit_by_id(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        audit_id: PrescriptionAuditId,
    ) -> PrescriptionAudit | None: ...

    def get_prescription_audit_by_event(
        self,
        tenant_id: TenantId,
        event_id: CareEventId,
    ) -> PrescriptionAudit | None: ...

    def list_prescription_audits_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[tuple[PrescriptionAudit, str, str], ...], int]: ...

    def list_prescription_inquiries_for_audits(
        self,
        tenant_id: TenantId,
        audit_ids: Sequence[PrescriptionAuditId],
        *,
        actual_until: AwareDatetime,
    ) -> dict[PrescriptionAuditId, tuple[PrescriptionInquiry, ...]]: ...

    def count_prescription_audits_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
        *,
        actual_until: AwareDatetime,
    ) -> int: ...

    def add_remaining_medication(self, status: RemainingMedicationStatus) -> None: ...

    def get_remaining_medication_by_event(
        self,
        tenant_id: TenantId,
        event_id: CareEventId,
    ) -> RemainingMedicationStatus | None: ...

    def list_remaining_medications_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[tuple[RemainingMedicationStatus, str, str, AwareDatetime], ...], int]: ...

    def count_remaining_medications_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
        *,
        actual_until: AwareDatetime,
    ) -> int: ...

    def unlink_event_nsips_source(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        event_id: CareEventId,
    ) -> None: ...

    def get_event_source_receipt_id(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> str | None: ...


class MedicationHistoryStoreRecord(Protocol):
    """薬歴の認可判定に必要な店舗アクセス記録の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...

    @property
    def tenant_id(self) -> TenantId: ...

    @property
    def name(self) -> str: ...

    @property
    def brand_name(self) -> str | None: ...

    @property
    def business_status(self) -> str: ...

    @property
    def closed_store_view_enabled(self) -> bool: ...

    @property
    def system_input_status(self) -> str: ...


class MedicationHistoryPermission(Protocol):
    """薬歴の認可判定に必要な操作権限の最小契約。"""

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def operation(self) -> str: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class MedicationHistoryAuditLogId(Protocol):
    """薬歴から追記する包括監査ログの識別子の最小契約。"""

    @property
    def value(self) -> str: ...


class MedicationHistoryAuditLog(Protocol):
    """薬歴から追記する包括監査ログの最小契約。"""

    @property
    def id(self) -> MedicationHistoryAuditLogId: ...

    @property
    def tenant_id(self) -> TenantId: ...

    @property
    def actor_user_id(self) -> UserId: ...

    @property
    def operation_type(self) -> str: ...

    @property
    def resource_type(self) -> str: ...

    @property
    def outcome(self) -> str: ...

    @property
    def occurred_at(self) -> AwareDatetime: ...

    @property
    def on_behalf_of_user_id(self) -> UserId | None: ...

    @property
    def resource_id(self) -> str | None: ...

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def patient_id(self) -> str | None: ...

    @property
    def before_summary(self) -> Mapping[str, object] | None: ...

    @property
    def after_summary(self) -> Mapping[str, object] | None: ...

    @property
    def anomaly_flags(self) -> tuple[str, ...]: ...


@dataclass(frozen=True, slots=True)
class MedicationHistoryAuditEntry:
    """薬歴から追記する包括監査ログの記録値（Infrastructure で AuditLog へ変換する）。"""

    id: AuditLogId
    tenant_id: TenantId
    actor_user_id: UserId
    operation_type: AuditOperationTypeLiteral
    resource_type: str
    outcome: AuditOutcomeLiteral
    occurred_at: AwareDatetime
    on_behalf_of_user_id: UserId | None = None
    resource_id: str | None = None
    store_id: StoreId | None = None
    patient_id: str | None = None
    before_summary: Mapping[str, object] | None = None
    after_summary: Mapping[str, object] | None = None
    anomaly_flags: tuple[AuditAnomalyTypeLiteral, ...] = ()


class MedicationHistoryUserAffiliation(Protocol):
    """薬歴の主体解決・代行入力判定に必要なユーザー所属の最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


class MedicationHistoryUser(Protocol):
    """薬歴の主体解決・代行入力判定に必要なユーザーの最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> MedicationHistoryUserAffiliation: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


@dataclass(frozen=True, slots=True)
class MedicationHistoryActorContext:
    """薬歴操作の主体解決結果（法人・法人権限・管理店舗）。"""

    user: MedicationHistoryUser
    tenant_id: TenantId
    is_corp_admin: bool
    is_corp_viewer: bool
    managed_store_ids: frozenset[str]


class MedicationHistoryRoleAssignment(Protocol):
    """薬歴の主体解決に必要なロール付与の最小契約。"""

    @property
    def role(self) -> str: ...

    @property
    def scope(self) -> MedicationHistoryUserAffiliation: ...


class MedicationHistoryRoleAssignmentRepository(Protocol):
    """薬歴の主体解決に必要なロール付与の最小契約。"""

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[MedicationHistoryRoleAssignment]: ...


class MedicationHistoryStoreAdminGrant(Protocol):
    """薬歴の主体解決に必要な店舗管理者付与の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...


class MedicationHistoryUserRepository(Protocol):
    """薬歴の主体解決・代行入力判定に必要なユーザーの最小契約。"""

    def get_by_id(self, user_id: UserId) -> MedicationHistoryUser | None: ...


class MedicationHistoryTenantAccessRepository(Protocol):
    """薬歴の認可・監査に必要な法人アクセスの最小契約。"""

    def get_store_access_record(self, store_id: StoreId) -> MedicationHistoryStoreRecord | None: ...

    def list_tenant_stores(
        self, tenant_id: TenantId
    ) -> tuple[MedicationHistoryStoreRecord, ...]: ...

    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]: ...

    def store_access_mode(self, record: MedicationHistoryStoreRecord) -> StoreAccessModeLiteral: ...

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> MedicationHistoryPermission | None: ...

    def list_active_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[MedicationHistoryPermission, ...]: ...

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[MedicationHistoryStoreAdminGrant, ...]: ...

    def add_comprehensive_audit_log(self, log: MedicationHistoryAuditLog) -> None: ...


class MedicationHistoryUnitOfWork(Protocol):
    """薬歴の変更と認可条件を同じトランザクションで確定する境界。"""

    @property
    def medication_history(self) -> MedicationHistoryRepository: ...

    @property
    def tenant_access(self) -> MedicationHistoryTenantAccessRepository: ...

    @property
    def users(self) -> MedicationHistoryUserRepository: ...

    @property
    def role_assignments(self) -> MedicationHistoryRoleAssignmentRepository: ...

    def has_active_insurance_pharmacist_qualification(
        self, tenant_id: TenantId, user_id: UserId, now: AwareDatetime
    ) -> bool: ...

    def commit(self) -> None: ...

    def nested_transaction(self) -> AbstractContextManager[None]: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


type MedicationHistoryFactory = Callable[[], MedicationHistoryUnitOfWork]
