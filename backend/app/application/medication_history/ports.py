"""薬歴と設定の保存境界。"""

from collections.abc import Callable, Sequence
from datetime import date
from typing import Protocol, Self

from app.application.staff.ports import StaffQualificationsUnitOfWork
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import (
    CareEvent,
    CareEventLink,
    CustomEventType,
    FollowUpHandover,
    MedicationRevision,
)
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
    MedicationRevisionId,
)
from app.domain.medication_history.value_objects import (
    CareSettings,
    ClinicalProfile,
    DailyProgressStatus,
    HistoryOrder,
    NsipsDifferenceConfirmation,
    PatientSex,
)
from app.domain.store.identifiers import StoreId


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


class MedicationHistoryUnitOfWork(StaffQualificationsUnitOfWork, Protocol):
    @property
    def medication_history(self) -> MedicationHistoryRepository: ...
    def __enter__(self) -> Self: ...


type MedicationHistoryFactory = Callable[[], MedicationHistoryUnitOfWork]
