"""薬歴と設定の公開入出力。"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

type NsipsPolicy = Literal["reopen", "keep_completed"]
type PersonalOrder = Literal["newest_first", "oldest_first"]


@dataclass(frozen=True, slots=True)
class SettingsInput:
    version: str | None
    checklists: dict[str, tuple[str, ...]]
    nsips_change_policy: NsipsPolicy | None


@dataclass(frozen=True, slots=True)
class EventTypeView:
    id: str
    name: str
    custom: bool
    active: bool


@dataclass(frozen=True, slots=True)
class SettingsView:
    local: SettingsInput
    inherited: SettingsInput | None
    event_types: tuple[EventTypeView, ...]


@dataclass(frozen=True, slots=True)
class ResolvedSettingsView:
    corporation_version: str | None
    store_version: str | None
    checklist: tuple[str, ...]
    nsips_change_policy: NsipsPolicy


@dataclass(frozen=True, slots=True)
class NewEventInput:
    patient_id: str
    event_type_id: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class DraftInput:
    version: int
    entries: dict[str, str] = field(repr=False)
    on_behalf_of_user_id: str | None = None


@dataclass(frozen=True, slots=True)
class EventVersion:
    id: str
    version: int


@dataclass(frozen=True, slots=True)
class EventView:
    id: str
    store_id: str
    event_type_id: str
    event_type_name: str
    occurred_at: datetime
    version: int
    settings: ResolvedSettingsView
    draft: dict[str, str] | None = field(repr=False)
    author_id: str | None
    confirmed_by: str | None
    confirmed_at: datetime | None
    draft_on_behalf_of_user_id: str | None = None
    nsips_receipt_version: int | None = None
    reopen_pending: bool = False
    nsips_change_visible: bool = False


@dataclass(frozen=True, slots=True)
class PatientHistoryView:
    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    events: tuple[EventView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class PersonalSettingsView:
    history_order: PersonalOrder


type RevisionKindInput = Literal["addendum", "correction"]
type RelationTypeInput = Literal["related", "follow_up_source"]


@dataclass(frozen=True, slots=True)
class RevisionInput:
    kind: RevisionKindInput
    entries: dict[str, str] = field(repr=False)
    reason: str = field(repr=False)
    base_version: int = 1


@dataclass(frozen=True, slots=True)
class RevisionView:
    id: str
    event_id: str
    store_id: str
    author_id: str
    kind: RevisionKindInput
    reason: str = field(repr=False)
    before_entries: dict[str, str] = field(repr=False)
    entries: dict[str, str] = field(repr=False)
    recorded_at: datetime
    base_event_version: int = 1
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class NsipsChangeInput:
    receipt_version: int
    base_version: int


@dataclass(frozen=True, slots=True)
class NsipsRecompleteInput:
    receipt_version: int
    base_version: int


@dataclass(frozen=True, slots=True)
class NsipsStateView:
    receipt_version: int | None
    reopen_pending: bool
    change_visible: bool
    version: int


@dataclass(frozen=True, slots=True)
class EventLinkInput:
    source_event_id: str
    target_event_id: str
    relation_type: RelationTypeInput


@dataclass(frozen=True, slots=True)
class EventLinkView:
    id: str
    source_event_id: str
    target_event_id: str
    relation_type: RelationTypeInput
    registered_by: str
    registered_at: datetime


@dataclass(frozen=True, slots=True)
class FollowUpHandoverInput:
    source_event_id: str
    receiving_store_id: str
    event_type_id: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class FollowUpHandoverView:
    record_id: str
    source_event_id: str
    source_store_id: str
    receiving_store_id: str
    receiving_event_id: str


class MedicationHistoryPort(Protocol):
    def read_patient(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str
    ) -> PatientHistoryView: ...
    def create_event(
        self, actor_id: str, tenant_id: str, store_id: str, data: NewEventInput
    ) -> EventVersion: ...
    def import_reception(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str, payload: str
    ) -> EventVersion: ...
    def record_draft(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: DraftInput
    ) -> EventVersion: ...
    def confirm(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        version: int,
        acknowledge_missing: bool,
    ) -> EventVersion: ...

    def get_settings(self, actor_id: str, tenant_id: str, store_id: str | None) -> SettingsView: ...
    def set_settings(
        self, actor_id: str, tenant_id: str, store_id: str | None, data: SettingsInput
    ) -> SettingsView: ...
    def add_event_type(self, actor_id: str, tenant_id: str, name: str) -> EventTypeView: ...
    def stop_event_type(self, actor_id: str, tenant_id: str, event_type_id: str) -> None: ...

    def get_personal(self, actor_id: str, tenant_id: str) -> PersonalSettingsView: ...
    def set_personal(
        self, actor_id: str, tenant_id: str, order: PersonalOrder
    ) -> PersonalSettingsView: ...

    def create_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: RevisionInput
    ) -> RevisionView: ...
    def confirm_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, revision_id: str
    ) -> RevisionView: ...
    def list_revisions(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[RevisionView, ...]: ...

    def record_nsips_change(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: NsipsChangeInput
    ) -> NsipsStateView: ...
    def reconfirm_nsips_difference(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        data: NsipsRecompleteInput,
    ) -> NsipsStateView: ...

    def register_event_link(
        self, actor_id: str, tenant_id: str, store_id: str, data: EventLinkInput
    ) -> EventLinkView: ...
    def list_event_links(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[EventLinkView, ...]: ...

    def handover_follow_up(
        self,
        actor_id: str,
        tenant_id: str,
        receiving_store_id: str,
        data: FollowUpHandoverInput,
    ) -> FollowUpHandoverView: ...
