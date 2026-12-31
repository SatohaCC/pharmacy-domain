"""店舗を起点とする薬歴の取得・変更と設定管理。"""

import hashlib
import secrets
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from heapq import nlargest, nsmallest
from itertools import batched
from types import MappingProxyType
from typing import Literal, NoReturn, cast

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.medication_history.contracts import (
    CareStatusFilterInput,
    CareStatusFilterItemView,
    CareStatusFilterResultView,
    ClinicalProfileSnapshotView,
    CorrectLabResultInput,
    DailyCareEventItemView,
    DailyCareEventsView,
    DailyProgressFilter,
    DisplaySettingsView,
    DraftInput,
    DrugMatchCategoryLiteral,
    DrugSearchInput,
    DrugSearchItemView,
    DrugSearchResultView,
    EventLinkInput,
    EventLinkView,
    EventTypeView,
    EventVersion,
    EventView,
    FollowUpHandoverInput,
    FollowUpHandoverView,
    FooterItemView,
    LabItemView,
    LabResultItemView,
    LabResultListView,
    MedicationEntryView,
    MedicationUsageCategoryLiteral,
    MedicationUsageHistoryItemView,
    MedicationUsageHistoryView,
    MedicationUsageSourceLiteral,
    NewEventInput,
    NsipsChangeInput,
    NsipsCsvImportView,
    NsipsCsvReceiptResult,
    NsipsImportFileView,
    NsipsImportStatusLiteral,
    NsipsOperationLiteral,
    NsipsRecompleteInput,
    NsipsStateView,
    PatientDetailProfileView,
    PatientDetailView,
    PatientEventInput,
    PatientHistoryView,
    PatientIdentityView,
    PatientListInput,
    PatientListItemView,
    PatientListResultView,
    PatientSearchInput,
    PatientSearchItemView,
    PatientSearchResultView,
    PersonalOrder,
    PersonalSettingsView,
    PrescriptionAuditItemView,
    PrescriptionAuditListView,
    PrescriptionInquiryInput,
    PrescriptionInquiryItemView,
    PrescriptionMatrixCellView,
    PrescriptionMatrixColumnView,
    PrescriptionMatrixRowView,
    PrescriptionMatrixView,
    ReferenceTimeKind,
    RegisterLabResultInput,
    RegisterPatientInput,
    RegisterPrescriptionAuditInput,
    RegisterRemainingMedicationInput,
    RemainingMedicationItemView,
    RemainingMedicationListView,
    ResolvedSettingsView,
    RevisionInput,
    RevisionView,
    SettingsInput,
    SettingsView,
    StoreMastersView,
    TextSearchInput,
    TextSearchItemView,
    TextSearchResultView,
    UpdatePatientProfileInput,
    nsips_import_file_id_context,
)
from app.application.medication_history.ports import (
    MedicationHistoryActorContext,
    MedicationHistoryAuditEntry,
    MedicationHistoryFactory,
    MedicationHistoryRepository,
    MedicationHistoryUnitOfWork,
)
from app.application.medication_history.reception import (
    CsvRowError,
    NsipsCsvParser,
    NsipsCsvReceipt,
    NsipsCsvValidationError,
    NsipsFileNameParser,
    ParsedNsipsCsv,
    ParsedNsipsFileName,
    ReceptionFileNameParser,
    ReceptionParser,
)
from app.application.store.contracts import format_pharmacy_name
from app.application.tenant_access.contracts import (
    AuditOperationTypeLiteral,
    TenantOperationLiteral,
    is_tenant_operation_allowed_in_store_mode,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME, is_off_hours_jst
from app.domain.medication_history.entities import (
    CareEvent,
    CareEventLink,
    CustomEventType,
    FollowUpHandover,
    LabResult,
    MedicationRevision,
    NsipsImportFile,
    PrescriptionAudit,
    PrescriptionInquiry,
    RemainingMedicationStatus,
)
from app.domain.medication_history.identifiers import (
    CareEventId,
    CareEventLinkId,
    CarePatientId,
    FollowUpRecordId,
    LabResultId,
    LabResultSeriesId,
    MedicationRevisionId,
    NsipsImportFileId,
    PrescriptionAuditId,
    PrescriptionInquiryId,
    RemainingMedicationStatusId,
)
from app.domain.medication_history.primitives import (
    CheckItem,
    EventTypeName,
    LabItemName,
    LabResultSource,
    LabResultUnit,
    NextConfirmationPlan,
    NsipsFailureReason,
    NsipsFileId,
    NsipsFileName,
    NsipsReceiptVersion,
    PrescriptionAuditNote,
    PrescriptionInquiryContent,
    PrescriptionInquiryResponse,
    RemainingMedicationQuantity,
    RemainingMedicationReason,
    RevisionReason,
)
from app.domain.medication_history.services import resolve_effective_entries
from app.domain.medication_history.value_objects import (
    COMMON_EVENT_TYPES,
    FOOTER_KEYS,
    AuditCheckStatus,
    CareEventRelationType,
    CareSettings,
    CareStatusFilter,
    ClinicalProfile,
    ClinicalProfileSnapshot,
    DailyProgressStatus,
    DrugMatchCategory,
    DrugNameQuery,
    FooterItem,
    HistoryOrder,
    LabItem,
    LabMeasuredValue,
    MedicationDraft,
    MedicationEntry,
    NsipsChangePolicy,
    NsipsDifferenceConfirmation,
    NsipsImportStatus,
    NsipsOperation,
    PatientListSortOrder,
    PatientNameQuery,
    PatientSex,
    RevisionKind,
    StoreMasters,
    TextSearchQuery,
    classify_concomitant_note_category,
    is_concomitant_note_key,
    is_remaining_medication_note_key,
    matches_patient_list_query,
    normalize_lab_item_name,
    normalize_patient_name_for_search,
    validate_footer,
)
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.identifiers import AuditLogId


def _text_search_period(data: TextSearchInput) -> tuple[AwareDatetime | None, AwareDatetime | None]:
    start, end = data.start_date, data.end_date
    if (
        start == date.min
        or end == date.max
        or (start is not None and end is not None and start > end)
    ):
        raise ApplicationValidationError(
            "検索できる期間内で、開始日は終了日以前の日付を指定してください。",
            code="INVALID_DATE_RANGE",
        )
    return (
        _jst_midnight_utc(start) if start is not None else None,
        _jst_midnight_utc(end + timedelta(days=1)) if end is not None else None,
    )


def _jst_midnight_utc(day: date) -> AwareDatetime:
    return AwareDatetime(datetime(day.year, day.month, day.day, tzinfo=JAPAN_TIME).astimezone(UTC))


def _matching_text_events(
    repo: MedicationHistoryRepository,
    tenant_id: TenantId,
    events: Sequence[CareEvent],
    query: TextSearchQuery,
    data: TextSearchInput,
) -> Iterator[tuple[CareEvent, Mapping[str, str]]]:
    # 全期間検索でも追記・訂正の取得に使う SQL パラメータ数を抑える。
    for batch in batched(events, 500, strict=False):
        revisions_by_event = repo.list_confirmed_revisions_for_events(
            tenant_id, [event.id for event in batch]
        )
        for event in batch:
            revisions = revisions_by_event.get(event.id, ())
            if data.author_id is not None and not (
                (event.draft is not None and event.draft.author_id.value == data.author_id)
                or any(revision.author_id.value == data.author_id for revision in revisions)
            ):
                continue
            entries = resolve_effective_entries(event, revisions)
            if query.matches(entries):
                yield event, entries


def _deny() -> ApplicationAuthorizationError:
    return ApplicationAuthorizationError("指定された操作を行う権限がありません。")


class _NsipsTargetNotFoundError(Exception):
    """内部制御例外: 更新・削除の対象となる適用済み登録を特定できない。"""


_NSIPS_TARGET_NOT_FOUND_MESSAGE = "更新対象の適用済み登録が見つかりません。"


def _nsips_target_not_found(import_file_id: str) -> ApplicationNotFoundError:
    return ApplicationNotFoundError(
        _NSIPS_TARGET_NOT_FOUND_MESSAGE,
        code="NSIPS_TARGET_RECEPTION_NOT_FOUND",
        details={"import_file_id": import_file_id},
    )


_NSIPS_SAFE_CONFLICT_MESSAGES = frozenset(
    {
        "同じ受付番号で異なる受付データが登録済みです。",
        "同じレセコン患者番号が別の患者に紐付いています。",
        "患者頭書きが見つかりません。",
    }
)


def _nsips_failure_reason(exc: ApplicationError) -> str:
    """失敗台帳へ残す安全な失敗理由（生データ・患者識別子を含めない固定文）。"""
    if exc.code == "NSIPS_TARGET_RECEPTION_NOT_FOUND":
        return _NSIPS_TARGET_NOT_FOUND_MESSAGE
    if isinstance(exc, ApplicationConflictError):
        if exc.message in _NSIPS_SAFE_CONFLICT_MESSAGES:
            return exc.message
        return "受付データの競合が発生しました。"
    if exc.code == "NSIPS_CSV_UNSUPPORTED_COLUMNS":
        return "CSVの列数が未登録のバージョンです。"
    if isinstance(exc, NsipsCsvValidationError):
        return "CSVの検証に失敗しました。"
    return "受付データの形式が正しくありません。"


def _nsips_failure_kind(exc: ApplicationError) -> Literal["validation", "conflict", "not_found"]:
    """失敗の再送可否を決める種別を返す（競合のみ再処理し他は保存結果を返す）。"""
    if isinstance(exc, ApplicationNotFoundError):
        return "not_found"
    if isinstance(exc, ApplicationConflictError):
        return "conflict"
    return "validation"


def _with_import_file_id(
    exc: NsipsCsvValidationError, import_file_id: str
) -> NsipsCsvValidationError:
    details = dict(exc.details)
    details["import_file_id"] = import_file_id
    return NsipsCsvValidationError(
        exc.message, code=exc.code, row_errors=exc.row_errors, details=details
    )


def _resolve_actor(
    uow: MedicationHistoryUnitOfWork,
    actor_id: str,
    tenant_id: str,
    now: AwareDatetime,
    store_names: dict[str, str],
) -> MedicationHistoryActorContext:
    """薬歴 Port の宣言契約だけから法人主体と管理者区分を解決する。"""
    parsed_tenant = TenantId.parse(tenant_id)
    actor = uow.users.get_by_id(UserId.parse(actor_id))

    def _scope_matches(scope_type: str, scope_tenant_id: TenantId | None) -> bool:
        return scope_type == "tenant" and scope_tenant_id == parsed_tenant

    if (
        actor is None
        or not actor.is_active_at(now)
        or not _scope_matches(actor.affiliation.scope_type, actor.affiliation.tenant_id)
    ):
        raise ApplicationAuthorizationError(
            "有効な法人アカウントが必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    active_roles = uow.role_assignments.list_active_for_user(actor.id, now)
    is_corp_admin = any(
        role.role == "tenant_admin" and _scope_matches(role.scope.scope_type, role.scope.tenant_id)
        for role in active_roles
    )
    is_corp_viewer = not is_corp_admin and any(
        role.role == "tenant_viewer" and _scope_matches(role.scope.scope_type, role.scope.tenant_id)
        for role in active_roles
    )
    grants = uow.tenant_access.list_active_store_admins_for_user(parsed_tenant, actor.id)
    managed_store_ids = frozenset(
        grant.store_id.value for grant in grants if grant.store_id.value in store_names
    )
    return MedicationHistoryActorContext(
        user=actor,
        tenant_id=parsed_tenant,
        is_corp_admin=is_corp_admin,
        is_corp_viewer=is_corp_viewer,
        managed_store_ids=managed_store_ids,
    )


def _require_corp_admin(ctx: MedicationHistoryActorContext) -> None:
    if not ctx.is_corp_admin:
        raise ApplicationAuthorizationError(
            "この操作には法人管理者権限が必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )


def _require_store(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    operation: TenantOperationLiteral,
    now: AwareDatetime,
) -> None:
    record = uow.tenant_access.get_store_access_record(store)
    if (
        record is None
        or record.tenant_id != ctx.tenant_id
        or not is_tenant_operation_allowed_in_store_mode(
            operation, uow.tenant_access.store_access_mode(record)
        )
    ):
        raise _deny()
    if operation == "store_settings_manage":
        if ctx.is_corp_admin:
            return
        if store.value not in ctx.managed_store_ids:
            raise _deny()
    _require_permission(uow, ctx, operation, store, now)


def _require_permission(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    operation: TenantOperationLiteral,
    store: StoreId | None,
    now: AwareDatetime,
) -> None:
    perm = uow.tenant_access.get_active_permission(ctx.tenant_id, ctx.user.id, operation, store)
    if perm is None or not perm.is_active_at(now):
        raise _deny()


def _require_insurance_pharmacist(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext, now: AwareDatetime
) -> None:
    if not uow.has_active_insurance_pharmacist_qualification(ctx.tenant_id, ctx.user.id, now):
        raise _deny()


_PRECAUTION_KEYS = frozenset({"継続的留意点", "前回継続的留意点"})


def _collect_event_statuses(
    repo: MedicationHistoryRepository,
    tenant_id: TenantId,
    events: Sequence[CareEvent],
    statuses: dict[CarePatientId, set[CareStatusFilter]],
    start: AwareDatetime,
    end: AwareDatetime,
) -> dict[CarePatientId, CareEventId]:
    """イベントを基準日時の降順で調べ、該当区分と患者ごとの最新の当日対象を得る。"""
    representatives: dict[CarePatientId, CareEventId] = {}
    for batch in batched(
        (event for event in events if event.patient_id in statuses), 500, strict=False
    ):
        revisions = repo.list_confirmed_revisions_for_events(
            tenant_id,
            [
                event.id
                for event in batch
                if not event.is_unexecuted_schedule
                and CareStatusFilter.ONGOING_PRECAUTION not in statuses[event.patient_id]
            ],
        )
        for event in batch:
            matched = statuses[event.patient_id]
            if event.is_unexecuted_schedule:
                matched.add(CareStatusFilter.FOLLOW_UP_TODAY)
                representatives.setdefault(event.patient_id, event.id)
                continue
            if start.value <= event.reference_at.value < end.value and (
                event.confirmed_at is None or event.reopen_pending
            ):
                matched.add(CareStatusFilter.UNCONFIRMED_TODAY)
                representatives.setdefault(event.patient_id, event.id)
            if CareStatusFilter.ONGOING_PRECAUTION not in matched:
                entries = resolve_effective_entries(event, revisions.get(event.id, ()))
                if any(entries.get(key, "").strip() for key in _PRECAUTION_KEYS):
                    matched.add(CareStatusFilter.ONGOING_PRECAUTION)
    return representatives


def _readable_store_names(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext, now: AwareDatetime
) -> dict[StoreId, str]:
    """店舗指定時と同じ直接閲覧権限、有効期間、店舗アクセスモードを適用する。"""
    operation: TenantOperationLiteral = "medication_history_read"
    granted = {
        permission.store_id
        for permission in uow.tenant_access.list_active_permissions_for_user(
            ctx.tenant_id, ctx.user.id
        )
        if permission.operation == operation and permission.is_active_at(now)
    }
    return {
        row.store_id: format_pharmacy_name(row.brand_name, row.name)
        for row in uow.tenant_access.list_tenant_stores(ctx.tenant_id)
        if row.store_id in granted
        and is_tenant_operation_allowed_in_store_mode(
            operation, uow.tenant_access.store_access_mode(row)
        )
    }


def _last_visit_date(events: Sequence[CareEvent], now: AwareDatetime) -> date | None:
    visit_dates = [
        ev.occurred_at.value.astimezone(JAPAN_TIME).date()
        for ev in events
        if not ev.is_unexecuted_schedule and ev.occurred_at.value <= now.value
    ]
    return max(visit_dates) if visit_dates else None


def _patient_identity_view(
    profile: ClinicalProfile, today_jst: date, last_visit: date | None
) -> PatientIdentityView:
    sex_value: PatientSex = profile.sex
    return PatientIdentityView(
        full_name=profile.full_name,
        full_name_kana=profile.full_name_kana,
        birth_date=profile.birth_date,
        age=profile.age_on(today_jst),
        sex=sex_value.value,
        last_visit_date=last_visit,
        public_ref=profile.public_ref,
    )


def _format_measure(value: Decimal | None) -> str | None:
    """身長・体重を API 表示用の固定小数文字列へ変換する。"""
    return format(value, "f") if value is not None else None


def _detail_profile_view(
    profile: ClinicalProfile, today_jst: date, last_visit: date | None
) -> PatientDetailProfileView:
    """患者詳細左カラム向けの頭書きビューを組み立てる。"""
    return PatientDetailProfileView(
        public_ref=profile.public_ref,
        full_name=profile.full_name,
        full_name_kana=profile.full_name_kana,
        birth_date=profile.birth_date,
        age=profile.age_on(today_jst),
        sex=profile.sex.value,
        last_visit_date=last_visit,
        height_cm=_format_measure(profile.height_cm),
        weight_kg=_format_measure(profile.weight_kg),
        address=profile.address,
        phone=profile.phone,
        allergies=profile.allergies,
        adverse_reactions=profile.adverse_reactions,
        concomitant_medications=tuple(
            _medication_entry_view(entry) for entry in profile.concomitant_medications
        ),
        has_ongoing_precaution=profile.has_ongoing_precaution,
        version=profile.version,
    )


_MAX_PATIENT_LIST_RESULTS = 1000


def _patient_list_items(
    repo: MedicationHistoryRepository,
    tenant: TenantId,
    stores: tuple[StoreId, ...],
    own_store: StoreId | None,
    now: AwareDatetime,
    data: PatientListInput,
) -> Iterator[PatientListItemView]:
    profiles = repo.list_profiles_for_search(
        tenant, visible_stores=stores, scope_store_id=None, birth_date=None, sex=None
    )
    patient_ids = (
        patient
        for patient, profile in profiles.items()
        if matches_patient_list_query(profile, data.patient_query)
    )
    today = now.value.astimezone(JAPAN_TIME).date()
    day_start = _jst_midnight_utc(today).value
    drug_query = normalize_patient_name_for_search(data.drug_query)
    text_query = (
        TextSearchQuery.parse(data.history_text_query) if data.history_text_query.strip() else None
    )

    for batch in batched(patient_ids, 500, strict=False):
        events_by_patient: dict[CarePatientId, list[CareEvent]] = defaultdict(list)
        events = repo.list_events_for_patients(tenant, batch, stores, actual_until=now)
        for event in events:
            events_by_patient[event.patient_id].append(event)
        revisions: dict[CareEventId, tuple[MedicationRevision, ...]] = {}
        for event_ids in batched(
            (event.id for event in events if event.confirmed_at is not None), 500, strict=False
        ):
            revisions.update(repo.list_confirmed_revisions_for_events(tenant, event_ids))

        for patient in batch:
            profile = profiles[patient]
            item = _patient_list_item(
                patient,
                profile,
                events_by_patient.get(patient, ()),
                revisions,
                own_store=own_store,
                today=today,
                day_start=day_start,
                data=data,
                drug_query=drug_query,
                text_query=text_query,
            )
            if item is not None:
                yield item


def _patient_list_item(
    patient: CarePatientId,
    profile: ClinicalProfile,
    events: Sequence[CareEvent],
    revisions: Mapping[CareEventId, tuple[MedicationRevision, ...]],
    *,
    own_store: StoreId | None,
    today: date,
    day_start: datetime,
    data: PatientListInput,
    drug_query: str,
    text_query: TextSearchQuery | None,
) -> PatientListItemView | None:
    dates = nlargest(2, (event.occurred_at.value.astimezone(UTC) for event in events))
    latest = dates[0] if dates else None
    if data.today_only and (latest is None or latest < day_start):
        return None
    unfinalized = any(event.progress_status != DailyProgressStatus.CONFIRMED for event in events)
    if data.unfinalized_only and not unfinalized:
        return None
    drug_match = not drug_query or any(
        entry.matches_normalized(drug_query) for entry in profile.concomitant_medications
    )
    text_match = text_query is None
    remaining = False
    for event in events:
        entries = resolve_effective_entries(event, revisions.get(event.id, ()))
        remaining = remaining or any(
            is_remaining_medication_note_key(key) and value.strip()
            for key, value in entries.items()
        )
        drug_match = (
            drug_match
            or any(entry.matches_normalized(drug_query) for entry in event.dispensed_medications)
            or any(
                is_concomitant_note_key(key)
                and drug_query in normalize_patient_name_for_search(value)
                for key, value in entries.items()
            )
        )
        if text_query is not None and not text_match:
            text_match = text_query.matches(entries)
        if remaining and drug_match and text_match:
            break
    if not (drug_match and text_match):
        return None
    return PatientListItemView(
        patient_id=patient.value,
        patient=_patient_identity_view(
            profile, today, latest.astimezone(JAPAN_TIME).date() if latest else None
        ),
        last_event_at=latest,
        previous_event_at=dates[1] if len(dates) > 1 else None,
        own_store_record_count=sum(event.store_id == own_store for event in events),
        has_unfinalized_entry=unfinalized,
        has_allergy_info=any(value.strip() for value in profile.allergies),
        has_remaining_medication_note=remaining,
        has_ongoing_precaution=profile.has_ongoing_precaution,
    )


def _patient_list_sort_key(
    item: PatientListItemView, order: PatientListSortOrder
) -> tuple[timedelta, str, str, str]:
    if order == PatientListSortOrder.PATIENT_ID_ASC:
        return timedelta(), "", "", item.patient_id
    elapsed = timedelta()
    if order == PatientListSortOrder.RECENT_VISIT_DESC:
        elapsed = (
            datetime.max.replace(tzinfo=UTC) - item.last_event_at
            if item.last_event_at is not None
            else timedelta.max
        )
    return (
        elapsed,
        normalize_patient_name_for_search(item.patient.full_name_kana),
        normalize_patient_name_for_search(item.patient.full_name),
        item.patient_id,
    )


def _has_previous_precaution(
    event: CareEvent,
    profile: ClinicalProfile,
    patient_events: Sequence[CareEvent],
) -> bool:
    """患者安全のため、確定済みだけでなく閲覧可能店舗の未確定下書きの継続的留意点も注意喚起対象にする。"""
    if profile.has_ongoing_precaution:
        return True
    target_ref = event.reference_at.value.astimezone(UTC)
    for past in patient_events:
        if past.id == event.id or past.is_unexecuted_schedule or past.draft is None:
            continue
        if past.occurred_at.value.astimezone(UTC) > target_ref:
            continue
        if any(
            item.value in _PRECAUTION_KEYS and text.strip()
            for item, text in past.draft.entries.items()
        ):
            return True
    return False


def _one_year_ago(target: date) -> date:
    """閏年 2/29 を考慮した前年同月日を返す。"""
    try:
        return target.replace(year=target.year - 1)
    except ValueError:
        return target.replace(year=target.year - 1, day=28)


def _receipt_content_hash(receipt: NsipsCsvReceipt) -> str:
    """同一受付の再送判定に使う正規化内容ハッシュを返す。"""
    parts = [
        receipt.receipt_id,
        receipt.received_at.isoformat(),
        receipt.rececon_patient_id,
        receipt.patient_name,
        receipt.patient_name_kana,
        receipt.birth_date.isoformat() if receipt.birth_date is not None else "",
        receipt.sex,
        receipt.insurance_symbol,
        receipt.insurance_number,
        receipt.address,
        receipt.institution_name,
        receipt.department_name,
        receipt.prescriber_name,
        receipt.prescription_date.isoformat() if receipt.prescription_date is not None else "",
    ]
    for drug in receipt.drugs:
        parts.extend(
            [
                drug.drug_code,
                drug.drug_name,
                drug.dosage,
                drug.dose_per_time,
                drug.frequency_per_day,
                drug.days,
                drug.dispensed_quantity,
            ]
        )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _medication_entry_view(entry: MedicationEntry) -> MedicationEntryView:
    return MedicationEntryView(
        brand_name=entry.brand_name,
        generic_name=entry.generic_name,
        ingredient_name=entry.ingredient_name,
        drug_code=entry.drug_code,
        dosage=entry.dosage,
        dose_per_time=entry.dose_per_time,
        frequency_per_day=entry.frequency_per_day,
        days=entry.days,
        dispensed_quantity=entry.dispensed_quantity,
    )


def _event_view(
    event: CareEvent,
    *,
    store_names: Mapping[str, str],
    now: AwareDatetime,
    confirmed_revisions: Sequence[MedicationRevision] = (),
) -> EventView:
    draft = event.draft
    settings = event.settings
    snapshot = event.clinical_profile_snapshot
    has_confirmed_revisions = bool(confirmed_revisions)
    effective_entries = (
        dict(resolve_effective_entries(event, confirmed_revisions))
        if (draft is not None or confirmed_revisions)
        else None
    )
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
        nsips_receipt_version=event.nsips_receipt_version,
        reopen_pending=event.reopen_pending,
        nsips_change_visible=event.nsips_change_visible,
        public_ref=event.public_ref,
        store_name=store_names.get(event.store_id.value, ""),
        scheduled_at=event.scheduled_at.value if event.scheduled_at is not None else None,
        progress_status=event.progress_status.value,
        is_future_scheduled=event.is_future_scheduled(now),
        dispensed_medications=tuple(
            _medication_entry_view(entry) for entry in event.dispensed_medications
        ),
        clinical_profile_snapshot=(
            ClinicalProfileSnapshotView(
                allergies=snapshot.allergies,
                adverse_reactions=snapshot.adverse_reactions,
                concomitant_medications=tuple(
                    _medication_entry_view(entry) for entry in snapshot.concomitant_medications
                ),
                has_ongoing_precaution=snapshot.has_ongoing_precaution,
                captured_at=snapshot.captured_at.value,
            )
            if snapshot is not None
            else None
        ),
        effective_entries=effective_entries,
        has_confirmed_revisions=has_confirmed_revisions,
    )


def _revision_view(revision: MedicationRevision) -> RevisionView:
    return RevisionView(
        revision.id.value,
        revision.event_id.value,
        revision.store_id.value,
        revision.author_id.value,
        revision.kind.value,
        revision.reason.value,
        {item.value: value for item, value in revision.before_entries.items()},
        {item.value: value for item, value in revision.entries.items()},
        revision.recorded_at.value,
        revision.base_event_version,
        revision.confirmed_by.value if revision.confirmed_by else None,
        revision.confirmed_at.value if revision.confirmed_at else None,
    )


def _link_view(link: CareEventLink) -> EventLinkView:
    return EventLinkView(
        link.id.value,
        link.source_event_id.value,
        link.target_event_id.value,
        link.relation_type.value,
        link.registered_by.value,
        link.registered_at.value,
    )


def _masters_view(masters: StoreMasters | None) -> StoreMastersView | None:
    if masters is None:
        return None
    return StoreMastersView(
        tuple(LabItemView(i.name, i.unit, i.low, i.high) for i in masters.lab_items),
        masters.questionnaire_items,
        masters.current_entry_fields,
    )


def _footer_view(
    footer: tuple[FooterItem, ...] | None,
) -> tuple[FooterItemView, ...] | None:
    if footer is None:
        return None
    return tuple(FooterItemView(item.key, item.visible) for item in footer)  # type: ignore[arg-type]


def _settings_input(settings: CareSettings) -> SettingsInput:
    return SettingsInput(
        settings.version,
        {key: tuple(item.value for item in items) for key, items in settings.checklists.items()},
        settings.nsips_change_policy.value if settings.nsips_change_policy else None,
        _masters_view(settings.masters),
        _footer_view(settings.footer_display),
    )


def _event_types(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext
) -> tuple[EventTypeView, ...]:
    return (
        *(EventTypeView(key, name, False, True) for key, name in COMMON_EVENT_TYPES.items()),
        *(
            EventTypeView(item.id, item.name.value, True, item.active)
            for item in uow.medication_history.list_custom_event_types(ctx.tenant_id)
        ),
    )


def _settings_view(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId | None,
) -> SettingsView:
    repo = uow.medication_history
    return SettingsView(
        _settings_input(repo.get_settings(ctx.tenant_id, store)),
        _settings_input(repo.get_settings(ctx.tenant_id, None)) if store is not None else None,
        _event_types(uow, ctx),
    )


def _require_settings_access(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId | None,
    now: AwareDatetime,
) -> None:
    if store is None:
        _require_corp_admin(ctx)
    else:
        _require_store(uow, ctx, store, "store_settings_manage", now)


def _require_store_settings_screen(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    now: AwareDatetime,
) -> None:
    """店舗設定画面は店舗管理者＋設定変更権限のみ。法人管理者単独は許可しない（#824 決定5）。

    他法人・不存在店舗は隠蔽404、自法人だが権限なしは403。
    """
    record = uow.tenant_access.get_store_access_record(store)
    if record is None or record.tenant_id != ctx.tenant_id:
        raise ApplicationNotFoundError("対象の店舗が見つかりません。")
    if uow.tenant_access.store_access_mode(record) != "full":
        raise _deny()
    if store.value not in ctx.managed_store_ids:
        raise _deny()
    _require_permission(uow, ctx, "store_settings_manage", store, now)


def _require_event(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    event_id: str,
) -> CareEvent:
    event = uow.medication_history.get_event(ctx.tenant_id, store, CareEventId.parse(event_id))
    if event is None:
        raise ApplicationNotFoundError("対象のイベントが見つかりません。")
    return event


def _require_tenant_store(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    *,
    conceal_denied_store: bool = False,
) -> None:
    """他法人店舗・不存在店舗を存在しないものとして隠す（患者詳細用）。

    `conceal_denied_store` の経路（残薬確認）では、閲覧契約のない閉店・休止等で
    アクセスモードがdeniedの店舗も403で存在を漏らさず隠蔽404にする。通常店舗の
    薬歴権限不足は後続の `_require_store` で403になるため区別される。
    """
    record = uow.tenant_access.get_store_access_record(store)
    if record is None or record.tenant_id != ctx.tenant_id:
        raise ApplicationNotFoundError("対象の患者が見つかりません。")
    if conceal_denied_store and uow.tenant_access.store_access_mode(record) == "denied":
        raise ApplicationNotFoundError("対象の患者が見つかりません。")


def _resolve_detail_patient(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext, patient_ref: str
) -> tuple[CarePatientId, ClinicalProfile]:
    """公開参照キーで患者を特定する。見つからなければ隠蔽404にする。"""
    found = uow.medication_history.get_profile_by_public_ref(ctx.tenant_id, patient_ref)
    if found is None:
        raise ApplicationNotFoundError("対象の患者が見つかりません。")
    return found


def _require_patient_visible(
    repo: MedicationHistoryRepository,
    tenant_id: TenantId,
    patient_id: CarePatientId,
    visible_stores: tuple[StoreId, ...],
    *,
    actual_until: AwareDatetime,
) -> None:
    """イベント・検査値・処方監査・残薬確認を合わせて患者可視性を判定する（全経路で共通）。

    閲覧可能店舗にイベントも検査値も処方監査も残薬確認もなく権限外店舗に記録がある患者は隠蔽404にし、
    記録が一切ない患者は可視として初回表示・初回登録を妨げない。
    処方監査の件数は一覧と同基準で未来監査日を除外し、残薬確認の件数は一覧と同基準で
    未来受付・未実施予定を除外する（actual_until上限）。
    """
    if repo.count_all_events_for_patient(tenant_id, patient_id, visible_stores) >= 1:
        return
    if repo.count_lab_results_for_patient(tenant_id, patient_id, visible_stores) >= 1:
        return
    if (
        repo.count_prescription_audits_for_patient(
            tenant_id, patient_id, visible_stores, actual_until=actual_until
        )
        >= 1
    ):
        return
    if (
        repo.count_remaining_medications_for_patient(
            tenant_id, patient_id, visible_stores, actual_until=actual_until
        )
        >= 1
    ):
        return
    if (
        repo.count_all_events_for_patient(tenant_id, patient_id) >= 1
        or repo.count_lab_results_for_patient(tenant_id, patient_id) >= 1
        or repo.count_prescription_audits_for_patient(
            tenant_id, patient_id, actual_until=actual_until
        )
        >= 1
        or repo.count_remaining_medications_for_patient(
            tenant_id, patient_id, actual_until=actual_until
        )
        >= 1
    ):
        raise ApplicationNotFoundError("対象の患者が見つかりません。")


def _lab_result_view(result: LabResult, store_names: Mapping[StoreId, str]) -> LabResultItemView:
    """検査値1行を公開ビューへ変換する（禁止識別子は含めない）。"""
    return LabResultItemView(
        id=result.id.value,
        series_id=result.series_id.value,
        revision=result.revision,
        store_id=result.store_id.value,
        store_name=store_names.get(result.store_id, ""),
        item_name=result.item_name.value,
        lab_item_name=result.lab_item_name,
        measured_value=result.measured_value.format_canonical(),
        unit=result.unit.value,
        measured_on=result.measured_on,
        source=result.source.value,
        correction_reason=(
            result.correction_reason.value if result.correction_reason is not None else None
        ),
        created_at=result.origin_created_at.value,
        recorded_at=result.recorded_at.value,
    )


def _prescription_inquiry_view(inquiry: PrescriptionInquiry) -> PrescriptionInquiryItemView:
    """疑義照会1行を公開ビューへ変換する（禁止識別子は含めない）。"""
    return PrescriptionInquiryItemView(
        id=inquiry.id.value,
        audit_id=inquiry.audit_id.value,
        inquired_at=inquiry.inquired_at.value,
        inquiry_content=inquiry.inquiry_content.value,
        response_content=(
            inquiry.response_content.value if inquiry.response_content is not None else None
        ),
        prescription_changed=inquiry.prescription_changed,
        recorded_at=inquiry.recorded_at.value,
    )


def _prescription_audit_view(
    audit: PrescriptionAudit,
    reception_ref: str,
    store_name: str,
    inquiries: tuple[PrescriptionInquiry, ...],
) -> PrescriptionAuditItemView:
    """処方監査1行を公開ビューへ変換する（禁止識別子は含めない）。"""
    return PrescriptionAuditItemView(
        id=audit.id.value,
        reception_ref=reception_ref,
        store_id=audit.store_id.value,
        store_name=store_name,
        audited_at=audit.audited_at.value,
        interaction_status=audit.interaction_status.value,
        duplication_status=audit.duplication_status.value,
        contraindication_status=audit.contraindication_status.value,
        confirmation_summary=audit.confirmation_summary.value,
        recorded_at=audit.recorded_at.value,
        inquiries=tuple(_prescription_inquiry_view(item) for item in inquiries),
    )


def _remaining_medication_view(
    status: RemainingMedicationStatus,
    reception_ref: str,
    reception_at: AwareDatetime,
    store_name: str,
) -> RemainingMedicationItemView:
    """残薬確認1行を公開ビューへ変換する（禁止識別子は含めない）。"""
    return RemainingMedicationItemView(
        id=status.id.value,
        reception_ref=reception_ref,
        reception_at=reception_at.value,
        store_id=status.store_id.value,
        store_name=store_name,
        confirmed=status.confirmed,
        has_remaining=status.has_remaining,
        remaining_quantity=(
            status.remaining_quantity.value if status.remaining_quantity is not None else None
        ),
        reason=status.reason.value if status.reason is not None else None,
        next_confirmation_plan=(
            status.next_confirmation_plan.value
            if status.next_confirmation_plan is not None
            else None
        ),
        recorded_at=status.recorded_at.value,
    )


def _resolve_remaining_reception(
    repo: MedicationHistoryRepository,
    tenant_id: TenantId,
    patient_id: CarePatientId,
    reception_ref: str,
    visible_stores: tuple[StoreId, ...],
) -> CareEvent:
    """残薬確認対象の受付を公開参照キーで解決する（他患者・権限外・不存在は隠蔽404）。

    未来受付・未実施予定はここでは隠蔽せず、店舗一致（403）の後に422で拒否する。
    """
    event = repo.get_event_by_public_ref(tenant_id, reception_ref)
    if event is None or event.patient_id != patient_id or event.store_id not in visible_stores:
        raise ApplicationNotFoundError("対象の患者が見つかりません。")
    return event


def _parse_audit_check_status(value: str) -> AuditCheckStatus:
    """確認結果の区分を検証する（対象解決と認可の後に呼び出す業務項目検証）。"""
    try:
        return AuditCheckStatus(value)
    except ValueError as exc:
        raise ApplicationValidationError("確認結果の区分が不正です。") from exc


# JSON 数値として安全に往復できる最大の整数（安全整数上限）。
_MAX_SAFE_PAGE_SIZE = 9007199254740991


def _normalize_prescription_audit_page_size(
    page_size: int | str,
) -> tuple[int, int | str]:
    """上限なし page_size を (実効件数, 応答値) へ正規化する。

    安全整数上限までは数値で返し、超える値や桁数が上限を超える十進文字列は
    整数変換せず十進文字列のまま正確に応答値へ保持する。実効件数は安全整数上限で
    頭打ちにするが、実際の総件数に対するページング結果は要求値が大きい範囲でも変わらない。
    """
    if isinstance(page_size, bool):
        raise ApplicationValidationError("ページ指定が不正です。")
    if isinstance(page_size, int):
        if page_size < 1:
            raise ApplicationValidationError("ページ指定が不正です。")
        if page_size <= _MAX_SAFE_PAGE_SIZE:
            return page_size, page_size
        try:
            return _MAX_SAFE_PAGE_SIZE, str(page_size)
        except ValueError as exc:
            raise ApplicationValidationError("ページ指定が不正です。") from exc
    if isinstance(page_size, str):
        if not page_size or not page_size.isascii() or not page_size.isdigit():
            raise ApplicationValidationError("ページ指定が不正です。")
        normalized = page_size.lstrip("0")
        if not normalized:
            raise ApplicationValidationError("ページ指定が不正です。")
        if len(normalized) > 16:
            return _MAX_SAFE_PAGE_SIZE, normalized
        value = int(normalized)
        if value <= _MAX_SAFE_PAGE_SIZE:
            return value, value
        return _MAX_SAFE_PAGE_SIZE, normalized
    raise ApplicationValidationError("ページ指定が不正です。")


def _build_prescription_inquiry(
    data: PrescriptionInquiryInput,
    *,
    audit_id: PrescriptionAuditId,
    tenant_id: TenantId,
    patient_id: CarePatientId,
    store_id: StoreId,
    recorded_by: UserId,
    recorded_at: AwareDatetime,
    new_id: PrescriptionInquiryId,
) -> PrescriptionInquiry:
    """疑義照会入力をドメインエンティティへ変換する（不正値はドメイン例外とする）。"""
    return PrescriptionInquiry(
        id=new_id,
        audit_id=audit_id,
        tenant_id=tenant_id,
        patient_id=patient_id,
        store_id=store_id,
        inquired_at=AwareDatetime.parse(data.inquired_at),
        inquiry_content=PrescriptionInquiryContent.parse(data.inquiry_content),
        response_content=(
            PrescriptionInquiryResponse.parse(data.response_content)
            if data.response_content is not None
            else None
        ),
        prescription_changed=data.prescription_changed,
        recorded_by=recorded_by,
        recorded_at=recorded_at,
    )


def _resolve_audit_reception(
    repo: MedicationHistoryRepository,
    tenant_id: TenantId,
    patient_id: CarePatientId,
    reception_ref: str,
    visible_stores: tuple[StoreId, ...],
    now: AwareDatetime,
) -> CareEvent:
    """監査対象の受付を公開参照キーで解決する（他患者・権限外・未来予定・不存在は隠蔽404）。"""
    event = repo.get_event_by_public_ref(tenant_id, reception_ref)
    if (
        event is None
        or event.patient_id != patient_id
        or event.store_id not in visible_stores
        or event.is_future_scheduled(now)
    ):
        raise ApplicationNotFoundError("対象の患者が見つかりません。")
    return event


def _tenant_store_names(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext
) -> dict[StoreId, str]:
    """同一テナントの全店舗名を店舗IDキーで返す（単件ビューの表示名解決用）。"""
    return {
        row.store_id: format_pharmacy_name(row.brand_name, row.name)
        for row in uow.tenant_access.list_tenant_stores(ctx.tenant_id)
    }


def _validate_lab_item_link(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    lab_item_name: str | None,
) -> str | None:
    """店舗マスタへの任意紐付けを実効マスタで検証する（未登録名は422）。"""
    if lab_item_name is None:
        return None
    linked = lab_item_name.strip()
    store_settings = uow.medication_history.get_settings(ctx.tenant_id, store)
    corp_settings = uow.medication_history.get_settings(ctx.tenant_id, None)
    masters = store_settings.masters or corp_settings.masters or StoreMasters()
    if linked not in {item.name for item in masters.lab_items}:
        raise ApplicationValidationError("店舗マスタに登録されていない検査項目です。")
    return linked


def _resolve_correction_lab_item_link(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    store: StoreId,
    current_lab_item_name: str | None,
    submitted_lab_item_name: str | None,
) -> str | None:
    """訂正時の紐付けを解決する（据置きはマスタ再検証をせず、解除・変更は検証する）。

    店舗マスタから項目が削除・改名されても、保存済みの紐付けをそのまま据置いて
    訂正できるようにする。紐付けの解除（None）と別名への変更は通常どおり検証する。
    """
    if submitted_lab_item_name is not None and submitted_lab_item_name.strip() == (
        current_lab_item_name
    ):
        return current_lab_item_name
    return _validate_lab_item_link(uow, ctx, store, submitted_lab_item_name)


def _parse_lab_result_fields(
    item_name: str,
    measured_value: Decimal,
    unit: str,
    source: str,
) -> tuple[LabItemName, LabMeasuredValue, LabResultUnit, LabResultSource]:
    """検査値入力をドメイン値へ変換する（前後空白は除去し、不正値はドメイン例外とする）。"""
    return (
        LabItemName.parse(item_name),
        LabMeasuredValue(measured_value),
        LabResultUnit.parse(unit),
        LabResultSource.parse(source),
    )


def _require_visible_event(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext, event_id: str
) -> CareEvent:
    """同一テナント内で店舗を問わずイベントを取得し、閉店店舗の記録は隠す。"""
    event = uow.medication_history.get_event_any_store(ctx.tenant_id, CareEventId.parse(event_id))
    if event is None:
        raise ApplicationNotFoundError("対象のイベントが見つかりません。")
    record = uow.tenant_access.get_store_access_record(event.store_id)
    if (
        record is None
        or record.tenant_id != ctx.tenant_id
        or uow.tenant_access.store_access_mode(record) == "denied"
    ):
        raise ApplicationNotFoundError("対象のイベントが見つかりません。")
    return event


def _require_confirmed(event: CareEvent) -> None:
    if event.confirmed_at is None:
        raise ApplicationValidationError("確定済み薬歴のみ対象にできます。")


def _resolve_event_type(
    uow: MedicationHistoryUnitOfWork, ctx: MedicationHistoryActorContext, event_type_id: str
) -> tuple[str, str]:
    item = next(
        (entry for entry in _event_types(uow, ctx) if entry.active and entry.id == event_type_id),
        None,
    )
    if item is None:
        raise ApplicationValidationError("利用可能なイベント種別を指定してください。")
    return item.id, item.name


def _audit(
    uow: MedicationHistoryUnitOfWork,
    ctx: MedicationHistoryActorContext,
    ids: IdGenerator,
    now: AwareDatetime,
    operation: AuditOperationTypeLiteral,
    resource_type: str,
    resource_id: str | None,
    store: StoreId | None,
    patient_id: str | None,
    before: dict[str, object] | None = None,
    after: dict[str, object] | None = None,
) -> None:
    uow.tenant_access.add_comprehensive_audit_log(
        MedicationHistoryAuditEntry(
            id=AuditLogId(ids.new_id()),
            tenant_id=ctx.tenant_id,
            actor_user_id=ctx.user.id,
            operation_type=operation,
            resource_type=resource_type,
            resource_id=resource_id,
            store_id=store,
            patient_id=patient_id,
            outcome="success",
            before_summary=before,
            after_summary=after,
            anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
            occurred_at=now,
        )
    )


def _join_cell_values(values: list[str]) -> str:
    """同一受付・同一薬剤の重複明細を出現順に結合する。"""
    return " / ".join(value for value in values if value)


def _build_prescription_matrix(
    patient_ref: str,
    events: tuple[CareEvent, ...],
    total_confirmed_count: int,
    store_names: Mapping[StoreId, str],
) -> PrescriptionMatrixView:
    """確定済み実績イベント群を処方日×薬剤マトリクスへ集約する。"""
    columns = tuple(
        PrescriptionMatrixColumnView(
            event_ref=event.public_ref,
            prescription_date=event.occurred_at.value.astimezone(JAPAN_TIME).date(),
            occurred_at=event.occurred_at.value,
            store_id=event.store_id.value,
            store_name=store_names.get(event.store_id, ""),
            event_type_name=event.event_type_name,
        )
        for event in events
    )
    representatives: dict[str, str] = {}
    # 列を最新順（左→右）に走査し、最初に現れた表示名を代表とする。
    cell_parts: dict[str, dict[int, dict[str, list[str]]]] = {}
    for column_index, event in enumerate(events):
        for entry in event.dispensed_medications:
            display_name = entry.display_name
            if not display_name:
                continue
            row_key = normalize_patient_name_for_search(display_name)
            representatives.setdefault(row_key, display_name)
            parts = cell_parts.setdefault(row_key, {}).setdefault(
                column_index,
                {"dosage": [], "dose_per_time": [], "frequency_per_day": [], "days": []},
            )
            parts["dosage"].append(entry.dosage)
            parts["dose_per_time"].append(entry.dose_per_time)
            parts["frequency_per_day"].append(entry.frequency_per_day)
            parts["days"].append(entry.days)
    rows: list[PrescriptionMatrixRowView] = []
    for row_key in sorted(representatives, key=lambda key: (key, representatives[key])):
        cells: list[PrescriptionMatrixCellView | None] = []
        for column_index in range(len(events)):
            column_parts = cell_parts.get(row_key, {}).get(column_index)
            if column_parts is None:
                cells.append(None)
            else:
                cells.append(
                    PrescriptionMatrixCellView(
                        dosage=_join_cell_values(column_parts["dosage"]),
                        dose_per_time=_join_cell_values(column_parts["dose_per_time"]),
                        frequency_per_day=_join_cell_values(column_parts["frequency_per_day"]),
                        days=_join_cell_values(column_parts["days"]),
                    )
                )
        rows.append(
            PrescriptionMatrixRowView(
                medication_name=representatives[row_key],
                cells=tuple(cells),
            )
        )
    limit = 50
    return PrescriptionMatrixView(
        patient_ref=patient_ref,
        columns=columns,
        rows=tuple(rows),
        total_confirmed_count=total_confirmed_count,
        has_more=total_confirmed_count > limit,
    )


def _medication_usage_item(
    event: CareEvent,
    recorded_date: date,
    store_name: str,
    category: MedicationUsageCategoryLiteral,
    source: MedicationUsageSourceLiteral,
    medication_name: str,
    *,
    note_field_name: str = "",
    dosage: str = "",
    dose_per_time: str = "",
    frequency_per_day: str = "",
    days: str = "",
) -> MedicationUsageHistoryItemView:
    """受付の共通項目と項目固有の内容から使用薬剤履歴の1行を組み立てる。"""
    return MedicationUsageHistoryItemView(
        event_ref=event.public_ref,
        recorded_date=recorded_date,
        occurred_at=event.occurred_at.value,
        store_id=event.store_id.value,
        store_name=store_name,
        event_type_name=event.event_type_name,
        category=category,
        source=source,
        medication_name=medication_name,
        note_field_name=note_field_name,
        dosage=dosage,
        dose_per_time=dose_per_time,
        frequency_per_day=frequency_per_day,
        days=days,
    )


def _build_medication_usage_history(
    patient_ref: str,
    events: tuple[CareEvent, ...],
    revisions_by_event: Mapping[CareEventId, tuple[MedicationRevision, ...]],
    store_names: Mapping[StoreId, str],
    page: int,
    page_size: int,
) -> MedicationUsageHistoryView:
    """確定済み実績イベント群を調剤薬・確定時スナップショット・薬歴併用薬欄の3ソースで展開しページングする。"""
    # 発生日時の新しい順を主とし、同一日時は受付公開参照キーの昇順で安定させる。
    by_ref = sorted(events, key=lambda event: event.public_ref or event.id.value)
    ordered = sorted(by_ref, key=lambda event: event.occurred_at.value, reverse=True)
    all_items: list[MedicationUsageHistoryItemView] = []
    for event in ordered:
        recorded_date = event.occurred_at.value.astimezone(JAPAN_TIME).date()
        store_name = store_names.get(event.store_id, "")
        for entry in event.dispensed_medications:
            if not entry.display_name:
                continue
            all_items.append(
                _medication_usage_item(
                    event,
                    recorded_date,
                    store_name,
                    "dispensed",
                    "dispensed",
                    entry.display_name,
                    dosage=entry.dosage,
                    dose_per_time=entry.dose_per_time,
                    frequency_per_day=entry.frequency_per_day,
                    days=entry.days,
                )
            )
        snapshot = event.clinical_profile_snapshot
        if snapshot is not None:
            for entry in snapshot.concomitant_medications:
                if not entry.display_name:
                    continue
                all_items.append(
                    _medication_usage_item(
                        event,
                        recorded_date,
                        store_name,
                        "concomitant",
                        "profile_snapshot",
                        entry.display_name,
                        dosage=entry.dosage,
                        dose_per_time=entry.dose_per_time,
                        frequency_per_day=entry.frequency_per_day,
                        days=entry.days,
                    )
                )
        effective = resolve_effective_entries(event, revisions_by_event.get(event.id, ()))
        for key in sorted(effective):
            if not is_concomitant_note_key(key):
                continue
            text = effective[key]
            if not text.strip():
                continue
            category: MedicationUsageCategoryLiteral = (
                "otc" if classify_concomitant_note_category(key) == "otc" else "concomitant"
            )
            all_items.append(
                _medication_usage_item(
                    event, recorded_date, store_name, category, "note", text, note_field_name=key
                )
            )
    total_count = len(all_items)
    offset = (page - 1) * page_size
    page_items = tuple(all_items[offset : offset + page_size])
    return MedicationUsageHistoryView(
        patient_ref=patient_ref,
        items=page_items,
        total_count=total_count,
        page=page,
        page_size=page_size,
        has_next=offset + len(page_items) < total_count,
    )


class MedicationHistoryService:
    """法人・店舗・患者の境界内で薬歴を扱う。"""

    def __init__(
        self,
        uow: MedicationHistoryFactory,
        clock: Clock,
        ids: IdGenerator,
        parser: ReceptionParser,
        csv_parser: NsipsCsvParser,
        file_name_parser: NsipsFileNameParser | None = None,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._parser = parser
        self._csv_parser = csv_parser
        self._file_name_parser = file_name_parser or ReceptionFileNameParser()

    @contextmanager
    def _operation(
        self, actor_id: str, tenant_id: str
    ) -> Iterator[tuple[MedicationHistoryUnitOfWork, MedicationHistoryActorContext, AwareDatetime]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                store_names = uow.tenant_access.list_tenant_store_names(TenantId.parse(tenant_id))
                ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
                yield uow, ctx, now
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_daily_events(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        *,
        target_date: date | None = None,
        progress: DailyProgressFilter = "all",
        page: int = 1,
        page_size: int = 50,
    ) -> DailyCareEventsView:
        """選択店舗の対象日（既定 JST 当日）のイベント一覧を 1 行 1 イベントで返す。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            if page < 1 or not (1 <= page_size <= 50):
                raise ApplicationValidationError(
                    "page は 1 以上、page_size は 1〜50 の範囲で指定してください。"
                )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            resolved_date = target_date or today_jst
            is_future_date = resolved_date > today_jst
            start_utc = AwareDatetime(
                datetime(
                    resolved_date.year, resolved_date.month, resolved_date.day, tzinfo=JAPAN_TIME
                ).astimezone(UTC)
            )
            end_utc = AwareDatetime(start_utc.value + timedelta(days=1))
            progress_status = None if progress == "all" else DailyProgressStatus(progress)
            repo = uow.medication_history
            page_events, total_count = repo.list_daily_events_page(
                ctx.tenant_id,
                store,
                start_utc=start_utc,
                end_utc=end_utc,
                scheduled_only=is_future_date,
                progress=progress_status,
                page=page,
                page_size=page_size,
            )
            has_next = ((page - 1) * page_size + len(page_events)) < total_count

            tenant_stores = uow.tenant_access.list_tenant_stores(ctx.tenant_id)
            store_names = {
                row.store_id.value: format_pharmacy_name(row.brand_name, row.name)
                for row in tenant_stores
            }
            visible_stores = tuple(
                row.store_id
                for row in tenant_stores
                if uow.tenant_access.store_access_mode(row) != "denied"
            )
            patient_ids = tuple({event.patient_id for event in page_events})
            profiles = repo.get_profiles(ctx.tenant_id, patient_ids)
            patient_history_events = repo.list_events_for_patients(
                ctx.tenant_id, patient_ids, visible_stores
            )
            events_by_patient: dict[CarePatientId, list[CareEvent]] = {}
            for hist_event in patient_history_events:
                events_by_patient.setdefault(hist_event.patient_id, []).append(hist_event)

            default_profile = ClinicalProfile(allergies=(), adverse_reactions=())
            items: list[DailyCareEventItemView] = []
            for event in page_events:
                profile = profiles.get(event.patient_id, default_profile)
                history_for_patient = events_by_patient.get(event.patient_id, [])
                ref_kind: ReferenceTimeKind = (
                    "scheduled" if event.is_unexecuted_schedule else "occurred"
                )
                items.append(
                    DailyCareEventItemView(
                        event_id=event.id.value,
                        patient_id=event.patient_id.value,
                        store_id=event.store_id.value,
                        store_name=store_names.get(event.store_id.value, ""),
                        event_type_id=event.event_type_id,
                        event_type_name=event.event_type_name,
                        reference_at=event.reference_at.value,
                        reference_time_kind=ref_kind,
                        created_at=event.created_at.value,
                        progress_status=event.progress_status.value,
                        is_future_scheduled=event.is_future_scheduled(now),
                        has_previous_precaution=_has_previous_precaution(
                            event, profile, history_for_patient
                        ),
                        patient=_patient_identity_view(
                            profile, today_jst, _last_visit_date(history_for_patient, now)
                        ),
                    )
                )

            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type="read",
                    resource_type="daily_care_events",
                    resource_id=f"{store.value}:{resolved_date.isoformat()}",
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    after_summary={
                        "target_date": resolved_date.isoformat(),
                        "progress": progress,
                        "page": page,
                        "page_size": page_size,
                        "returned_count": len(items),
                        "total_count": total_count,
                    },
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return DailyCareEventsView(
                target_date=resolved_date,
                is_future_date=is_future_date,
                total_count=total_count,
                page=page,
                page_size=page_size,
                has_next=has_next,
                items=tuple(items),
            )

    def list_patients(
        self, actor_id: str, tenant_id: str, data: PatientListInput
    ) -> PatientListResultView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            stores = _readable_store_names(uow, ctx, now)
            own_store = StoreId.parse(data.store_id) if data.store_id is not None else None
            if not stores or (own_store is not None and own_store not in stores):
                raise _deny()
            if data.page < 1 or not (1 <= data.page_size <= 50):
                raise ApplicationValidationError(
                    "ページ番号は1以上、1ページ件数は1〜50の範囲で指定してください。"
                )
            order = PatientListSortOrder(data.sort)
            ranked = nsmallest(
                _MAX_PATIENT_LIST_RESULTS + 1,
                _patient_list_items(
                    uow.medication_history, ctx.tenant_id, tuple(stores), own_store, now, data
                ),
                key=lambda item: _patient_list_sort_key(item, order),
            )
            total = min(len(ranked), _MAX_PATIENT_LIST_RESULTS)
            offset = (data.page - 1) * data.page_size
            items = tuple(ranked[offset : min(offset + data.page_size, total)])
            result = PatientListResultView(
                total_count=total,
                page=data.page,
                page_size=data.page_size,
                has_next=offset + len(items) < total,
                max_limit_reached=len(ranked) > _MAX_PATIENT_LIST_RESULTS,
                items=items,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "search",
                "patient_list",
                None,
                own_store,
                None,
                after={
                    "has_patient_query": bool(data.patient_query.strip()),
                    "has_drug_query": bool(data.drug_query.strip()),
                    "has_history_text_query": bool(data.history_text_query.strip()),
                    "today_only": data.today_only,
                    "unfinalized_only": data.unfinalized_only,
                    "sort": data.sort,
                    "page": data.page,
                    "page_size": data.page_size,
                    "returned_count": len(items),
                    "total_count": total,
                    "max_limit_reached": result.max_limit_reached,
                },
            )
            uow.commit()
            return result

    def register_patient(
        self, actor_id: str, tenant_id: str, store_id: str, data: RegisterPatientInput
    ) -> PatientIdentityView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            today = now.value.astimezone(JAPAN_TIME).date()
            if data.birth_date is not None and data.birth_date > today:
                raise ApplicationValidationError("生年月日は今日以前の日付を指定してください。")
            if not data.full_name.strip() or not data.full_name_kana.strip():
                raise ApplicationValidationError("氏名とフリガナを入力してください。")
            profile = ClinicalProfile(
                full_name=data.full_name.strip(),
                full_name_kana=data.full_name_kana.strip(),
                birth_date=data.birth_date,
                sex=PatientSex(data.sex),
                allergies=tuple(value.strip() for value in data.allergies if value.strip()),
                adverse_reactions=(),
                updated_at=now,
                public_ref=self._new_patient_public_ref(uow, ctx.tenant_id),
                height_cm=data.height_cm,
                weight_kg=data.weight_kg,
                address=data.address,
                phone=data.phone,
            )
            uow.medication_history.add_profile(
                ctx.tenant_id, CarePatientId(self._ids.new_id()), profile
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "care_patient",
                None,
                store,
                None,
            )
            uow.commit()
            return _patient_identity_view(profile, today, None)

    def search_patients(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: PatientSearchInput,
    ) -> PatientSearchResultView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            scope_store: StoreId | None = None
            if data.scope_store_id is not None:
                scope_store = StoreId.parse(data.scope_store_id)
                _require_store(uow, ctx, scope_store, "medication_history_read", now)
            query = PatientNameQuery.parse(data.query)
            sex_filter = PatientSex(data.sex) if data.sex is not None else None

            store_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(store_names)
            repo = uow.medication_history
            candidate_profiles = repo.list_profiles_for_search(
                ctx.tenant_id,
                visible_stores=visible_stores,
                scope_store_id=scope_store,
                birth_date=data.birth_date,
                sex=sex_filter,
            )
            matched = {
                patient_id: profile
                for patient_id, profile in candidate_profiles.items()
                if query.matches(profile)
            }
            latest_map = repo.list_latest_actual_events_for_patients(
                ctx.tenant_id, tuple(matched.keys()), visible_stores, now
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            ranked: list[tuple[tuple[int, int, str, str, str], PatientSearchItemView]] = []
            for patient_id, profile in matched.items():
                latest = latest_map.get(patient_id)
                latest_store_name = store_names.get(latest[0], "") if latest else ""
                latest_event_at = latest[1].value if latest else None
                last_visit = (
                    latest[1].value.astimezone(JAPAN_TIME).date() if latest is not None else None
                )
                sort_key = (
                    0 if last_visit is not None else 1,
                    -last_visit.toordinal() if last_visit is not None else 0,
                    normalize_patient_name_for_search(profile.full_name_kana),
                    normalize_patient_name_for_search(profile.full_name),
                    patient_id.value,
                )
                ranked.append(
                    (
                        sort_key,
                        PatientSearchItemView(
                            patient_id=patient_id.value,
                            patient=_patient_identity_view(profile, today_jst, last_visit),
                            latest_event_at=latest_event_at,
                            latest_store_name=latest_store_name,
                        ),
                    )
                )
            ranked.sort(key=lambda pair: pair[0])
            total_count = len(ranked)
            has_more = total_count > 50
            top_items = tuple(item for _, item in ranked[:50])

            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type="search",
                    resource_type="patient_search",
                    resource_id=f"{store.value}:{scope_store.value if scope_store else 'all'}",
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    after_summary={
                        "scope_store_id": scope_store.value if scope_store else None,
                        "has_birth_date": data.birth_date is not None,
                        "sex": data.sex,
                        "returned_count": len(top_items),
                        "total_count": total_count,
                        "has_more": has_more,
                    },
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return PatientSearchResultView(
                total_count=total_count,
                has_more=has_more,
                items=top_items,
            )

    def search_by_drug(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: DrugSearchInput,
    ) -> DrugSearchResultView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            scope_store: StoreId | None = None
            if data.scope_store_id is not None:
                scope_store = StoreId.parse(data.scope_store_id)
                _require_store(uow, ctx, scope_store, "medication_history_read", now)
            if data.page < 1 or not (1 <= data.page_size <= 50):
                raise ApplicationValidationError(
                    "ページ番号は1以上、1ページ件数は1〜50の範囲で指定してください。"
                )
            query = DrugNameQuery.parse(data.query)
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            end_date = data.end_date or today_jst
            if data.start_date is None and end_date.year <= 1:
                raise ApplicationValidationError(
                    "指定された期間では直近1年を算出できません。",
                    code="INVALID_DATE_RANGE",
                )
            start_date = data.start_date or _one_year_ago(end_date)
            if start_date > end_date:
                raise ApplicationValidationError(
                    "開始日は終了日以前の日付を指定してください。",
                    code="INVALID_DATE_RANGE",
                )
            if start_date == date.min or end_date == date.max:
                raise ApplicationValidationError(
                    "指定された日付は検索範囲外です。",
                    code="INVALID_DATE_RANGE",
                )
            start_utc = AwareDatetime(
                datetime(
                    start_date.year, start_date.month, start_date.day, tzinfo=JAPAN_TIME
                ).astimezone(UTC)
            )
            end_plus = end_date + timedelta(days=1)
            end_utc = AwareDatetime(
                datetime(end_plus.year, end_plus.month, end_plus.day, tzinfo=JAPAN_TIME).astimezone(
                    UTC
                )
            )

            store_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(store_names)
            target_stores = (scope_store,) if scope_store is not None else visible_stores
            repo = uow.medication_history

            period_events = repo.list_events_in_period(
                ctx.tenant_id,
                store_ids=target_stores,
                start_utc=start_utc,
                end_utc=end_utc,
            )
            revisions_by_event = repo.list_confirmed_revisions_for_events(
                ctx.tenant_id, [event.id for event in period_events]
            )
            raw_matches: list[
                tuple[
                    CarePatientId,
                    str | None,
                    str | None,
                    DrugMatchCategoryLiteral,
                    str,
                    date | None,
                    datetime | None,
                ]
            ] = []
            for event in period_events:
                dispensed_hit = next(
                    (entry for entry in event.dispensed_medications if query.matches_entry(entry)),
                    None,
                )
                if dispensed_hit is not None:
                    raw_matches.append(
                        (
                            event.patient_id,
                            event.id.value,
                            event.store_id.value,
                            DrugMatchCategory.DISPENSED.value,
                            dispensed_hit.display_name,
                            event.occurred_at.value.astimezone(JAPAN_TIME).date(),
                            event.occurred_at.value,
                        )
                    )
                effective_entries = resolve_effective_entries(
                    event, revisions_by_event.get(event.id, ())
                )
                for key, text in effective_entries.items():
                    if is_concomitant_note_key(key) and query.matches_text(text):
                        raw_matches.append(
                            (
                                event.patient_id,
                                event.id.value,
                                event.store_id.value,
                                DrugMatchCategory.NOTE_CONCOMITANT_OTC.value,
                                text.strip()[:80],
                                event.occurred_at.value.astimezone(JAPAN_TIME).date(),
                                event.occurred_at.value,
                            )
                        )
                        break

            # 頭書き併用薬は現在継続中のため期間フィルタ外でも対象とし、認可範囲は検索と統一する。
            authorized_profiles = repo.list_profiles_for_search(
                ctx.tenant_id,
                visible_stores=visible_stores,
                scope_store_id=scope_store,
                birth_date=None,
                sex=None,
            )
            for patient_id, profile in authorized_profiles.items():
                prof_hit = next(
                    (
                        entry
                        for entry in profile.concomitant_medications
                        if query.matches_entry(entry)
                    ),
                    None,
                )
                if prof_hit is not None:
                    updated_at = profile.updated_at.value if profile.updated_at else None
                    updated_date = updated_at.astimezone(JAPAN_TIME).date() if updated_at else None
                    raw_matches.append(
                        (
                            patient_id,
                            None,
                            None,
                            DrugMatchCategory.PROFILE_CONCOMITANT.value,
                            prof_hit.display_name,
                            updated_date,
                            updated_at,
                        )
                    )

            matched_patient_ids = tuple({item[0] for item in raw_matches})
            profiles = repo.get_profiles(ctx.tenant_id, matched_patient_ids)
            latest_map = repo.list_latest_actual_events_for_patients(
                ctx.tenant_id, matched_patient_ids, visible_stores, now
            )
            default_profile = ClinicalProfile(allergies=(), adverse_reactions=())
            category_rank = {
                DrugMatchCategory.DISPENSED.value: 0,
                DrugMatchCategory.NOTE_CONCOMITANT_OTC.value: 1,
                DrugMatchCategory.PROFILE_CONCOMITANT.value: 2,
            }
            ranked: list[tuple[tuple[int, float, str, int, str, str], DrugSearchItemView]] = []
            for (
                patient_id,
                event_id,
                ev_store_id,
                category,
                matched_name,
                recorded_date,
                recorded_at,
            ) in raw_matches:
                profile = profiles.get(patient_id, default_profile)
                latest = latest_map.get(patient_id)
                last_visit = (
                    latest[1].value.astimezone(JAPAN_TIME).date() if latest is not None else None
                )
                sort_key = (
                    0 if recorded_at is not None else 1,
                    -recorded_at.astimezone(UTC).timestamp() if recorded_at is not None else 0.0,
                    normalize_patient_name_for_search(profile.full_name_kana),
                    category_rank[category],
                    event_id or "",
                    patient_id.value,
                )
                ranked.append(
                    (
                        sort_key,
                        DrugSearchItemView(
                            patient_id=patient_id.value,
                            event_id=event_id,
                            store_id=ev_store_id,
                            store_name=store_names.get(StoreId(ev_store_id), "")
                            if ev_store_id
                            else "",
                            match_category=category,
                            matched_medication_name=matched_name,
                            recorded_date=recorded_date,
                            recorded_at=recorded_at,
                            patient=_patient_identity_view(profile, today_jst, last_visit),
                        ),
                    )
                )
            ranked.sort(key=lambda pair: pair[0])
            total_count = len(ranked)
            offset = (data.page - 1) * data.page_size
            page_items = tuple(item for _, item in ranked[offset : offset + data.page_size])
            has_next = offset + len(page_items) < total_count

            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type="search",
                    resource_type="drug_search",
                    resource_id=f"{store.value}:{scope_store.value if scope_store else 'all'}",
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    after_summary={
                        "scope_store_id": scope_store.value if scope_store else None,
                        "start_date": start_date.isoformat(),
                        "end_date": end_date.isoformat(),
                        "page": data.page,
                        "page_size": data.page_size,
                        "returned_count": len(page_items),
                        "total_count": total_count,
                    },
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return DrugSearchResultView(
                start_date=start_date,
                end_date=end_date,
                total_count=total_count,
                page=data.page,
                page_size=data.page_size,
                has_next=has_next,
                items=page_items,
            )

    def filter_patients_by_status(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: CareStatusFilterInput,
    ) -> CareStatusFilterResultView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            scope_store = (
                StoreId.parse(data.scope_store_id) if data.scope_store_id is not None else None
            )
            if scope_store is not None:
                _require_store(uow, ctx, scope_store, "medication_history_read", now)
            if (
                not isinstance(data.page, int)
                or isinstance(data.page, bool)
                or data.page < 1
                or not isinstance(data.page_size, int)
                or isinstance(data.page_size, bool)
                or not 1 <= data.page_size <= 50
            ):
                raise ApplicationValidationError(
                    "ページ番号は1以上、1ページ件数は1〜50の範囲で指定してください。"
                )
            unique_statuses = tuple(dict.fromkeys(data.statuses))
            if not unique_statuses:
                raise ApplicationValidationError(
                    "条件を1つ以上選択してください。", code="STATUS_FILTER_REQUIRED"
                )
            required = {CareStatusFilter(status) for status in unique_statuses}
            store_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(store_names)
            target_stores = (scope_store,) if scope_store is not None else visible_stores
            repo = uow.medication_history
            profiles = repo.list_profiles_for_search(
                ctx.tenant_id,
                visible_stores=visible_stores,
                scope_store_id=scope_store,
                birth_date=None,
                sex=None,
            )
            today = now.value.astimezone(JAPAN_TIME).date()
            midnight = datetime(today.year, today.month, today.day, tzinfo=JAPAN_TIME)
            start = AwareDatetime(midnight.astimezone(UTC))
            end = AwareDatetime((midnight + timedelta(days=1)).astimezone(UTC))
            statuses = {
                patient: profile.care_statuses_on(today, target_stores)
                for patient, profile in profiles.items()
            }
            events = (
                repo.list_events_for_status_filter(
                    ctx.tenant_id,
                    store_ids=target_stores,
                    start_utc=start,
                    end_utc=end,
                )
                if profiles
                else ()
            )
            representatives = _collect_event_statuses(
                repo, ctx.tenant_id, events, statuses, start, end
            )
            matched_ids = tuple(
                patient for patient, values in statuses.items() if required <= values
            )
            latest = repo.list_latest_actual_events_for_patients(
                ctx.tenant_id, matched_ids, visible_stores, now
            )
            ranked: list[tuple[tuple[int, str, str, str], CareStatusFilterItemView]] = []
            for patient in matched_ids:
                profile = profiles[patient]
                last_event = latest.get(patient)
                last_visit = (
                    last_event[1].value.astimezone(JAPAN_TIME).date()
                    if last_event is not None
                    else None
                )
                representative = representatives.get(patient)
                ranked.append(
                    (
                        (
                            -last_visit.toordinal() if last_visit else 0,
                            normalize_patient_name_for_search(profile.full_name_kana),
                            normalize_patient_name_for_search(profile.full_name),
                            patient.value,
                        ),
                        CareStatusFilterItemView(
                            patient_id=patient.value,
                            patient=_patient_identity_view(profile, today, last_visit),
                            matched_statuses=tuple(
                                status.value
                                for status in CareStatusFilter
                                if status in statuses[patient]
                            ),
                            representative_event_id=representative.value
                            if representative
                            else None,
                            latest_event_at=last_event[1].value if last_event else None,
                            latest_store_name=store_names[last_event[0]] if last_event else "",
                        ),
                    )
                )
            ranked.sort(key=lambda pair: pair[0])
            total_count = len(ranked)
            offset = (data.page - 1) * data.page_size
            page_items = tuple(item for _, item in ranked[offset : offset + data.page_size])
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "search",
                "care_status_filter",
                f"{store.value}:{scope_store.value if scope_store else 'all'}",
                store,
                None,
                after={
                    "statuses": list(unique_statuses),
                    "scope_store_id": scope_store.value if scope_store else None,
                    "page": data.page,
                    "page_size": data.page_size,
                    "returned_count": len(page_items),
                    "total_count": total_count,
                },
            )
            uow.commit()
            return CareStatusFilterResultView(
                total_count=total_count,
                page=data.page,
                page_size=data.page_size,
                has_next=offset + data.page_size < total_count,
                items=page_items,
            )

    def search_by_text(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: TextSearchInput,
    ) -> TextSearchResultView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            scope_store = (
                StoreId.parse(data.scope_store_id) if data.scope_store_id is not None else None
            )
            if scope_store is not None:
                _require_store(uow, ctx, scope_store, "medication_history_read", now)
            if data.page < 1 or not (1 <= data.page_size <= 50):
                raise ApplicationValidationError(
                    "ページ番号は1以上、1ページ件数は1〜50の範囲で指定してください。"
                )
            query = TextSearchQuery.parse(data.query)
            start_utc, end_utc = _text_search_period(data)
            store_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(store_names)
            repo = uow.medication_history
            events = repo.list_events_for_text_search(
                ctx.tenant_id,
                store_ids=(scope_store,) if scope_store is not None else visible_stores,
                start_utc=start_utc,
                end_utc=end_utc,
                event_type_id=data.event_type_id,
            )
            offset = (data.page - 1) * data.page_size
            total_count = 0
            page_events: list[tuple[CareEvent, Mapping[str, str]]] = []
            for event, entries in _matching_text_events(repo, ctx.tenant_id, events, query, data):
                if offset <= total_count < offset + data.page_size:
                    page_events.append((event, entries))
                total_count += 1

            patient_ids = tuple({event.patient_id for event, _ in page_events})
            profiles = repo.get_profiles(ctx.tenant_id, patient_ids)
            latest = repo.list_latest_actual_events_for_patients(
                ctx.tenant_id, patient_ids, visible_stores, now
            )
            default_profile = ClinicalProfile(allergies=(), adverse_reactions=())
            today = now.value.astimezone(JAPAN_TIME).date()
            items: list[TextSearchItemView] = []
            for event, entries in page_events:
                item, excerpt = query.find_excerpt(entries)
                recent_visit = latest.get(event.patient_id)
                last_visit = (
                    recent_visit[1].value.astimezone(JAPAN_TIME).date() if recent_visit else None
                )
                progress = event.progress_status
                record_status: Literal["draft", "confirmed", "reopen_pending"] = "draft"
                if progress == DailyProgressStatus.REOPEN_PENDING:
                    record_status = "reopen_pending"
                elif progress == DailyProgressStatus.CONFIRMED:
                    record_status = "confirmed"
                items.append(
                    TextSearchItemView(
                        patient_id=event.patient_id.value,
                        event_id=event.id.value,
                        store_id=event.store_id.value,
                        store_name=store_names[event.store_id],
                        event_type_id=event.event_type_id,
                        event_type_name=event.event_type_name,
                        record_status=record_status,
                        recorded_at=event.occurred_at.value,
                        recorded_date=event.occurred_at.value.astimezone(JAPAN_TIME).date(),
                        matched_item=item,
                        excerpt=excerpt,
                        patient=_patient_identity_view(
                            profiles.get(event.patient_id, default_profile), today, last_visit
                        ),
                    )
                )

            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type="search",
                    resource_type="text_search",
                    resource_id=f"{store.value}:{scope_store.value if scope_store else 'all'}",
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    after_summary={
                        "scope_store_id": scope_store.value if scope_store else None,
                        "has_date_range": start_utc is not None or end_utc is not None,
                        "has_author_filter": data.author_id is not None,
                        "event_type_id": data.event_type_id,
                        "page": data.page,
                        "page_size": data.page_size,
                        "returned_count": len(items),
                        "total_count": total_count,
                    },
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return TextSearchResultView(
                total_count=total_count,
                page=data.page,
                page_size=data.page_size,
                has_next=offset + len(items) < total_count,
                items=tuple(items),
            )

    def read_patient(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str
    ) -> PatientHistoryView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            patient = CarePatientId.parse(patient_id)
            repo = uow.medication_history
            profile = repo.get_profile(ctx.tenant_id, patient)
            if profile is None:
                raise ApplicationNotFoundError("対象の患者が見つかりません。")
            tenant_stores = uow.tenant_access.list_tenant_stores(ctx.tenant_id)
            store_names = {
                row.store_id.value: format_pharmacy_name(row.brand_name, row.name)
                for row in tenant_stores
            }
            visible_stores = tuple(
                row.store_id
                for row in tenant_stores
                if uow.tenant_access.store_access_mode(row) != "denied"
            )
            history_order = repo.get_personal_order(ctx.tenant_id, ctx.user.id)
            events = sorted(
                repo.list_events(ctx.tenant_id, patient, visible_stores),
                key=lambda item: (item.occurred_at, item.id.value),
                reverse=history_order == HistoryOrder.NEWEST_FIRST,
            )
            revisions_by_event = repo.list_confirmed_revisions_for_events(
                ctx.tenant_id, [event.id for event in events]
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            identity = _patient_identity_view(profile, today_jst, _last_visit_date(events, now))
            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    operation_type="read",
                    resource_type="patient_history",
                    resource_id=profile.public_ref or patient.value,
                    store_id=store,
                    patient_id=patient.value,
                    outcome="success",
                    after_summary={"event_count": len(events)},
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return PatientHistoryView(
                profile.allergies,
                profile.adverse_reactions,
                tuple(
                    _event_view(
                        event,
                        store_names=store_names,
                        now=now,
                        confirmed_revisions=revisions_by_event.get(event.id, ()),
                    )
                    for event in events
                ),
                patient=identity,
                history_order=history_order.value,
                has_ongoing_precaution=profile.has_ongoing_precaution,
                concomitant_medications=tuple(
                    _medication_entry_view(entry) for entry in profile.concomitant_medications
                ),
            )

    def get_patient_detail(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        reception_ref: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> PatientDetailView:
        """公開参照キーで患者詳細を取得する（他法人・権限外記録は隠蔽404）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_read", now)
            if page < 1 or not (1 <= page_size <= 50):
                raise ApplicationValidationError(
                    "page は 1 以上、page_size は 1〜50 の範囲で指定してください。"
                )
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            page_events, total_count = repo.list_events_page(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                page=page,
                page_size=page_size,
            )
            latest_event: CareEvent | None = None
            if total_count > 0:
                latest_tuple, _ = repo.list_events_page(
                    ctx.tenant_id,
                    patient_id,
                    visible_stores,
                    actual_until=now,
                    page=1,
                    page_size=1,
                )
                latest_event = latest_tuple[0] if latest_tuple else None
            selected_event: CareEvent | None = None
            if reception_ref is not None:
                candidate = repo.get_event_by_public_ref(ctx.tenant_id, reception_ref)
                if (
                    candidate is None
                    or candidate.patient_id != patient_id
                    or candidate.store_id not in visible_stores
                    or candidate.is_scheduled_only
                    or candidate.reference_at.value > now.value
                ):
                    raise ApplicationNotFoundError("対象の受付が見つかりません。")
                selected_event = candidate
            elif latest_event is not None:
                selected_event = latest_event
            is_past = (
                selected_event is not None
                and latest_event is not None
                and selected_event.id != latest_event.id
            )
            revision_event_ids = [event.id for event in page_events]
            if selected_event is not None and selected_event.id not in revision_event_ids:
                revision_event_ids.append(selected_event.id)
            revisions_by_event = repo.list_confirmed_revisions_for_events(
                ctx.tenant_id, revision_event_ids
            )
            store_names = {sid.value: name for sid, name in visible_names.items()}
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            last_visit = _last_visit_date((latest_event,) if latest_event else (), now)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_detail",
                profile.public_ref,
                store,
                None,
                after={
                    "page": page,
                    "page_size": page_size,
                    "total_count": total_count,
                    "returned_count": len(page_events),
                },
            )
            uow.commit()
            return PatientDetailView(
                profile=_detail_profile_view(profile, today_jst, last_visit),
                latest_event_ref=latest_event.public_ref if latest_event else None,
                selected_event=(
                    _event_view(
                        selected_event,
                        store_names=store_names,
                        now=now,
                        confirmed_revisions=revisions_by_event.get(selected_event.id, ()),
                    )
                    if selected_event is not None
                    else None
                ),
                is_viewing_past_reception=is_past,
                events=tuple(
                    _event_view(
                        event,
                        store_names=store_names,
                        now=now,
                        confirmed_revisions=revisions_by_event.get(event.id, ()),
                    )
                    for event in page_events
                ),
                total_count=total_count,
                page=page,
                page_size=page_size,
                has_next=(page - 1) * page_size + len(page_events) < total_count,
                history_order="newest_first",
            )

    def get_patient_prescription_matrix(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
    ) -> PrescriptionMatrixView:
        """過去処方マトリクスを集約取得する（閲覧権限のある店舗の確定済み実績のみ）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_read", now)
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            events, total_confirmed_count = repo.list_confirmed_actual_events(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                limit=50,
            )
            view = _build_prescription_matrix(
                profile.public_ref,
                events,
                total_confirmed_count,
                visible_names,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_prescription_matrix",
                profile.public_ref,
                store,
                None,
                after={
                    "column_count": len(view.columns),
                    "row_count": len(view.rows),
                    "total_confirmed_count": view.total_confirmed_count,
                    "has_more": view.has_more,
                },
            )
            uow.commit()
            return view

    def get_patient_medication_usage_history(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> MedicationUsageHistoryView:
        """使用薬剤履歴を集約取得する（閲覧権限のある店舗の確定済み実績のみ・現在の頭書きは対象外）。"""
        if page < 1 or not 1 <= page_size <= 50:
            raise ApplicationValidationError("ページ指定が不正です。")
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_read", now)
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            events, _total = repo.list_confirmed_actual_events(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                limit=None,
            )
            revisions_by_event: dict[CareEventId, tuple[MedicationRevision, ...]] = {}
            for batch in batched(events, 500, strict=False):
                revisions_by_event.update(
                    repo.list_confirmed_revisions_for_events(
                        ctx.tenant_id, [event.id for event in batch]
                    )
                )
            view = _build_medication_usage_history(
                profile.public_ref,
                events,
                revisions_by_event,
                visible_names,
                page,
                page_size,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_medication_usage_history",
                profile.public_ref,
                store,
                None,
                after={
                    "page": view.page,
                    "page_size": view.page_size,
                    "returned_count": len(view.items),
                    "total_count": view.total_count,
                    "has_next": view.has_next,
                },
            )
            uow.commit()
            return view

    def list_patient_lab_results(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> LabResultListView:
        """検査値履歴を取得する（閲覧可能店舗横断・有効値のみ・新しい検査日順）。"""
        if page < 1 or not 1 <= page_size <= 50:
            raise ApplicationValidationError("ページ指定が不正です。")
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_read", now)
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            results, total_count = repo.list_effective_lab_results_page(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                max_measured_on=today_jst,
                page=page,
                page_size=page_size,
            )
            has_next = ((page - 1) * page_size + len(results)) < total_count
            view = LabResultListView(
                patient_ref=profile.public_ref,
                items=tuple(_lab_result_view(result, visible_names) for result in results),
                total_count=total_count,
                page=page,
                page_size=page_size,
                has_next=has_next,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_lab_results",
                profile.public_ref,
                store,
                None,
                after={
                    "page": view.page,
                    "page_size": view.page_size,
                    "returned_count": len(view.items),
                    "total_count": view.total_count,
                    "has_next": view.has_next,
                },
            )
            uow.commit()
            return view

    def register_patient_lab_result(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterLabResultInput,
    ) -> LabResultItemView:
        """検査値を新規登録する（未来検査日422・同一項目同日の重複409）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            lab_item_name = _validate_lab_item_link(uow, ctx, store, data.lab_item_name)
            item_name, measured_value, unit, source = _parse_lab_result_fields(
                data.item_name, data.measured_value, data.unit, data.source
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            new_id = LabResultId(self._ids.new_id())
            candidate = LabResult(
                id=new_id,
                series_id=LabResultSeriesId(new_id.value),
                revision=1,
                supersedes_id=None,
                tenant_id=ctx.tenant_id,
                patient_id=patient_id,
                store_id=store,
                item_name=item_name,
                lab_item_name=lab_item_name,
                measured_value=measured_value,
                unit=unit,
                measured_on=data.measured_on,
                source=source,
                correction_reason=None,
                origin_created_at=now,
                recorded_by=ctx.user.id,
                recorded_at=now,
            )
            candidate.validate_not_future(today_jst)
            if repo.has_active_lab_result_for_item_on_date(
                ctx.tenant_id,
                patient_id,
                store,
                normalize_lab_item_name(item_name.value),
                data.measured_on,
            ):
                raise ApplicationConflictError(
                    "同一店舗・同一患者・同一項目・同検査日の検査値は登録済みです。",
                    code="LAB_RESULT_DUPLICATE",
                )
            repo.add_lab_result(candidate)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "patient_lab_result",
                profile.public_ref,
                store,
                None,
                after={
                    "series_id": candidate.series_id.value,
                    "revision": candidate.revision,
                    "measured_on": candidate.measured_on.isoformat(),
                    "has_lab_item_link": lab_item_name is not None,
                },
            )
            view = _lab_result_view(candidate, _tenant_store_names(uow, ctx))
            uow.commit()
            return view

    def correct_patient_lab_result(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        series_id: str,
        data: CorrectLabResultInput,
    ) -> LabResultItemView:
        """検査値を追記型で訂正する（物理上書き禁止・記録元店舗のみ）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            series = LabResultSeriesId.parse(series_id)
            current = repo.get_latest_lab_result_by_series(ctx.tenant_id, patient_id, series)
            if current is None or current.store_id not in visible_stores:
                raise ApplicationNotFoundError("対象の患者が見つかりません。")
            if current.store_id != store:
                # 別店舗からの訂正は入力検証（422）より先に403で拒否する。
                raise ApplicationAuthorizationError(
                    "検査値を訂正できるのは記録元店舗のみです。",
                    code="LAB_RESULT_STORE_MISMATCH",
                )
            lab_item_name = _resolve_correction_lab_item_link(
                uow, ctx, store, current.lab_item_name, data.lab_item_name
            )
            item_name, measured_value, unit, source = _parse_lab_result_fields(
                data.item_name, data.measured_value, data.unit, data.source
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            corrected = current.correct(
                new_id=LabResultId(self._ids.new_id()),
                actor_store_id=store,
                expected_revision=data.expected_revision,
                item_name=item_name,
                lab_item_name=lab_item_name,
                measured_value=measured_value,
                unit=unit,
                measured_on=data.measured_on,
                source=source,
                reason=RevisionReason.parse(data.reason),
                recorded_by=ctx.user.id,
                recorded_at=now,
                today_jst=today_jst,
            )
            if repo.has_active_lab_result_for_item_on_date(
                ctx.tenant_id,
                patient_id,
                current.store_id,
                normalize_lab_item_name(item_name.value),
                data.measured_on,
                exclude_series_id=series,
            ):
                raise ApplicationConflictError(
                    "同一店舗・同一患者・同一項目・同検査日の検査値は登録済みです。",
                    code="LAB_RESULT_DUPLICATE",
                )
            repo.add_lab_result(corrected)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "patient_lab_result_correction",
                profile.public_ref,
                store,
                None,
                before={
                    "series_id": series.value,
                    "revision": current.revision,
                },
                after={
                    "series_id": series.value,
                    "revision": corrected.revision,
                    "measured_on": corrected.measured_on.isoformat(),
                    "has_lab_item_link": lab_item_name is not None,
                },
            )
            view = _lab_result_view(corrected, _tenant_store_names(uow, ctx))
            uow.commit()
            return view

    def list_patient_prescription_audits(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int | str = 50,
    ) -> PrescriptionAuditListView:
        """処方監査履歴を取得する（閲覧可能店舗横断・新しい監査日順・上限なしページング）。"""
        if page < 1:
            raise ApplicationValidationError("ページ指定が不正です。")
        effective_page_size, page_size_echo = _normalize_prescription_audit_page_size(page_size)
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_read", now)
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            audits, total_count = repo.list_prescription_audits_page(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                page=page,
                page_size=effective_page_size,
            )
            has_next = ((page - 1) * effective_page_size + len(audits)) < total_count
            inquiries_by_audit = repo.list_prescription_inquiries_for_audits(
                ctx.tenant_id,
                [audit.id for audit, _name, _ref in audits],
                actual_until=now,
            )
            items = tuple(
                _prescription_audit_view(
                    audit,
                    reception_ref,
                    visible_names.get(audit.store_id, plain_name),
                    inquiries_by_audit.get(audit.id, ()),
                )
                for audit, plain_name, reception_ref in audits
            )
            view = PrescriptionAuditListView(
                patient_ref=profile.public_ref,
                items=items,
                total_count=total_count,
                page=page,
                page_size=page_size_echo,
                has_next=has_next,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_prescription_audits",
                profile.public_ref,
                store,
                None,
                after={
                    "page": view.page,
                    "page_size": view.page_size,
                    "returned_count": len(view.items),
                    "total_count": view.total_count,
                    "has_next": view.has_next,
                },
            )
            uow.commit()
            return view

    def register_patient_prescription_audit(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterPrescriptionAuditInput,
    ) -> PrescriptionAuditItemView:
        """処方監査を新規登録する（未来日時422・同一受付の重複409・任意の初回疑義照会連動）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            event = _resolve_audit_reception(
                repo, ctx.tenant_id, patient_id, data.reception_ref, visible_stores, now
            )
            if event.store_id != store:
                # 別店舗の受付への監査登録は入力検証（422）より先に403で拒否する。
                raise ApplicationAuthorizationError(
                    "処方監査を登録できるのは受付の記録元店舗のみです。",
                    code="PRESCRIPTION_AUDIT_STORE_MISMATCH",
                )
            if repo.get_prescription_audit_by_event(ctx.tenant_id, event.id) is not None:
                raise ApplicationConflictError(
                    "同一受付への処方監査は登録済みです。再読み込みしてください。",
                    code="PRESCRIPTION_AUDIT_DUPLICATE",
                )
            audit_id = PrescriptionAuditId(self._ids.new_id())
            candidate = PrescriptionAudit(
                id=audit_id,
                tenant_id=ctx.tenant_id,
                patient_id=patient_id,
                event_id=event.id,
                store_id=event.store_id,
                audited_at=AwareDatetime.parse(data.audited_at),
                interaction_status=_parse_audit_check_status(data.interaction_status),
                duplication_status=_parse_audit_check_status(data.duplication_status),
                contraindication_status=_parse_audit_check_status(data.contraindication_status),
                confirmation_summary=PrescriptionAuditNote.parse(data.confirmation_summary),
                recorded_by=ctx.user.id,
                recorded_at=now,
            )
            candidate.validate_not_future(now)
            inquiry: PrescriptionInquiry | None = None
            if data.inquiry is not None:
                inquiry = _build_prescription_inquiry(
                    data.inquiry,
                    audit_id=audit_id,
                    tenant_id=ctx.tenant_id,
                    patient_id=patient_id,
                    store_id=event.store_id,
                    recorded_by=ctx.user.id,
                    recorded_at=now,
                    new_id=PrescriptionInquiryId(self._ids.new_id()),
                )
                inquiry.validate_not_future(now)
                inquiry.validate_for_audit(candidate, store)
            repo.add_prescription_audit(candidate)
            if inquiry is not None:
                repo.add_prescription_inquiry(inquiry)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "patient_prescription_audit",
                profile.public_ref,
                store,
                None,
                after={
                    "audit_id": candidate.id.value,
                    "reception_ref": event.public_ref,
                    "audited_at": candidate.audited_at.value.isoformat(),
                    "has_inquiry": inquiry is not None,
                },
            )
            view = _prescription_audit_view(
                candidate,
                event.public_ref,
                _tenant_store_names(uow, ctx).get(candidate.store_id, ""),
                (inquiry,) if inquiry is not None else (),
            )
            uow.commit()
            return view

    def record_patient_prescription_inquiry(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        audit_id: str,
        data: PrescriptionInquiryInput,
    ) -> PrescriptionInquiryItemView:
        """既存の処方監査へ疑義照会を連動記録する（未来日時422・記録元店舗のみ）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            audit = repo.get_prescription_audit_by_id(
                ctx.tenant_id, patient_id, PrescriptionAuditId.parse(audit_id)
            )
            if audit is None or audit.store_id not in visible_stores:
                raise ApplicationNotFoundError("対象の患者が見つかりません。")
            if audit.store_id != store:
                # 別店舗の処方監査への照会連動は入力検証（422）より先に403で拒否する。
                raise ApplicationAuthorizationError(
                    "疑義照会を連動できるのは処方監査の記録元店舗のみです。",
                    code="PRESCRIPTION_INQUIRY_STORE_MISMATCH",
                )
            inquiry = _build_prescription_inquiry(
                data,
                audit_id=audit.id,
                tenant_id=ctx.tenant_id,
                patient_id=patient_id,
                store_id=audit.store_id,
                recorded_by=ctx.user.id,
                recorded_at=now,
                new_id=PrescriptionInquiryId(self._ids.new_id()),
            )
            inquiry.validate_not_future(now)
            inquiry.validate_for_audit(audit, store)
            repo.add_prescription_inquiry(inquiry)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "patient_prescription_inquiry",
                profile.public_ref,
                store,
                None,
                after={
                    "audit_id": audit.id.value,
                    "inquiry_id": inquiry.id.value,
                    "inquired_at": inquiry.inquired_at.value.isoformat(),
                    "prescription_changed": inquiry.prescription_changed,
                },
            )
            view = _prescription_inquiry_view(inquiry)
            uow.commit()
            return view

    def list_patient_remaining_medications(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> RemainingMedicationListView:
        """残薬確認履歴を取得する（閲覧可能店舗横断・新しい受付日順・1ページ最大50件）。"""
        if page < 1 or not 1 <= page_size <= 50:
            raise ApplicationValidationError("ページ指定が不正です。")
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store, conceal_denied_store=True)
            _require_store(uow, ctx, store, "medication_history_read", now)
            repo = uow.medication_history
            visible_names = _readable_store_names(uow, ctx, now)
            visible_stores = tuple(visible_names)
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            statuses, total_count = repo.list_remaining_medications_page(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                page=page,
                page_size=page_size,
            )
            has_next = ((page - 1) * page_size + len(statuses)) < total_count
            items = tuple(
                _remaining_medication_view(
                    status,
                    reception_ref,
                    reception_at,
                    visible_names.get(status.store_id, plain_name),
                )
                for status, plain_name, reception_ref, reception_at in statuses
            )
            view = RemainingMedicationListView(
                patient_ref=profile.public_ref,
                items=items,
                total_count=total_count,
                page=page,
                page_size=page_size,
                has_next=has_next,
            )
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "patient_remaining_medications",
                profile.public_ref,
                store,
                None,
                after={
                    "page": view.page,
                    "page_size": view.page_size,
                    "returned_count": len(view.items),
                    "total_count": view.total_count,
                    "has_next": view.has_next,
                },
            )
            uow.commit()
            return view

    def register_patient_remaining_medication(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterRemainingMedicationInput,
    ) -> RemainingMedicationItemView:
        """受付に対する残薬確認を新規登録する（未来受付422・同一受付の重複409）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store, conceal_denied_store=True)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            event = _resolve_remaining_reception(
                repo, ctx.tenant_id, patient_id, data.reception_ref, visible_stores
            )
            if event.store_id != store:
                # 別店舗の受付への残薬確認登録は入力検証（422）より先に403で拒否する。
                raise ApplicationAuthorizationError(
                    "残薬確認を登録できるのは受付の記録元店舗のみです。",
                    code="REMAINING_MEDICATION_STORE_MISMATCH",
                )
            if event.is_scheduled_only or event.reference_at.value > now.value:
                # 未来受付・未実施予定への登録は同一受付重複（409）より先に422で拒否する。
                raise ApplicationValidationError(
                    "未来日時の受付または未実施予定には残薬確認を登録できません。",
                    code="FUTURE_DATETIME_NOT_ALLOWED",
                )
            if repo.get_remaining_medication_by_event(ctx.tenant_id, event.id) is not None:
                raise ApplicationConflictError(
                    "同一受付への残薬確認は登録済みです。再読み込みしてください。",
                    code="REMAINING_MEDICATION_DUPLICATE",
                )
            candidate = RemainingMedicationStatus(
                id=RemainingMedicationStatusId(self._ids.new_id()),
                tenant_id=ctx.tenant_id,
                patient_id=patient_id,
                event_id=event.id,
                store_id=event.store_id,
                confirmed=data.confirmed,
                has_remaining=data.has_remaining,
                remaining_quantity=(
                    RemainingMedicationQuantity.parse(data.remaining_quantity)
                    if data.remaining_quantity is not None
                    else None
                ),
                reason=(
                    RemainingMedicationReason.parse(data.reason)
                    if data.reason is not None
                    else None
                ),
                next_confirmation_plan=(
                    NextConfirmationPlan.parse(data.next_confirmation_plan)
                    if data.next_confirmation_plan is not None
                    else None
                ),
                recorded_by=ctx.user.id,
                recorded_at=now,
            )
            candidate.validate_not_future_reception(
                event.reference_at,
                now,
                is_scheduled_only=event.is_scheduled_only,
            )
            repo.add_remaining_medication(candidate)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "patient_remaining_medication",
                profile.public_ref,
                store,
                None,
                after={
                    "remaining_medication_id": candidate.id.value,
                    "reception_ref": event.public_ref,
                    "confirmed": candidate.confirmed,
                    "has_remaining": candidate.has_remaining,
                },
            )
            view = _remaining_medication_view(
                candidate,
                event.public_ref,
                event.reference_at,
                _tenant_store_names(uow, ctx).get(candidate.store_id, ""),
            )
            uow.commit()
            return view

    def update_patient_profile(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: UpdatePatientProfileInput,
    ) -> PatientDetailProfileView:
        """患者頭書きを版番号付きで更新する（過去確定スナップショットは不変）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            if data.version != profile.version:
                raise ApplicationConflictError(
                    "患者頭書きが更新されています。再読み込みしてください。"
                )
            updated = ClinicalProfile(
                allergies=tuple(value.strip() for value in data.allergies if value.strip()),
                adverse_reactions=tuple(
                    value.strip() for value in data.adverse_reactions if value.strip()
                ),
                full_name=profile.full_name,
                full_name_kana=profile.full_name_kana,
                birth_date=profile.birth_date,
                sex=profile.sex,
                has_ongoing_precaution=data.has_ongoing_precaution,
                updated_at=now,
                concomitant_medications=tuple(
                    MedicationEntry(
                        brand_name=item.brand_name,
                        generic_name=item.generic_name,
                        ingredient_name=item.ingredient_name,
                    )
                    for item in data.concomitant_medications
                ),
                primary_pharmacist_consent_store_id=profile.primary_pharmacist_consent_store_id,
                primary_pharmacist_consent_from=profile.primary_pharmacist_consent_from,
                primary_pharmacist_consent_to=profile.primary_pharmacist_consent_to,
                specific_management_target=profile.specific_management_target,
                specific_management_valid_from=profile.specific_management_valid_from,
                specific_management_valid_to=profile.specific_management_valid_to,
                public_ref=profile.public_ref,
                height_cm=data.height_cm,
                weight_kg=data.weight_kg,
                address=data.address,
                phone=data.phone,
                version=profile.version,
            )
            repo.save_profile(ctx.tenant_id, patient_id, updated)
            latest_tuple, _ = repo.list_events_page(
                ctx.tenant_id,
                patient_id,
                visible_stores,
                actual_until=now,
                page=1,
                page_size=1,
            )
            today_jst = now.value.astimezone(JAPAN_TIME).date()
            last_visit = _last_visit_date(latest_tuple, now)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "update",
                "patient_profile",
                profile.public_ref,
                store,
                None,
                after={"version": profile.version + 1},
            )
            uow.commit()
            return _detail_profile_view(
                replace(updated, version=profile.version + 1), today_jst, last_visit
            )

    def create_patient_event(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: PatientEventInput,
    ) -> EventView:
        """公開参照キーの患者へ新規受付を記録し、作成したイベントを返す。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, ctx, store)
            _require_store(uow, ctx, store, "medication_history_write", now)
            repo = uow.medication_history
            visible_stores = tuple(_readable_store_names(uow, ctx, now))
            patient_id, _profile = _resolve_detail_patient(uow, ctx, patient_ref)
            _require_patient_visible(
                repo, ctx.tenant_id, patient_id, visible_stores, actual_until=now
            )
            event = self._create_event(
                uow,
                ctx,
                now,
                store,
                patient_id,
                NewEventInput(
                    patient_id.value,
                    data.event_type_id,
                    data.occurred_at,
                    data.scheduled_at,
                    data.dispensed_medications,
                ),
                hide_patient_in_audit=True,
            )
            store_names = uow.tenant_access.list_tenant_store_names(ctx.tenant_id)
            uow.commit()
            return _event_view(event, store_names=store_names, now=now)

    def create_event(
        self, actor_id: str, tenant_id: str, store_id: str, data: NewEventInput
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            patient = CarePatientId.parse(data.patient_id)
            self._require_registered_patient(uow, ctx, patient)
            event = self._create_event(uow, ctx, now, store, patient, data)
            uow.commit()
            return EventVersion(event.id.value, event.version)

    def import_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> EventVersion:
        try:
            return self._import_reception_once(
                actor_id, tenant_id, store_id, patient_id, payload, file_name=file_name
            )
        except ApplicationConflictError as exc:
            if exc.code != "NSIPS_IMPORT_CONFLICT":
                raise
            return self._replay_reception_after_conflict(
                actor_id, tenant_id, store_id, payload, file_name=file_name, cause=exc
            )

    def _import_reception_once(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_id: str,
        payload: str,
        *,
        file_name: str | None,
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name, named = self._resolve_import_file_name(file_name, "json")
            repo = uow.medication_history
            existing_ledger = (
                repo.get_nsips_import_file_by_key(
                    ctx.tenant_id,
                    store,
                    NsipsFileId(parsed_name.file_id),
                    NsipsOperation(parsed_name.operation),
                )
                if named
                else None
            )
            if existing_ledger is not None and existing_ledger.status is NsipsImportStatus.APPLIED:
                event = self._applied_ledger_event(uow, ctx, store, existing_ledger)
                if event is not None:
                    nsips_import_file_id_context.set(existing_ledger.id.value)
                    return EventVersion(event.id.value, event.version)
                raise ApplicationConflictError("同一のNSIPS取込ファイルが競合しました。")
            if (
                existing_ledger is not None
                and existing_ledger.status is NsipsImportStatus.FAILED
                and existing_ledger.failure_kind != "conflict"
            ):
                self._raise_existing_json_failure(existing_ledger)
            if existing_ledger is None:
                ledger = self._new_import_ledger(
                    uow,
                    ctx,
                    now,
                    store,
                    parsed_name,
                    payload,
                    payload_format="json",
                    patient_id=CarePatientId.parse(patient_id),
                )
            elif existing_ledger.status is NsipsImportStatus.FAILED:
                # 競合失敗の再送は今回の本文・患者で再処理し、同じ台帳へ上書きする。
                ledger = replace(
                    existing_ledger,
                    raw_payload=payload,
                    patient_id=CarePatientId.parse(patient_id),
                )
            else:
                ledger = existing_ledger
            try:
                with uow.nested_transaction():
                    event, target_ids, result_pairs = self._apply_json_operation(
                        uow, ctx, now, store, patient_id, ledger.raw_payload, ledger
                    )
            except ApplicationValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                details = dict(exc.details)
                details["import_file_id"] = ledger.id.value
                raise ApplicationValidationError(
                    exc.message, code=exc.code, details=details
                ) from exc
            except ApplicationConflictError as exc:
                if exc.code == "NSIPS_IMPORT_CONFLICT":
                    raise
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                conflict_details = dict(exc.details)
                conflict_details["import_file_id"] = ledger.id.value
                raise ApplicationConflictError(
                    exc.message,
                    code=exc.code,
                    details=conflict_details,
                    state_impact=exc.state_impact,
                ) from exc
            except _NsipsTargetNotFoundError:
                not_found = _nsips_target_not_found(ledger.id.value)
                self._record_exception_failure(uow, ledger, not_found, now)
                uow.commit()
                raise not_found from None
            applied = ledger.mark_applied(
                processed_at=now,
                target_event_id=event.id,
                target_event_ids=target_ids,
                result_receipts=result_pairs,
            )
            repo.update_nsips_import_file(applied)
            uow.commit()
            nsips_import_file_id_context.set(ledger.id.value)
            return EventVersion(event.id.value, event.version)

    def _replay_reception_after_conflict(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None,
        cause: ApplicationConflictError,
    ) -> EventVersion:
        if file_name is None:
            raise cause
        with self._operation(actor_id, tenant_id) as (uow, ctx, _now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", _now)
            parsed_name = self._file_name_parser.parse(file_name)
            ledger = uow.medication_history.get_nsips_import_file_by_key(
                ctx.tenant_id,
                store,
                NsipsFileId(parsed_name.file_id),
                NsipsOperation(parsed_name.operation),
            )
            event = (
                self._applied_ledger_event(uow, ctx, store, ledger)
                if ledger is not None and ledger.status is NsipsImportStatus.APPLIED
                else None
            )
            if ledger is None or event is None:
                raise cause
            nsips_import_file_id_context.set(ledger.id.value)
            return EventVersion(event.id.value, event.version)

    def _apply_json_operation(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        patient_id: str,
        payload: str,
        ledger: NsipsImportFile,
    ) -> tuple[CareEvent, tuple[CareEventId, ...], tuple[tuple[str, str], ...]]:
        """JSON の操作を適用し、代表イベント・対象集合・受付別結果を返す。

        更新は本文の受付番号で登録対象を特定し、複数受付の登録（CSV 等の
        形式またぎを含む）へは該当 1 件だけを反映して対象集合全体を引き継ぐ。
        本文の受付番号が登録対象に含まれない場合は対象なしとして拒否する。
        """
        repo = uow.medication_history
        received = self._parser.parse(payload)
        patient = CarePatientId.parse(patient_id)
        if received.patient_id is not None and received.patient_id != patient.value:
            raise ApplicationValidationError("受付データの患者IDが選択中の患者と一致しません。")
        operation = ledger.operation
        registration: NsipsImportFile | None = None
        if operation in (NsipsOperation.UPDATE, NsipsOperation.DELETE, NsipsOperation.BULK):
            registration = repo.find_active_applied_nsips_registration(
                ctx.tenant_id, store, ledger.file_id
            )
        if operation is NsipsOperation.DELETE:
            if registration is None:
                raise _NsipsTargetNotFoundError
            return self._unlink_registration_targets(
                uow, ctx, now, store, registration, patient, received.receipt_id
            )
        if operation is NsipsOperation.UPDATE or (
            operation is NsipsOperation.BULK and registration is not None
        ):
            if registration is None:
                raise _NsipsTargetNotFoundError
            targets = tuple(self._registration_targets(registration))
            event = repo.get_event_by_receipt(ctx.tenant_id, store, received.receipt_id)
            if event is None or event.id not in set(targets):
                raise _NsipsTargetNotFoundError
            if received.received_at > now.value:
                raise ApplicationValidationError("未来の受付日時は指定できません。")
            if event.patient_id != patient:
                raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
            mutated = event.apply_nsips_change(
                receipt_version=(event.nsips_receipt_version or 0) + 1,
                version=event.version,
                occurred_at=AwareDatetime(received.received_at),
            )
            if mutated.occurred_at.value.isoformat() != event.occurred_at.value.isoformat():
                # CSV の内容ハッシュには受付日時が含まれる。
                mutated = replace(mutated, source_content_hash=None)
            repo.update_event_csv_state(mutated, event.version)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "update",
                "care_event_nsips_import",
                mutated.id.value,
                store,
                patient.value,
                after={"event_type_id": mutated.event_type_id, "version": mutated.version},
            )
            return mutated, targets, ((received.receipt_id, mutated.id.value),)
        if received.received_at > now.value:
            raise ApplicationValidationError("未来の受付日時は指定できません。")
        self._require_registered_patient(uow, ctx, patient)
        # UoW は読み取り前に書き込みを直列化する。照合と登録を同じトランザクションで行う。
        existing = repo.get_event_by_receipt(ctx.tenant_id, store, received.receipt_id)
        if existing is not None:
            if existing.patient_id != patient or existing.occurred_at.value != received.received_at:
                raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "care_event_nsips_import",
                existing.id.value,
                store,
                patient.value,
                after={"event_type_id": existing.event_type_id, "version": existing.version},
            )
            return existing, (existing.id,), ((received.receipt_id, existing.id.value),)
        if not any(item.active and item.id == "prescription" for item in _event_types(uow, ctx)):
            raise ApplicationValidationError(
                "受付取込用のイベント種別が利用できないため、取込できません。"
            )
        created = self._create_event(
            uow,
            ctx,
            now,
            store,
            patient,
            NewEventInput(patient.value, "prescription", received.received_at),
            source_receipt_id=received.receipt_id,
        )
        return created, (created.id,), ((received.receipt_id, created.id.value),)

    def _unlink_registration_targets(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        registration: NsipsImportFile,
        patient: CarePatientId,
        fallback_receipt_id: str,
    ) -> tuple[CareEvent, tuple[CareEventId, ...], tuple[tuple[str, str], ...]]:
        """登録対象の紐付けをすべて解除し、代表イベント・対象集合・受付別結果を返す。"""
        repo = uow.medication_history
        events: list[CareEvent] = []
        for target_id in self._registration_targets(registration):
            event = repo.get_event(ctx.tenant_id, store, target_id)
            if event is None:
                continue
            if event.patient_id != patient:
                raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
            events.append(event)
        if not events:
            raise _NsipsTargetNotFoundError
        pairs = tuple(
            (
                repo.get_event_source_receipt_id(ctx.tenant_id, store, event.id)
                or fallback_receipt_id,
                event.id.value,
            )
            for event in events
        )
        for event in events:
            repo.unlink_event_nsips_source(ctx.tenant_id, store, event.id)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "update",
                "care_event_nsips_import",
                event.id.value,
                store,
                event.patient_id.value,
                after={"event_type_id": event.event_type_id, "version": event.version},
            )
        return events[0], tuple(event.id for event in events), pairs

    @staticmethod
    def _require_registered_patient(
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        patient: CarePatientId,
    ) -> None:
        if uow.medication_history.get_profile(ctx.tenant_id, patient) is None:
            raise ApplicationNotFoundError("対象の患者が見つかりません。")

    def _create_event(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        patient: CarePatientId,
        data: NewEventInput,
        *,
        source_receipt_id: str | None = None,
        hide_patient_in_audit: bool = False,
    ) -> CareEvent:
        repo = uow.medication_history
        type_id, type_name = _resolve_event_type(uow, ctx, data.event_type_id)
        if data.occurred_at is None and data.scheduled_at is None:
            raise ApplicationValidationError("発生日時または予定日時のいずれかを指定してください。")
        if data.scheduled_at is not None and type_id != "follow_up":
            raise ApplicationValidationError("予定日時はフォローアップイベントでのみ指定できます。")
        scheduled: AwareDatetime | None
        if data.occurred_at is None and data.scheduled_at is not None:
            scheduled = AwareDatetime(data.scheduled_at)
            occurred = scheduled
            is_scheduled_only = True
        else:
            assert data.occurred_at is not None
            occurred = AwareDatetime(data.occurred_at)
            if occurred.value > now.value:
                raise ApplicationValidationError(
                    "未来日時の実績イベントは作成できません。",
                    code="FUTURE_DATETIME_NOT_ALLOWED",
                )
            scheduled = AwareDatetime(data.scheduled_at) if data.scheduled_at is not None else None
            is_scheduled_only = False
        settings = repo.get_settings(ctx.tenant_id, None).resolve(
            repo.get_settings(ctx.tenant_id, store), type_id
        )
        dispensed = tuple(
            MedicationEntry(
                brand_name=item.brand_name,
                generic_name=item.generic_name,
                ingredient_name=item.ingredient_name,
            )
            for item in data.dispensed_medications
        )
        event = CareEvent(
            CareEventId(self._ids.new_id()),
            ctx.tenant_id,
            patient,
            store,
            type_id,
            type_name,
            occurred,
            now,
            ctx.user.id,
            settings,
            scheduled_at=scheduled,
            is_scheduled_only=is_scheduled_only,
            dispensed_medications=dispensed,
            public_ref=self._new_public_ref(uow, ctx.tenant_id),
        )
        repo.add_event(event, source_receipt_id=source_receipt_id)
        _audit(
            uow,
            ctx,
            self._ids,
            now,
            "create",
            "care_event" if source_receipt_id is None else "care_event_nsips_import",
            event.id.value,
            store,
            None if hide_patient_in_audit else patient.value,
            after={"event_type_id": event.event_type_id, "version": event.version},
        )
        return event

    def import_csv_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> NsipsCsvImportView:
        """NSIPSのCSV全文を台帳経路で取り込む（ファイル名で操作・冪等を判定する）。"""
        try:
            return self._import_csv_once(
                actor_id, tenant_id, store_id, payload, file_name=file_name
            )
        except ApplicationConflictError as exc:
            if exc.code != "NSIPS_IMPORT_CONFLICT":
                raise
            return self._replay_csv_after_conflict(
                actor_id, tenant_id, store_id, payload, file_name=file_name, cause=exc
            )

    def _import_csv_once(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None,
    ) -> NsipsCsvImportView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name, named = self._resolve_import_file_name(file_name, "csv")
            repo = uow.medication_history
            existing_ledger = (
                repo.get_nsips_import_file_by_key(
                    ctx.tenant_id,
                    store,
                    NsipsFileId(parsed_name.file_id),
                    NsipsOperation(parsed_name.operation),
                )
                if named
                else None
            )
            if existing_ledger is not None and existing_ledger.status is NsipsImportStatus.APPLIED:
                results = self._csv_replay_results(uow, ctx, store, existing_ledger)
                nsips_import_file_id_context.set(existing_ledger.id.value)
                return NsipsCsvImportView(results=tuple(results))
            if (
                existing_ledger is not None
                and existing_ledger.status is NsipsImportStatus.FAILED
                and existing_ledger.failure_kind != "conflict"
            ):
                self._raise_existing_csv_failure(existing_ledger)
            if existing_ledger is None:
                ledger = self._new_import_ledger(
                    uow,
                    ctx,
                    now,
                    store,
                    parsed_name,
                    payload,
                    payload_format="csv",
                )
            elif existing_ledger.status is NsipsImportStatus.FAILED:
                # 競合失敗の再送は今回の本文で再処理し、同じ台帳へ上書きする。
                ledger = replace(existing_ledger, raw_payload=payload)
            else:
                ledger = existing_ledger
            try:
                with uow.nested_transaction():
                    parsed_csv = self._parse_csv_payload(ledger.raw_payload, now)
                    results, target_ids = self._apply_csv_operation(
                        uow, ctx, now, store, parsed_csv, ledger
                    )
            except NsipsCsvValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                raise _with_import_file_id(exc, ledger.id.value) from exc
            except ApplicationConflictError as exc:
                if exc.code == "NSIPS_IMPORT_CONFLICT":
                    raise
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                conflict_details = dict(exc.details)
                conflict_details["import_file_id"] = ledger.id.value
                raise ApplicationConflictError(
                    exc.message,
                    code=exc.code,
                    details=conflict_details,
                    state_impact=exc.state_impact,
                ) from exc
            except _NsipsTargetNotFoundError:
                not_found = _nsips_target_not_found(ledger.id.value)
                self._record_exception_failure(uow, ledger, not_found, now)
                uow.commit()
                raise not_found from None
            applied = ledger.mark_applied(
                processed_at=now,
                target_event_id=target_ids[0] if target_ids else None,
                target_event_ids=tuple(target_ids),
                result_receipts=tuple((result.receipt_id, result.event_id) for result in results),
            )
            repo.update_nsips_import_file(applied)
            uow.commit()
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsCsvImportView(results=tuple(results))

    def _replay_csv_after_conflict(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None,
        cause: ApplicationConflictError,
    ) -> NsipsCsvImportView:
        if file_name is None:
            raise cause
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name = self._file_name_parser.parse(file_name)
            ledger = uow.medication_history.get_nsips_import_file_by_key(
                ctx.tenant_id,
                store,
                NsipsFileId(parsed_name.file_id),
                NsipsOperation(parsed_name.operation),
            )
            if ledger is None or ledger.status is not NsipsImportStatus.APPLIED:
                raise cause
            results = self._csv_replay_results(uow, ctx, store, ledger)
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsCsvImportView(results=tuple(results))

    def _parse_csv_payload(self, payload: str, now: AwareDatetime) -> ParsedNsipsCsv:
        parsed = self._csv_parser.parse(payload)
        future_errors = [
            CsvRowError(
                row=receipt.first_row,
                column="received_at",
                reason="受付日時は未来日時を指定できません。",
            )
            for receipt in parsed.receipts
            if receipt.received_at > now.value
        ]
        if future_errors:
            raise NsipsCsvValidationError(
                "CSVの検証に失敗しました。", row_errors=tuple(future_errors)
            )
        return parsed

    def _apply_csv_operation(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        parsed_csv: ParsedNsipsCsv,
        ledger: NsipsImportFile,
    ) -> tuple[list[NsipsCsvReceiptResult], list[CareEventId]]:
        repo = uow.medication_history
        operation = ledger.operation
        registration: NsipsImportFile | None = None
        if operation in (NsipsOperation.UPDATE, NsipsOperation.DELETE, NsipsOperation.BULK):
            registration = repo.find_active_applied_nsips_registration(
                ctx.tenant_id, store, ledger.file_id
            )
        if operation is NsipsOperation.DELETE:
            if registration is None:
                raise _NsipsTargetNotFoundError
            targets = self._registration_targets(registration)
            if not targets:
                raise _NsipsTargetNotFoundError
            results: list[NsipsCsvReceiptResult] = []
            receipt_ids = [receipt.receipt_id for receipt in parsed_csv.receipts]
            for index, target_id in enumerate(targets):
                event = repo.get_event(ctx.tenant_id, store, target_id)
                if event is None:
                    continue
                # 削除対象の受付番号は解除前の生の紐付けから特定し、削除本文の順序に依存しない。
                live_receipt_id = repo.get_event_source_receipt_id(ctx.tenant_id, store, target_id)
                if live_receipt_id is None:
                    live_receipt_id = receipt_ids[index] if index < len(receipt_ids) else ""
                repo.unlink_event_nsips_source(ctx.tenant_id, store, target_id)
                _audit(
                    uow,
                    ctx,
                    self._ids,
                    now,
                    "update",
                    "care_event_nsips_import",
                    event.id.value,
                    store,
                    event.patient_id.value,
                    after={"event_type_id": event.event_type_id, "version": event.version},
                )
                results.append(
                    NsipsCsvReceiptResult(
                        receipt_id=live_receipt_id,
                        event_id=target_id.value,
                        version=event.version,
                        public_ref=event.public_ref,
                        patient_id=event.patient_id.value,
                        created_patient=False,
                        applied="deleted",
                    )
                )
            return results, list(targets)
        if operation is NsipsOperation.UPDATE or (
            operation is NsipsOperation.BULK and registration is not None
        ):
            if registration is None:
                raise _NsipsTargetNotFoundError
            allowed = set(self._registration_targets(registration))
            results = []
            for receipt in parsed_csv.receipts:
                existing_event = repo.get_event_by_receipt(ctx.tenant_id, store, receipt.receipt_id)
                if existing_event is None or existing_event.id not in allowed:
                    raise _NsipsTargetNotFoundError
                results.append(self._import_csv_receipt(uow, ctx, now, store, receipt))
            # 部分更新でも台帳の対象集合は登録全体を引き継ぎ、後続の全体削除に備える
            return results, list(self._registration_targets(registration))
        results = [
            self._import_csv_receipt(uow, ctx, now, store, receipt)
            for receipt in parsed_csv.receipts
        ]
        return results, [CareEventId(result.event_id) for result in results]

    def _csv_replay_results(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        store: StoreId,
        ledger: NsipsImportFile,
    ) -> list[NsipsCsvReceiptResult]:
        """適用済み台帳の保存結果から再送応答を組み立てる（再送本文には依存しない）。"""
        pairs = ledger.result_receipts
        if not pairs:
            # 受付別結果の未保持行は保存本文と対象集合の順序で組み立てる。
            try:
                parsed_csv = self._csv_parser.parse(ledger.raw_payload)
                receipt_ids = [receipt.receipt_id for receipt in parsed_csv.receipts]
            except NsipsCsvValidationError:
                receipt_ids = []
            pairs = tuple(
                (
                    receipt_ids[index] if index < len(receipt_ids) else "",
                    target_id.value,
                )
                for index, target_id in enumerate(self._registration_targets(ledger))
            )
        repo = uow.medication_history
        results: list[NsipsCsvReceiptResult] = []
        for receipt_id, event_id in pairs:
            event = repo.get_event(ctx.tenant_id, store, CareEventId(event_id))
            if event is None:
                continue
            results.append(
                NsipsCsvReceiptResult(
                    receipt_id=receipt_id,
                    event_id=event.id.value,
                    version=event.version,
                    public_ref=event.public_ref,
                    patient_id=event.patient_id.value,
                    created_patient=False,
                    applied="skipped",
                )
            )
        return results

    def _resolve_import_file_name(
        self, file_name: str | None, extension: str
    ) -> tuple[ParsedNsipsFileName, bool]:
        if file_name is not None:
            return self._file_name_parser.parse(file_name), True
        raw_id = self._ids.new_id()
        file_id = (
            "".join(
                char if char.isascii() and (char.isalnum() or char in "-_") else "-"
                for char in raw_id
            )[:128]
            or "legacy"
        )
        return (
            ParsedNsipsFileName(
                file_name=f"A{file_id}.{extension}", operation="register", file_id=file_id
            ),
            False,
        )

    def _new_import_ledger(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        parsed_name: ParsedNsipsFileName,
        payload: str,
        *,
        payload_format: Literal["json", "csv"],
        patient_id: CarePatientId | None = None,
    ) -> NsipsImportFile:
        ledger = NsipsImportFile.receive(
            id=NsipsImportFileId(self._ids.new_id()),
            tenant_id=ctx.tenant_id,
            store_id=store,
            file_name=NsipsFileName(parsed_name.file_name),
            file_id=NsipsFileId(parsed_name.file_id),
            operation=NsipsOperation(parsed_name.operation),
            received_at=now,
            raw_payload=payload,
            recorded_by=ctx.user.id,
            payload_format=payload_format,
            patient_id=patient_id,
        )
        uow.medication_history.add_nsips_import_file(ledger)
        return ledger

    def _raise_existing_json_failure(self, ledger: NsipsImportFile) -> NoReturn:
        """失敗済み台帳の保存失敗を再送へ返却する（保存本文の再処理はしない）。"""
        nsips_import_file_id_context.set(ledger.id.value)
        reason = (
            ledger.failure_reason.value
            if ledger.failure_reason is not None
            else "受付データの形式が正しくありません。"
        )
        if ledger.failure_kind == "not_found" or (
            ledger.failure_kind is None and reason == _NSIPS_TARGET_NOT_FOUND_MESSAGE
        ):
            raise _nsips_target_not_found(ledger.id.value)
        if ledger.failure_kind == "conflict":
            raise ApplicationConflictError(
                reason,
                code=ledger.failure_code,
                details={"import_file_id": ledger.id.value},
            )
        raise ApplicationValidationError(
            reason,
            code=ledger.failure_code,
            details={"import_file_id": ledger.id.value},
        )

    def _raise_existing_csv_failure(self, ledger: NsipsImportFile) -> NoReturn:
        """失敗済み台帳の保存失敗を再送へ返却する（時刻・本文に依存せず再処理しない）。"""
        nsips_import_file_id_context.set(ledger.id.value)
        reason = (
            ledger.failure_reason.value
            if ledger.failure_reason is not None
            else "CSVの検証に失敗しました。"
        )
        if ledger.failure_kind == "not_found" or (
            ledger.failure_kind is None and reason == _NSIPS_TARGET_NOT_FOUND_MESSAGE
        ):
            raise _nsips_target_not_found(ledger.id.value)
        if ledger.failure_kind == "conflict":
            raise ApplicationConflictError(
                reason,
                code=ledger.failure_code,
                details={"import_file_id": ledger.id.value},
            )
        row_errors = tuple(
            CsvRowError(row=row, column=column, reason=row_reason)
            for row, column, row_reason in ledger.failure_row_errors
        )
        details: dict[str, str | int | float | bool | None] = {
            "import_file_id": ledger.id.value,
            "error_count": len(row_errors),
        }
        if ledger.failure_column_count is not None:
            details["column_count"] = ledger.failure_column_count
        raise NsipsCsvValidationError(
            reason,
            code=ledger.failure_code,
            row_errors=row_errors,
            details=details,
        )

    @staticmethod
    def _can_read_import_ledger(
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        store: StoreId,
        now: AwareDatetime,
    ) -> bool:
        """台帳の生データ閲覧権限（店舗別閲覧権限）を持つかどうかを判定する。"""
        record = uow.tenant_access.get_store_access_record(store)
        if record is None or record.tenant_id != ctx.tenant_id:
            return False
        if not is_tenant_operation_allowed_in_store_mode(
            "medication_history_read", uow.tenant_access.store_access_mode(record)
        ):
            return False
        perm = uow.tenant_access.get_active_permission(
            ctx.tenant_id, ctx.user.id, "medication_history_read", store
        )
        return perm is not None and perm.is_active_at(now)

    def _record_import_failure(
        self,
        uow: MedicationHistoryUnitOfWork,
        ledger: NsipsImportFile,
        reason: str,
        now: AwareDatetime,
        *,
        code: str | None = None,
        kind: Literal["validation", "conflict", "not_found"] | None = None,
        row_errors: tuple[CsvRowError, ...] = (),
        column_count: int | None = None,
    ) -> None:
        failed = ledger.mark_failed(
            failure_reason=NsipsFailureReason(reason),
            processed_at=now,
            failure_code=code,
            failure_kind=kind,
            failure_row_errors=tuple(
                (entry.row, entry.column, entry.reason) for entry in row_errors
            ),
            failure_column_count=column_count,
        )
        uow.medication_history.update_nsips_import_file(failed)

    def _record_exception_failure(
        self,
        uow: MedicationHistoryUnitOfWork,
        ledger: NsipsImportFile,
        exc: ApplicationError,
        now: AwareDatetime,
    ) -> None:
        """例外から失敗コード・種別・安全詳細を取り出して失敗台帳へ記録する。"""
        row_errors: tuple[CsvRowError, ...] = (
            exc.row_errors if isinstance(exc, NsipsCsvValidationError) else ()
        )
        column_count_raw = exc.details.get("column_count")
        self._record_import_failure(
            uow,
            ledger,
            _nsips_failure_reason(exc),
            now,
            code=exc.code,
            kind=_nsips_failure_kind(exc),
            row_errors=row_errors,
            column_count=column_count_raw if type(column_count_raw) is int else None,
        )

    @staticmethod
    def _registration_targets(record: NsipsImportFile) -> tuple[CareEventId, ...]:
        if record.target_event_ids:
            return record.target_event_ids
        return (record.target_event_id,) if record.target_event_id is not None else ()

    def _applied_ledger_event(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        store: StoreId,
        ledger: NsipsImportFile,
    ) -> CareEvent | None:
        target = ledger.target_event_id
        if target is None and ledger.target_event_ids:
            target = ledger.target_event_ids[0]
        if target is None:
            return None
        return uow.medication_history.get_event(ctx.tenant_id, store, target)

    def _require_import_ledger(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        store: StoreId,
        import_file_id: str,
    ) -> NsipsImportFile:
        try:
            ledger_id = NsipsImportFileId.parse(import_file_id)
        except DomainValidationError:
            raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。") from None
        ledger = uow.medication_history.get_nsips_import_file(ctx.tenant_id, store, ledger_id)
        if ledger is None:
            raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。")
        return ledger

    def _ledger_view(
        self, record: NsipsImportFile, *, include_raw_payload: bool = True
    ) -> NsipsImportFileView:
        return NsipsImportFileView(
            id=record.id.value,
            store_id=record.store_id.value,
            file_name=record.file_name.value,
            file_id=record.file_id.value,
            operation=cast(NsipsOperationLiteral, record.operation.value),
            status=cast(NsipsImportStatusLiteral, record.status.value),
            received_at=record.received_at.value,
            raw_payload=record.raw_payload if include_raw_payload else "",
            target_event_id=record.target_event_id.value if record.target_event_id else None,
            target_event_ids=tuple(target.value for target in record.target_event_ids),
            processed_at=record.processed_at.value if record.processed_at else None,
            failure_reason=record.failure_reason.value if record.failure_reason else None,
            retention_until=record.retention_until.value if record.retention_until else None,
        )

    def _import_csv_receipt(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        receipt: NsipsCsvReceipt,
    ) -> NsipsCsvReceiptResult:
        repo = uow.medication_history
        patient_id, created_patient = self._resolve_csv_patient(uow, ctx, now, store, receipt)
        content_hash = _receipt_content_hash(receipt)
        dispensed = tuple(
            MedicationEntry(
                brand_name=drug.drug_name,
                drug_code=drug.drug_code,
                dosage=drug.dosage,
                dose_per_time=drug.dose_per_time,
                frequency_per_day=drug.frequency_per_day,
                days=drug.days,
                dispensed_quantity=drug.dispensed_quantity,
            )
            for drug in receipt.drugs
        )
        existing = repo.get_event_by_receipt(ctx.tenant_id, store, receipt.receipt_id)
        if existing is None:
            event = CareEvent(
                CareEventId(self._ids.new_id()),
                ctx.tenant_id,
                patient_id,
                store,
                "prescription",
                COMMON_EVENT_TYPES["prescription"],
                AwareDatetime(receipt.received_at),
                now,
                ctx.user.id,
                repo.get_settings(ctx.tenant_id, None).resolve(
                    repo.get_settings(ctx.tenant_id, store), "prescription"
                ),
                public_ref=self._new_public_ref(uow, ctx.tenant_id),
                source_content_hash=content_hash,
                nsips_receipt_version=1,
                dispensed_medications=dispensed,
            )
            repo.add_event(event, source_receipt_id=receipt.receipt_id)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "care_event_nsips_csv_import",
                event.id.value,
                store,
                patient_id.value,
                after={"event_type_id": event.event_type_id, "version": event.version},
            )
            return NsipsCsvReceiptResult(
                receipt.receipt_id,
                event.id.value,
                event.version,
                event.public_ref,
                patient_id.value,
                created_patient,
                "created",
            )
        if existing.patient_id != patient_id:
            raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
        if existing.source_content_hash == content_hash:
            return NsipsCsvReceiptResult(
                receipt.receipt_id,
                existing.id.value,
                existing.version,
                existing.public_ref,
                patient_id.value,
                created_patient,
                "skipped",
            )
        overwritten = existing.apply_csv_overwrite(
            occurred_at=AwareDatetime(receipt.received_at),
            dispensed_medications=dispensed,
            source_content_hash=content_hash,
            nsips_receipt_version=(existing.nsips_receipt_version or 0) + 1,
        )
        repo.update_event_csv_state(overwritten, existing.version)
        _audit(
            uow,
            ctx,
            self._ids,
            now,
            "update",
            "care_event_nsips_csv_import",
            overwritten.id.value,
            store,
            patient_id.value,
            after={"event_type_id": overwritten.event_type_id, "version": overwritten.version},
        )
        return NsipsCsvReceiptResult(
            receipt.receipt_id,
            overwritten.id.value,
            overwritten.version,
            overwritten.public_ref,
            patient_id.value,
            created_patient,
            "overwrote",
        )

    def _resolve_csv_patient(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId,
        receipt: NsipsCsvReceipt,
    ) -> tuple[CarePatientId, bool]:
        """保険証で患者を照合し、未登録ならレセコンID・NSIPS氏名で特定・登録する。"""
        repo = uow.medication_history
        found = repo.find_patient_by_external_id(
            ctx.tenant_id,
            store,
            "insurance",
            receipt.insurance_symbol,
            receipt.insurance_number,
        )
        if found is None:
            by_rececon = repo.find_patient_by_external_id(
                ctx.tenant_id, store, "rececon", receipt.rececon_patient_id, ""
            )
            if by_rececon is not None:
                repo.link_external_id(
                    ctx.tenant_id,
                    store,
                    "insurance",
                    receipt.insurance_symbol,
                    receipt.insurance_number,
                    by_rececon,
                    now,
                )
                self._sync_csv_patient_name(uow, ctx, now, by_rececon, receipt)
                return by_rececon, False
            patient_id = CarePatientId(self._ids.new_id())
            repo.add_profile(
                ctx.tenant_id,
                patient_id,
                ClinicalProfile(
                    allergies=(),
                    adverse_reactions=(),
                    full_name=receipt.patient_name,
                    full_name_kana=receipt.patient_name_kana,
                    birth_date=receipt.birth_date,
                    sex=PatientSex(receipt.sex),
                    updated_at=now,
                    public_ref=self._new_patient_public_ref(uow, ctx.tenant_id),
                ),
            )
            repo.link_external_id(
                ctx.tenant_id,
                store,
                "insurance",
                receipt.insurance_symbol,
                receipt.insurance_number,
                patient_id,
                now,
            )
            repo.link_external_id(
                ctx.tenant_id,
                store,
                "rececon",
                receipt.rececon_patient_id,
                "",
                patient_id,
                now,
            )
            return patient_id, True
        mapped = repo.find_patient_by_external_id(
            ctx.tenant_id, store, "rececon", receipt.rececon_patient_id, ""
        )
        if mapped is not None and mapped != found:
            raise ApplicationConflictError("同じレセコン患者番号が別の患者に紐付いています。")
        self._sync_csv_patient_name(uow, ctx, now, found, receipt)
        if mapped is None:
            repo.link_external_id(
                ctx.tenant_id, store, "rececon", receipt.rececon_patient_id, "", found, now
            )
        return found, False

    def _sync_csv_patient_name(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        patient_id: CarePatientId,
        receipt: NsipsCsvReceipt,
    ) -> None:
        """NSIPS氏名が変わっていれば患者頭書きを上書きする。"""
        repo = uow.medication_history
        profile = repo.get_profile(ctx.tenant_id, patient_id)
        if profile is None:
            raise ApplicationConflictError("患者頭書きが見つかりません。")
        if profile.full_name != receipt.patient_name:
            repo.save_profile(
                ctx.tenant_id,
                patient_id,
                replace(profile, full_name=receipt.patient_name, updated_at=now),
            )

    def _new_public_ref(self, uow: MedicationHistoryUnitOfWork, tenant_id: TenantId) -> str:
        """公開参照キーを重複なく採番する。"""
        repo = uow.medication_history
        while True:
            public_ref = f"cev_{secrets.token_hex(6)}"
            if repo.get_event_by_public_ref(tenant_id, public_ref) is None:
                return public_ref

    def _new_patient_public_ref(self, uow: MedicationHistoryUnitOfWork, tenant_id: TenantId) -> str:
        """患者公開参照キーを重複なく採番する。"""
        repo = uow.medication_history
        while True:
            public_ref = f"pat_{secrets.token_hex(6)}"
            if repo.get_profile_by_public_ref(tenant_id, public_ref) is None:
                return public_ref

    def record_draft(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: DraftInput
    ) -> EventVersion:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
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
                now=now,
                occurred_at=(
                    AwareDatetime(data.occurred_at) if data.occurred_at is not None else None
                ),
            )
            uow.medication_history.update_event(event)
            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    on_behalf_of_user_id=on_behalf_of_uid,
                    operation_type="update",
                    resource_type="care_event_draft",
                    resource_id=event.id.value,
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    before_summary=before_summary,
                    after_summary={
                        "version": event.version,
                        "entry_count": len(entries),
                        "is_proxy": on_behalf_of_uid is not None,
                    },
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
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
            _require_store(uow, ctx, store, "medication_history_confirm", now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            before_version = event.version
            proxy_uid = event.draft.on_behalf_of_user_id if event.draft is not None else None
            profile = uow.medication_history.get_profile(ctx.tenant_id, event.patient_id)
            snapshot = (
                ClinicalProfileSnapshot.from_profile(profile, captured_at=now)
                if profile is not None
                else None
            )
            event = event.confirm(
                ctx.user.id, now, version, acknowledge_missing, clinical_profile_snapshot=snapshot
            )
            uow.medication_history.update_event(event)
            uow.tenant_access.add_comprehensive_audit_log(
                MedicationHistoryAuditEntry(
                    id=AuditLogId(self._ids.new_id()),
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user.id,
                    on_behalf_of_user_id=proxy_uid if proxy_uid != ctx.user.id else None,
                    operation_type="confirm",
                    resource_type="care_event",
                    resource_id=event.id.value,
                    store_id=store,
                    patient_id=None,
                    outcome="success",
                    before_summary={"version": before_version, "confirmed": False},
                    after_summary={"version": event.version, "confirmed": True},
                    anomaly_flags=("off_hours_access",) if is_off_hours_jst(now) else (),
                    occurred_at=now,
                )
            )
            uow.commit()
            return EventVersion(event.id.value, event.version)

    def create_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: RevisionInput
    ) -> RevisionView:
        """確定済み薬歴への追記・訂正履歴を作成する（原記載は変更しない）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            _require_confirmed(event)
            if data.base_version != event.version:
                raise ApplicationConflictError(
                    "薬歴の版が更新されています。再読込してから追記・訂正してください。"
                )
            if event.draft is None:
                raise ApplicationValidationError("確定済み薬歴の記載が見つかりません。")
            revision = MedicationRevision(
                id=MedicationRevisionId(self._ids.new_id()),
                event_id=event.id,
                tenant_id=ctx.tenant_id,
                patient_id=event.patient_id,
                store_id=event.store_id,
                author_id=ctx.user.id,
                kind=RevisionKind(data.kind),
                reason=RevisionReason(data.reason),
                before_entries=MappingProxyType(dict(event.draft.entries)),
                entries=MappingProxyType(
                    {CheckItem(item): text for item, text in data.entries.items()}
                ),
                recorded_at=now,
                base_event_version=event.version,
            )
            uow.medication_history.add_revision(revision)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "medication_revision",
                revision.id.value,
                store,
                event.patient_id.value,
                after={
                    "event_id": event.id.value,
                    "kind": data.kind,
                    "base_event_version": event.version,
                },
            )
            uow.commit()
            return _revision_view(revision)

    def confirm_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, revision_id: str
    ) -> RevisionView:
        """追記・訂正履歴を実施薬剤師本人が確定する（確定済み行の上書きはしない）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_confirm", now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            revision = uow.medication_history.get_revision(
                ctx.tenant_id, MedicationRevisionId.parse(revision_id)
            )
            if revision is None or revision.event_id != event.id:
                raise ApplicationNotFoundError("対象の追記・訂正履歴が見つかりません。")
            confirmed = revision.confirm(
                ctx.user.id,
                actor_store_id=store,
                is_insurance_pharmacist=True,
                at=now,
                expected_version=event.version,
            )
            uow.medication_history.confirm_revision(confirmed)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "confirm",
                "medication_revision",
                revision.id.value,
                store,
                event.patient_id.value,
                before={"confirmed": False, "base_event_version": revision.base_event_version},
                after={"confirmed": True, "base_event_version": revision.base_event_version},
            )
            uow.commit()
            return _revision_view(confirmed)

    def list_revisions(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[RevisionView, ...]:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            event = _require_visible_event(uow, ctx, event_id)
            revisions = uow.medication_history.list_revisions(ctx.tenant_id, event.id)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "read",
                "medication_revision",
                event.id.value,
                store,
                event.patient_id.value,
                after={"revision_count": len(revisions)},
            )
            uow.commit()
            return tuple(map(_revision_view, revisions))

    def record_nsips_change(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        data: NsipsChangeInput,
    ) -> NsipsStateView:
        """NSIPS 再受信を反映し、完了後の変更時は設定方針に従い状態を遷移させる。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            before_version = event.version
            updated = event.apply_nsips_change(data.receipt_version, data.base_version)
            uow.medication_history.update_event_nsips_state(updated, before_version)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "update",
                "care_event_nsips",
                event.id.value,
                store,
                event.patient_id.value,
                before={"version": before_version, "reopen_pending": event.reopen_pending},
                after={
                    "version": updated.version,
                    "receipt_version": updated.nsips_receipt_version,
                    "reopen_pending": updated.reopen_pending,
                    "change_visible": updated.nsips_change_visible,
                },
            )
            uow.commit()
            return NsipsStateView(
                updated.nsips_receipt_version,
                updated.reopen_pending,
                updated.nsips_change_visible,
                updated.version,
            )

    def reconfirm_nsips_difference(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        data: NsipsRecompleteInput,
    ) -> NsipsStateView:
        """差分確認のみで再完了する（記載修正は不要、記録元店舗の操作権限で実行できる）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            _require_insurance_pharmacist(uow, ctx, now)
            event = _require_event(uow, ctx, store, event_id)
            receipt = NsipsReceiptVersion(data.receipt_version)
            confirmation = NsipsDifferenceConfirmation(
                event_id=event.id,
                tenant_id=ctx.tenant_id,
                store_id=store,
                receipt_version=receipt,
                confirmed_by=ctx.user.id,
                confirmed_at=now,
                base_event_version=event.version,
            )
            confirmation.require_applicable(
                actor_store_id=store,
                receipt_version=receipt,
                expected_version=data.base_version,
            )
            before_version = event.version
            updated = event.reconfirm_nsips_difference(confirmation, data.base_version)
            uow.medication_history.add_nsips_confirmation(self._ids.new_id(), confirmation)
            uow.medication_history.update_event_nsips_state(updated, before_version)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "confirm",
                "care_event_nsips",
                event.id.value,
                store,
                event.patient_id.value,
                before={"version": before_version, "reopen_pending": True},
                after={
                    "version": updated.version,
                    "reopen_pending": False,
                    "receipt_version": updated.nsips_receipt_version,
                },
            )
            uow.commit()
            return NsipsStateView(
                updated.nsips_receipt_version,
                updated.reopen_pending,
                updated.nsips_change_visible,
                updated.version,
            )

    def register_event_link(
        self, actor_id: str, tenant_id: str, store_id: str, data: EventLinkInput
    ) -> EventLinkView:
        """同一テナント・同一患者のイベント間に関連を登録する（権限昇格なし）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            source = _require_visible_event(uow, ctx, data.source_event_id)
            target = _require_visible_event(uow, ctx, data.target_event_id)
            if source.patient_id != target.patient_id:
                raise ApplicationValidationError("同一患者のイベント同士のみ関連づけできます。")
            if store != source.store_id and store != target.store_id:
                raise ApplicationAuthorizationError(
                    "関連元・関連先いずれかの記録元店舗で登録してください。"
                )
            relation = CareEventRelationType(data.relation_type)
            for existing in uow.medication_history.list_event_links(ctx.tenant_id, source.id):
                if {existing.source_event_id, existing.target_event_id} == {
                    source.id,
                    target.id,
                } and existing.relation_type == relation:
                    raise ApplicationConflictError("この関連は登録済みです。")
            link = CareEventLink(
                id=CareEventLinkId(self._ids.new_id()),
                tenant_id=ctx.tenant_id,
                patient_id=source.patient_id,
                source_event_id=source.id,
                target_event_id=target.id,
                relation_type=relation,
                registered_by=ctx.user.id,
                registered_at=now,
            )
            uow.medication_history.add_event_link(link)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "care_event_link",
                link.id.value,
                store,
                source.patient_id.value,
                after={
                    "source_event_id": source.id.value,
                    "target_event_id": target.id.value,
                    "relation_type": data.relation_type,
                },
            )
            uow.commit()
            return _link_view(link)

    def list_event_links(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[EventLinkView, ...]:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            event = _require_visible_event(uow, ctx, event_id)
            return tuple(
                map(_link_view, uow.medication_history.list_event_links(ctx.tenant_id, event.id))
            )

    def handover_follow_up(
        self,
        actor_id: str,
        tenant_id: str,
        receiving_store_id: str,
        data: FollowUpHandoverInput,
    ) -> FollowUpHandoverView:
        """フォローアップを別店舗へ引き継ぎ、引継ぎ先に新しい実施記録を作成する。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            receiving_store = StoreId.parse(receiving_store_id)
            _require_store(uow, ctx, receiving_store, "medication_history_write", now)
            source = _require_visible_event(uow, ctx, data.source_event_id)
            if source.store_id == receiving_store:
                raise ApplicationValidationError(
                    "引継ぎ先には元店舗と異なる店舗を指定してください。"
                )
            _require_confirmed(source)
            event_type_id, event_type_name = _resolve_event_type(uow, ctx, data.event_type_id)
            settings = uow.medication_history.get_settings(ctx.tenant_id, None).resolve(
                uow.medication_history.get_settings(ctx.tenant_id, receiving_store),
                event_type_id,
            )
            receiving_event = CareEvent(
                CareEventId(self._ids.new_id()),
                ctx.tenant_id,
                source.patient_id,
                receiving_store,
                event_type_id,
                event_type_name,
                AwareDatetime(data.occurred_at),
                now,
                ctx.user.id,
                settings,
                public_ref=self._new_public_ref(uow, ctx.tenant_id),
            )
            uow.medication_history.add_event(receiving_event)
            handover = FollowUpHandover(
                record_id=FollowUpRecordId(self._ids.new_id()),
                tenant_id=ctx.tenant_id,
                patient_id=source.patient_id,
                source_event_id=source.id,
                source_store_id=source.store_id,
                receiving_store_id=receiving_store,
                receiving_event_id=receiving_event.id.value,
                implemented_by=ctx.user.id,
                implemented_at=now,
            )
            uow.medication_history.add_follow_up_handover(handover)
            link = CareEventLink(
                id=CareEventLinkId(self._ids.new_id()),
                tenant_id=ctx.tenant_id,
                patient_id=source.patient_id,
                source_event_id=source.id,
                target_event_id=receiving_event.id,
                relation_type=CareEventRelationType.FOLLOW_UP_SOURCE,
                registered_by=ctx.user.id,
                registered_at=now,
            )
            uow.medication_history.add_event_link(link)
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "create",
                "follow_up_handover",
                handover.record_id.value,
                receiving_store,
                source.patient_id.value,
                after={
                    "source_event_id": source.id.value,
                    "source_store_id": source.store_id.value,
                    "receiving_event_id": receiving_event.id.value,
                },
            )
            uow.commit()
            return FollowUpHandoverView(
                handover.record_id.value,
                source.id.value,
                source.store_id.value,
                receiving_store.value,
                receiving_event.id.value,
            )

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
                    or uow.tenant_access.store_access_mode(record) == "denied"
                ):
                    raise _deny()
            else:
                _require_settings_access(uow, ctx, store, now)
            return _settings_view(uow, ctx, store)

    def _save_settings(
        self,
        uow: MedicationHistoryUnitOfWork,
        ctx: MedicationHistoryActorContext,
        now: AwareDatetime,
        store: StoreId | None,
        data: SettingsInput,
    ) -> SettingsView:
        current = uow.medication_history.get_settings(ctx.tenant_id, store)
        if current.version != data.version:
            raise ApplicationConflictError(
                "設定が更新されています。再読込してから保存してください。"
            )
        known = {item.id for item in _event_types(uow, ctx)}
        if not data.checklists.keys() <= known:
            raise ApplicationValidationError("自法人で定義されたイベント種別を指定してください。")
        # 未指定（None）のマスタ・フッターは既存値を保持し、旧画面の保存で消さない。
        masters = (
            current.masters
            if data.masters is None
            else StoreMasters(
                tuple(
                    LabItem(item.name, item.unit, item.low, item.high)
                    for item in data.masters.lab_items
                ),
                tuple(data.masters.questionnaire_items),
                tuple(data.masters.current_entry_fields),
            )
        )
        footer = (
            current.footer_display
            if data.footer_display is None
            else validate_footer(
                tuple(FooterItem(item.key, item.visible) for item in data.footer_display)
            )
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
            masters,
            footer,
        )
        uow.medication_history.add_settings(ctx.tenant_id, store, settings, ctx.user.id, now)
        if store is not None:
            _audit(
                uow,
                ctx,
                self._ids,
                now,
                "update",
                "store_settings",
                settings.version,
                store,
                None,
                after={
                    "lab_items": len(masters.lab_items) if masters else 0,
                    "questionnaire_items": len(masters.questionnaire_items) if masters else 0,
                    "current_entry_fields": len(masters.current_entry_fields) if masters else 0,
                    "footer_keys": [item.key for item in footer] if footer else [],
                },
            )
        view = _settings_view(uow, ctx, store)
        uow.commit()
        return view

    def set_settings(
        self, actor_id: str, tenant_id: str, store_id: str | None, data: SettingsInput
    ) -> SettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id) if store_id is not None else None
            _require_settings_access(uow, ctx, store, now)
            return self._save_settings(uow, ctx, now, store, data)

    def get_store_settings_screen(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> SettingsView:
        """店舗設定画面用。店舗管理者＋設定変更権限のみ（法人管理者単独は不可）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store_settings_screen(uow, ctx, store, now)
            return _settings_view(uow, ctx, store)

    def set_store_settings_screen(
        self, actor_id: str, tenant_id: str, store_id: str, data: SettingsInput
    ) -> SettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store_settings_screen(uow, ctx, store, now)
            return self._save_settings(uow, ctx, now, store, data)

    def get_display_settings(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> DisplaySettingsView:
        """薬歴記載画面へ反映する実効設定。フッターは個人＞店舗＞法人＞既定。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            record = uow.tenant_access.get_store_access_record(store)
            if record is None or record.tenant_id != ctx.tenant_id:
                raise ApplicationNotFoundError("対象の店舗が見つかりません。")
            _require_store(uow, ctx, store, "medication_history_read", now)
            store_settings = uow.medication_history.get_settings(ctx.tenant_id, store)
            corp_settings = uow.medication_history.get_settings(ctx.tenant_id, None)
            personal = uow.medication_history.get_personal_footer(ctx.tenant_id, ctx.user.id)
            if personal is not None:
                footer, source = personal, "personal"
            elif store_settings.footer_display is not None:
                footer, source = store_settings.footer_display, "store"
            elif corp_settings.footer_display is not None:
                footer, source = corp_settings.footer_display, "corporation"
            else:
                footer = tuple(FooterItem(key, True) for key in FOOTER_KEYS)
                source = "default"
            masters = store_settings.masters or corp_settings.masters or StoreMasters()
            return DisplaySettingsView(
                _footer_view(footer) or (),
                source,  # type: ignore[arg-type]
                _masters_view(masters) or StoreMastersView((), (), ()),
            )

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

    def list_store_event_types(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> tuple[EventTypeView, ...]:
        """閲覧権限を持つ店舗から、共通種別と停止済みを含む法人独自種別を返す。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_read", now)
            return _event_types(uow, ctx)

    def get_personal(self, actor_id: str, tenant_id: str) -> PersonalSettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            _require_permission(uow, ctx, "personal_settings_manage", None, now)
            return PersonalSettingsView(
                uow.medication_history.get_personal_order(ctx.tenant_id, ctx.user.id).value,
                _footer_view(
                    uow.medication_history.get_personal_footer(ctx.tenant_id, ctx.user.id)
                ),
            )

    def set_personal_footer(
        self,
        actor_id: str,
        tenant_id: str,
        footer: tuple[FooterItemView, ...] | None,
    ) -> PersonalSettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            _require_permission(uow, ctx, "personal_settings_manage", None, now)
            value = (
                None
                if footer is None
                else validate_footer(tuple(FooterItem(item.key, item.visible) for item in footer))
            )
            uow.medication_history.set_personal_footer(ctx.tenant_id, ctx.user.id, value)
            uow.commit()
            return PersonalSettingsView(
                uow.medication_history.get_personal_order(ctx.tenant_id, ctx.user.id).value,
                _footer_view(value),
            )

    def set_personal(
        self, actor_id: str, tenant_id: str, order: PersonalOrder
    ) -> PersonalSettingsView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            _require_permission(uow, ctx, "personal_settings_manage", None, now)
            uow.medication_history.set_personal_order(
                ctx.tenant_id, ctx.user.id, HistoryOrder(order)
            )
            uow.commit()
            return PersonalSettingsView(
                order,
                _footer_view(
                    uow.medication_history.get_personal_footer(ctx.tenant_id, ctx.user.id)
                ),
            )

    def get_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
    ) -> NsipsImportFileView:
        """NSIPS 取込台帳の単件詳細を取得する（他法人・別店舗は隠蔽404、権限なしは403）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            access = uow.tenant_access.get_store_access_record(store)
            if access is None or access.tenant_id != ctx.tenant_id:
                raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。")
            _require_store(uow, ctx, store, "medication_history_read", now)
            ledger = self._require_import_ledger(uow, ctx, store, import_file_id)
            return self._ledger_view(ledger)

    def reprocess_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
        *,
        patient_id: str | None = None,
    ) -> NsipsImportFileView:
        """失敗した NSIPS 取込台帳を保持した生データから再処理する。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            ledger = self._require_import_ledger(uow, ctx, store, import_file_id)
            if ledger.status is NsipsImportStatus.APPLIED:
                raise ApplicationConflictError("適用済みのNSIPS取込は再処理できません。")
            repo = uow.medication_history
            payload_format = ledger.payload_format or (
                "csv" if ledger.file_name.value.lower().endswith(".csv") else "json"
            )
            include_raw = self._can_read_import_ledger(uow, ctx, store, now)
            if payload_format == "csv":
                try:
                    with uow.nested_transaction():
                        parsed_csv = self._parse_csv_payload(ledger.raw_payload, now)
                        results, csv_target_ids = self._apply_csv_operation(
                            uow, ctx, now, store, parsed_csv, ledger
                        )
                except NsipsCsvValidationError as exc:
                    self._record_exception_failure(uow, ledger, exc, now)
                    uow.commit()
                    raise _with_import_file_id(exc, ledger.id.value) from exc
                except ApplicationConflictError as exc:
                    if exc.code == "NSIPS_IMPORT_CONFLICT":
                        raise
                    self._record_exception_failure(uow, ledger, exc, now)
                    uow.commit()
                    conflict_details = dict(exc.details)
                    conflict_details["import_file_id"] = ledger.id.value
                    raise ApplicationConflictError(
                        exc.message,
                        code=exc.code,
                        details=conflict_details,
                        state_impact=exc.state_impact,
                    ) from exc
                except _NsipsTargetNotFoundError:
                    not_found = _nsips_target_not_found(ledger.id.value)
                    self._record_exception_failure(uow, ledger, not_found, now)
                    uow.commit()
                    raise not_found from None
                applied = ledger.mark_applied(
                    processed_at=now,
                    target_event_id=csv_target_ids[0] if csv_target_ids else None,
                    target_event_ids=tuple(csv_target_ids),
                    result_receipts=tuple(
                        (result.receipt_id, result.event_id) for result in results
                    ),
                )
                repo.update_nsips_import_file(applied)
                uow.commit()
                return self._ledger_view(applied, include_raw_payload=include_raw)
            try:
                received = self._parser.parse(ledger.raw_payload)
            except ApplicationValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                details = dict(exc.details)
                details["import_file_id"] = ledger.id.value
                raise ApplicationValidationError(
                    exc.message, code=exc.code, details=details
                ) from exc
            stored_patient_id = ledger.patient_id.value if ledger.patient_id is not None else None
            if (
                patient_id is not None
                and stored_patient_id is not None
                and patient_id != stored_patient_id
            ):
                self._record_import_failure(
                    uow,
                    ledger,
                    "再処理の患者IDが取込時の患者IDと一致しません。",
                    now,
                    kind="validation",
                )
                uow.commit()
                raise ApplicationValidationError(
                    "再処理の患者IDが取込時の患者IDと一致しません。",
                    details={"import_file_id": ledger.id.value},
                )
            effective_patient_id = patient_id or stored_patient_id or received.patient_id
            if effective_patient_id is None:
                self._record_import_failure(
                    uow, ledger, "再処理には患者IDが必要です。", now, kind="validation"
                )
                uow.commit()
                raise ApplicationValidationError(
                    "再処理には患者IDが必要です。",
                    details={"import_file_id": ledger.id.value},
                )
            try:
                with uow.nested_transaction():
                    event, target_ids, result_pairs = self._apply_json_operation(
                        uow, ctx, now, store, effective_patient_id, ledger.raw_payload, ledger
                    )
            except ApplicationValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                details = dict(exc.details)
                details["import_file_id"] = ledger.id.value
                raise ApplicationValidationError(
                    exc.message, code=exc.code, details=details
                ) from exc
            except ApplicationConflictError as exc:
                if exc.code == "NSIPS_IMPORT_CONFLICT":
                    raise
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                conflict_details = dict(exc.details)
                conflict_details["import_file_id"] = ledger.id.value
                raise ApplicationConflictError(
                    exc.message,
                    code=exc.code,
                    details=conflict_details,
                    state_impact=exc.state_impact,
                ) from exc
            except _NsipsTargetNotFoundError:
                not_found = _nsips_target_not_found(ledger.id.value)
                self._record_exception_failure(uow, ledger, not_found, now)
                uow.commit()
                raise not_found from None
            applied = ledger.mark_applied(
                processed_at=now,
                target_event_id=event.id,
                target_event_ids=target_ids,
                result_receipts=result_pairs,
            )
            repo.update_nsips_import_file(applied)
            uow.commit()
            return self._ledger_view(applied, include_raw_payload=include_raw)
