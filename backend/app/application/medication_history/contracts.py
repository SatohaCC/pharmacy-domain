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


@dataclass(frozen=True, slots=True)
class PatientHistoryView:
    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    events: tuple[EventView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class PersonalSettingsView:
    history_order: PersonalOrder


class MedicationHistoryPort(Protocol):
    def read_patient(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str
    ) -> PatientHistoryView: ...
    def create_event(
        self, actor_id: str, tenant_id: str, store_id: str, data: NewEventInput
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
