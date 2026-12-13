"""店舗を起点とする薬歴の取得・変更と設定管理。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC
from types import MappingProxyType

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.medication_history.contracts import (
    DraftInput,
    EventTypeView,
    EventVersion,
    EventView,
    NewEventInput,
    PatientHistoryView,
    PersonalOrder,
    PersonalSettingsView,
    ResolvedSettingsView,
    SettingsInput,
    SettingsView,
)
from app.application.medication_history.ports import (
    MedicationHistoryFactory,
    MedicationHistoryUnitOfWork,
)
from app.application.tenant_access.service import (
    _ActorContext,
    _require_corp_admin,
    _resolve_actor,
    _store_access_mode,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.model import (
    COMMON_EVENT_TYPES,
    CareEvent,
    CareEventId,
    CarePatientId,
    CareSettings,
    CheckItem,
    CustomEventType,
    EventTypeName,
    HistoryOrder,
    MedicationDraft,
    NsipsChangePolicy,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME
from app.domain.tenant_access.entities import AuditLog, is_off_hours_jst
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import (
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
    StoreAccessMode,
    TenantOperation,
)


def _deny() -> ApplicationAuthorizationError:
    return ApplicationAuthorizationError("指定された操作を行う権限がありません。")


def _require_store(
    uow: MedicationHistoryUnitOfWork,
    ctx: _ActorContext,
    store: StoreId,
    operation: TenantOperation,
    now: AwareDatetime,
) -> None:
    record = uow.tenant_access.get_store_access_record(store)
    if (
        record is None
        or record.tenant_id != ctx.tenant_id
        or not operation.is_allowed_in_store_mode(_store_access_mode(record))
    ):
        raise _deny()
    if operation == TenantOperation.STORE_SETTINGS_MANAGE:
        if ctx.is_corp_admin:
            return
        if store.value not in ctx.managed_store_ids:
            raise _deny()
    _require_permission(uow, ctx, operation, store, now)


def _require_permission(
    uow: MedicationHistoryUnitOfWork,
    ctx: _ActorContext,
    operation: TenantOperation,
    store: StoreId | None,
    now: AwareDatetime,
) -> None:
    perm = uow.tenant_access.get_active_permission(ctx.tenant_id, ctx.user.id, operation, store)
    if perm is None or not perm.is_active_at(now):
        raise _deny()


def _require_insurance_pharmacist(
    uow: MedicationHistoryUnitOfWork, ctx: _ActorContext, now: AwareDatetime
) -> None:
    staff = uow.staff.get_by_user(CorporationId(ctx.tenant_id.value), ctx.user.id)
    today = now.value.astimezone(JAPAN_TIME).date()
    if staff is None or not any(
        row.aggregate.kind.value == "保険薬剤師" and row.aggregate.period.contains(today)
        for row in uow.qualifications.latest(staff.id, now)
    ):
        raise _deny()


def _event_view(event: CareEvent) -> EventView:
    draft = event.draft
    settings = event.settings
    return EventView(
        id=event.id.value,
        store_id=event.store_id.value,
        event_type_id=event.event_type_id,
        event_type_name=event.event_type_name,
        occurred_at=event.occurred_at.value,
        version=event.version,
        settings=ResolvedSettingsView(
            settings.corporation_version,
            settings.store_version,
            tuple(item.value for item in settings.checklist),
            settings.nsips_change_policy.value,
        ),
        draft={item.value: value for item, value in draft.entries.items()} if draft else None,
        author_id=draft.author_id.value if draft else None,
        confirmed_by=event.confirmed_by.value if event.confirmed_by else None,
        confirmed_at=event.confirmed_at.value if event.confirmed_at else None,
        draft_on_behalf_of_user_id=(
            draft.on_behalf_of_user_id.value
            if draft and draft.on_behalf_of_user_id is not None
            else None
        ),
    )


def _settings_input(settings: CareSettings) -> SettingsInput:
    return SettingsInput(
        settings.version,
        {key: tuple(item.value for item in items) for key, items in settings.checklists.items()},
        settings.nsips_change_policy.value if settings.nsips_change_policy else None,
    )


def _event_types(uow: MedicationHistoryUnitOfWork, ctx: _ActorContext) -> tuple[EventTypeView, ...]:
    return (
        *(EventTypeView(key, name, False, True) for key, name in COMMON_EVENT_TYPES.items()),
        *(
            EventTypeView(item.id, item.name.value, True, item.active)
            for item in uow.medication_history.list_custom_event_types(ctx.tenant_id)
        ),
    )


def _settings_view(
    uow: MedicationHistoryUnitOfWork, ctx: _ActorContext, store: StoreId | None
) -> SettingsView:
    repo = uow.medication_history
    return SettingsView(
        _settings_input(repo.get_settings(ctx.tenant_id, store)),
        _settings_input(repo.get_settings(ctx.tenant_id, None)) if store is not None else None,
        _event_types(uow, ctx),
    )


def _require_settings_access(
    uow: MedicationHistoryUnitOfWork,
    ctx: _ActorContext,
    store: StoreId | None,
    now: AwareDatetime,
) -> None:
    if store is None:
        _require_corp_admin(ctx)
    else:
        _require_store(uow, ctx, store, TenantOperation.STORE_SETTINGS_MANAGE, now)


def _require_event(
    uow: MedicationHistoryUnitOfWork, ctx: _ActorContext, store: StoreId, event_id: str
) -> CareEvent:
    event = uow.medication_history.get_event(ctx.tenant_id, store, CareEventId.parse(event_id))
    if event is None:
        raise ApplicationNotFoundError("対象のイベントが見つかりません。")
    return event


class MedicationHistoryService:
    """法人・店舗・患者の境界内で薬歴を扱う。"""

    def __init__(self, uow: MedicationHistoryFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    @contextmanager
    def _operation(
        self, actor_id: str, tenant_id: str
    ) -> Iterator[tuple[MedicationHistoryUnitOfWork, _ActorContext, AwareDatetime]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                store_names = uow.tenant_access.list_tenant_store_names(TenantId.parse(tenant_id))
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                yield uow, ctx, now
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def read_patient(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str
    ) -> PatientHistoryView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, TenantOperation.MEDICATION_HISTORY_READ, now)
            patient = CarePatientId.parse(patient_id)
            repo = uow.medication_history
            profile = repo.get_profile(ctx.tenant_id, patient)
            if profile is None:
                raise ApplicationNotFoundError("対象の患者が見つかりません。")
            visible_stores = tuple(
                row.store_id
                for row in uow.tenant_access.list_tenant_stores(ctx.tenant_id)
                if _store_access_mode(row) != StoreAccessMode.DENIED
            )
            newest_first = (
                repo.get_personal_order(ctx.tenant_id, ctx.user.id) == HistoryOrder.NEWEST_FIRST
            )
            events = sorted(
                repo.list_events(ctx.tenant_id, patient, visible_stores),
                key=lambda item: (item.occurred_at, item.id.value),
                reverse=newest_first,
            )
            uow.tenant_access.add_comprehensive_audit_log(
                AuditLog(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type=AuditOperationType.READ,
                    resource_type="patient_history",
                    resource_id=patient.value,
                    store_id=store,
                    patient_id=patient.value,
                    outcome=AuditOutcome.SUCCESS,
                    after_summary={"event_count": len(events)},
                    anomaly_flags=(
                        (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else ()
                    ),
                    occurred_at=now,
                )
            )
            uow.commit()
            return PatientHistoryView(
                profile.allergies, profile.adverse_reactions, tuple(map(_event_view, events))
            )

    def create_event(
        self, actor_id: str, tenant_id: str, store_id: str, data: NewEventInput
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, TenantOperation.MEDICATION_HISTORY_WRITE, now)
            patient = CarePatientId.parse(data.patient_id)
            repo = uow.medication_history
            if repo.get_profile(ctx.tenant_id, patient) is None:
                raise ApplicationNotFoundError("対象の患者が見つかりません。")
            event_type = next(
                (
                    item
                    for item in _event_types(uow, ctx)
                    if item.active and item.id == data.event_type_id
                ),
                None,
            )
            if event_type is None:
                raise ApplicationValidationError("利用可能なイベント種別を指定してください。")
            settings = repo.get_settings(ctx.tenant_id, None).resolve(
                repo.get_settings(ctx.tenant_id, store), event_type.id
            )
            event = CareEvent(
                CareEventId(self._ids.new_id()),
                ctx.tenant_id,
                patient,
                store,
                event_type.id,
                event_type.name,
                AwareDatetime(data.occurred_at),
                now,
                ctx.user.id,
                settings,
            )
            repo.add_event(event)
            uow.tenant_access.add_comprehensive_audit_log(
                AuditLog(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type=AuditOperationType.CREATE,
                    resource_type="care_event",
                    resource_id=event.id.value,
                    store_id=store,
                    patient_id=patient.value,
                    outcome=AuditOutcome.SUCCESS,
                    after_summary={"event_type_id": event.event_type_id, "version": event.version},
                    anomaly_flags=(
                        (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else ()
                    ),
                    occurred_at=now,
                )
            )
            uow.commit()
            return EventVersion(event.id.value, event.version)

    def record_draft(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: DraftInput
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, TenantOperation.MEDICATION_HISTORY_WRITE, now)
            event = _require_event(uow, ctx, store, event_id)
            on_behalf_of_uid: UserId | None = None
            if data.on_behalf_of_user_id is not None:
                on_behalf_of_uid = UserId.parse(data.on_behalf_of_user_id)
                behalf_user = uow.users.get_by_id(on_behalf_of_uid)
                if behalf_user is None or behalf_user.affiliation.tenant_id != ctx.tenant_id:
                    raise ApplicationValidationError(
                        "代行入力の対象者は同一法人のアカウントを指定してください。",
                        code="INVALID_PROXY_TARGET",
                    )
            before_summary: dict[str, object] | None = (
                {
                    "version": event.version,
                    "entry_count": len(event.draft.entries),
                    "on_behalf_of_user_id": event.draft.on_behalf_of_user_id.value
                    if event.draft.on_behalf_of_user_id
                    else None,
                }
                if event.draft is not None
                else None
            )
            entries = {CheckItem(item): text for item, text in data.entries.items()}
            event = event.record_draft(
                MedicationDraft(
                    ctx.user.id,
                    MappingProxyType(entries),
                    on_behalf_of_user_id=on_behalf_of_uid,
                ),
                data.version,
            )
            uow.medication_history.update_event(event)
            uow.tenant_access.add_comprehensive_audit_log(
                AuditLog(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    on_behalf_of_user_id=on_behalf_of_uid,
                    operation_type=AuditOperationType.UPDATE,
                    resource_type="care_event_draft",
                    resource_id=event.id.value,
                    store_id=store,
                    patient_id=event.patient_id.value,
                    outcome=AuditOutcome.SUCCESS,
                    before_summary=before_summary,
                    after_summary={
                        "version": event.version,
                        "entry_count": len(entries),
                        "is_proxy": on_behalf_of_uid is not None,
                    },
                    anomaly_flags=(
                        (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else ()
                    ),
                    occurred_at=now,
                )
            )
            uow.commit()
            return EventVersion(event.id.value, event.version)

    def confirm(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        version: int,
        acknowledge_missing: bool,
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, TenantOperation.MEDICATION_HISTORY_CONFIRM, now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            before_version = event.version
            proxy_uid = event.draft.on_behalf_of_user_id if event.draft is not None else None
            event = event.confirm(ctx.user.id, now, version, acknowledge_missing)
            uow.medication_history.update_event(event)
            uow.tenant_access.add_comprehensive_audit_log(
                AuditLog(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    on_behalf_of_user_id=proxy_uid if proxy_uid != ctx.user.id else None,
                    operation_type=AuditOperationType.CONFIRM,
                    resource_type="care_event",
                    resource_id=event.id.value,
                    store_id=store,
                    patient_id=event.patient_id.value,
                    outcome=AuditOutcome.SUCCESS,
                    before_summary={"version": before_version, "confirmed": False},
                    after_summary={"version": event.version, "confirmed": True},
                    anomaly_flags=(
                        (AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else ()
                    ),
                    occurred_at=now,
                )
            )
            uow.commit()
            return EventVersion(event.id.value, event.version)

    def get_settings(self, actor_id: str, tenant_id: str, store_id: str | None) -> SettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id) if store_id is not None else None
            if store is None:
                if not (ctx.is_corp_admin or ctx.is_corp_viewer):
                    _require_corp_admin(ctx)
            elif ctx.is_corp_viewer:
                record = uow.tenant_access.get_store_access_record(store)
                if (
                    record is None
                    or record.tenant_id != ctx.tenant_id
                    or _store_access_mode(record) == StoreAccessMode.DENIED
                ):
                    raise _deny()
            else:
                _require_settings_access(uow, ctx, store, now)
            return _settings_view(uow, ctx, store)

    def set_settings(
        self, actor_id: str, tenant_id: str, store_id: str | None, data: SettingsInput
    ) -> SettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id) if store_id is not None else None
            _require_settings_access(uow, ctx, store, now)
            current = uow.medication_history.get_settings(ctx.tenant_id, store)
            if current.version != data.version:
                raise ApplicationConflictError(
                    "設定が更新されています。再読込してから保存してください。"
                )
            known = {item.id for item in _event_types(uow, ctx)}
            if not data.checklists.keys() <= known:
                raise ApplicationValidationError(
                    "自法人で定義されたイベント種別を指定してください。"
                )
            settings = CareSettings(
                self._ids.new_id(),
                MappingProxyType(
                    {
                        key: tuple(CheckItem.parse(item) for item in items)
                        for key, items in data.checklists.items()
                    }
                ),
                NsipsChangePolicy(data.nsips_change_policy) if data.nsips_change_policy else None,
            )
            uow.medication_history.add_settings(ctx.tenant_id, store, settings, ctx.user.id, now)
            view = _settings_view(uow, ctx, store)
            uow.commit()
            return view

    def add_event_type(self, actor_id: str, tenant_id: str, name: str) -> EventTypeView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, _):
            _require_corp_admin(ctx)
            display_name = EventTypeName.parse(name)
            if any(item.name == display_name.value for item in _event_types(uow, ctx)):
                raise ApplicationConflictError("このイベント種別名は登録済みです。")
            item = CustomEventType(self._ids.new_id(), display_name, True)
            uow.medication_history.add_custom_event_type(ctx.tenant_id, item)
            uow.commit()
            return EventTypeView(item.id, display_name.value, True, item.active)

    def stop_event_type(self, actor_id: str, tenant_id: str, event_type_id: str) -> None:
        with self._operation(actor_id, tenant_id) as (uow, ctx, _):
            _require_corp_admin(ctx)
            item = next(
                (
                    item
                    for item in _event_types(uow, ctx)
                    if item.custom and item.id == event_type_id
                ),
                None,
            )
            if item is None:
                raise ApplicationNotFoundError("対象の独自イベント種別が見つかりません。")
            if item.active:
                uow.medication_history.stop_custom_event_type(ctx.tenant_id, item.id)
                uow.commit()

    def get_personal(self, actor_id: str, tenant_id: str) -> PersonalSettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            _require_permission(uow, ctx, TenantOperation.PERSONAL_SETTINGS_MANAGE, None, now)
            return PersonalSettingsView(
                uow.medication_history.get_personal_order(ctx.tenant_id, ctx.user.id).value
            )

    def set_personal(
        self, actor_id: str, tenant_id: str, order: PersonalOrder
    ) -> PersonalSettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            _require_permission(uow, ctx, TenantOperation.PERSONAL_SETTINGS_MANAGE, None, now)
            uow.medication_history.set_personal_order(
                ctx.tenant_id, ctx.user.id, HistoryOrder(order)
            )
            uow.commit()
            return PersonalSettingsView(order)
