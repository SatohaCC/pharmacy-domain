"""薬歴と設定の SQLAlchemy 永続化。"""

import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Literal

from sqlalchemy import (
    BigInteger,
    Connection,
    RowMapping,
    and_,
    case,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

from app.application.foundation.errors import ApplicationConflictError
from app.application.medication_history.ports import PRESCRIPTION_MATRIX_OFFSET_CAP
from app.application.nsips.reception import NsipsCsvValidationError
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
    CareEventLinkId,
    CarePatientId,
    LabResultId,
    LabResultSeriesId,
    MedicationRevisionId,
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
    PrescriptionAuditNote,
    PrescriptionInquiryContent,
    PrescriptionInquiryResponse,
    RemainingMedicationQuantity,
    RemainingMedicationReason,
    RevisionReason,
)
from app.domain.medication_history.value_objects import (
    AuditCheckStatus,
    CareEventRelationType,
    CareSettings,
    ClinicalProfile,
    ClinicalProfileSnapshot,
    DailyProgressStatus,
    FooterItem,
    HistoryOrder,
    LabItem,
    LabMeasuredValue,
    MedicationDraft,
    MedicationEntry,
    NsipsChangePolicy,
    NsipsDifferenceConfirmation,
    PatientSex,
    ResolvedCareSettings,
    RevisionKind,
    StoreMasters,
    normalize_lab_item_name,
)
from app.domain.nsips.entities import NsipsImportFile
from app.domain.nsips.identifiers import NsipsImportFileId
from app.domain.nsips.primitives import NsipsFailureReason, NsipsFileId, NsipsFileName
from app.domain.nsips.value_objects import NsipsImportStatus, NsipsOperation
from app.domain.store.identifiers import StoreId
from app.infrastructure.nsips.csv_parser import VersionedNsipsCsvParser
from app.infrastructure.persistence.database import (
    care_custom_event_types_table,
    care_event_links_table,
    care_events_table,
    care_lab_results_table,
    care_patient_external_ids_table,
    care_patient_profiles_table,
    care_personal_settings_table,
    care_prescription_audits_table,
    care_prescription_inquiries_table,
    care_remaining_medications_table,
    care_settings_revisions_table,
    follow_up_handover_records_table,
    medication_revision_records_table,
    nsips_difference_confirmations_table,
    nsips_import_files_table,
    stores_table,
)


def _canonical_utc(dt: datetime) -> str:
    """ISO 8601 の比較・索引検索に用いる固定幅 UTC 文字列へ変換する。"""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# 照会一括取得で1回のIN句に渡す監査ID数の上限（DBの変数上限を回避する）。
_INQUIRY_AUDIT_ID_CHUNK_SIZE = 500


def _is_prescription_audit_unique_violation(exc: IntegrityError) -> bool:
    """同一受付への一意制約違反かどうかを判定する（他の整合性違反は競合へ変換しない）。"""
    orig = exc.orig
    if orig is not None:
        sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if sqlstate == "23505":
            diag = getattr(orig, "diag", None)
            constraint_name = getattr(diag, "constraint_name", None) if diag is not None else None
            if constraint_name is not None:
                return "care_prescription_audits" in str(constraint_name).lower()
    message = str(orig) if orig is not None else str(exc)
    return "UNIQUE" in message.upper() and "care_prescription_audits" in message.lower()


def _is_remaining_medication_unique_violation(exc: IntegrityError) -> bool:
    """同一受付への一意制約違反かどうかを判定する（他の整合性違反は競合へ変換しない）。"""
    orig = exc.orig
    if orig is not None:
        sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if sqlstate == "23505":
            diag = getattr(orig, "diag", None)
            constraint_name = getattr(diag, "constraint_name", None) if diag is not None else None
            if constraint_name is not None:
                return "care_remaining_medications" in str(constraint_name).lower()
    message = str(orig) if orig is not None else str(exc)
    return "UNIQUE" in message.upper() and "care_remaining_medications" in message.lower()


def _is_nsips_import_unique_violation(exc: IntegrityError) -> bool:
    """NSIPS 台帳の冪等一意制約違反かどうかを判定する（INV-S1）。"""
    orig = exc.orig
    if orig is not None:
        sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if sqlstate == "23505":
            diag = getattr(orig, "diag", None)
            constraint_name = getattr(diag, "constraint_name", None) if diag is not None else None
            if constraint_name is not None:
                return "nsips_import_files" in str(constraint_name).lower()
    message = str(orig) if orig is not None else str(exc)
    return "UNIQUE" in message.upper() and "nsips_import_files" in message.lower()


def _masters_from_json(raw: object) -> StoreMasters | None:
    if not isinstance(raw, dict):
        return None
    lab = raw.get("lab_items")
    return StoreMasters(
        lab_items=tuple(
            LabItem(
                str(item.get("name") or ""),
                str(item.get("unit") or ""),
                str(item.get("low") or ""),
                str(item.get("high") or ""),
            )
            for item in lab
            if isinstance(item, dict)
        )
        if isinstance(lab, list)
        else (),
        questionnaire_items=tuple(
            str(item) for item in raw.get("questionnaire_items") or [] if isinstance(item, str)
        ),
        current_entry_fields=tuple(
            str(item) for item in raw.get("current_entry_fields") or [] if isinstance(item, str)
        ),
    )


def _masters_to_json(masters: StoreMasters | None) -> dict[str, object] | None:
    if masters is None:
        return None
    return {
        "lab_items": [
            {"name": i.name, "unit": i.unit, "low": i.low, "high": i.high}
            for i in masters.lab_items
        ],
        "questionnaire_items": list(masters.questionnaire_items),
        "current_entry_fields": list(masters.current_entry_fields),
    }


def _footer_from_json(raw: object) -> tuple[FooterItem, ...] | None:
    if not isinstance(raw, list):
        return None
    return tuple(
        FooterItem(str(item.get("key") or ""), bool(item.get("visible")))
        for item in raw
        if isinstance(item, dict)
    )


def _footer_to_json(footer: tuple[FooterItem, ...] | None) -> list[dict[str, object]] | None:
    if footer is None:
        return None
    return [{"key": i.key, "visible": i.visible} for i in footer]


def _medication_entries(raw: object) -> tuple[MedicationEntry, ...]:
    """JSON 配列から MedicationEntry のタプルを復元する。"""
    if not isinstance(raw, list):
        return ()
    entries: list[MedicationEntry] = []
    for item in raw:
        if isinstance(item, dict):
            entries.append(
                MedicationEntry(
                    brand_name=str(item.get("brand_name") or ""),
                    generic_name=str(item.get("generic_name") or ""),
                    ingredient_name=str(item.get("ingredient_name") or ""),
                    drug_code=str(item.get("drug_code") or ""),
                    dosage=str(item.get("dosage") or ""),
                    dose_per_time=str(item.get("dose_per_time") or ""),
                    frequency_per_day=str(item.get("frequency_per_day") or ""),
                    days=str(item.get("days") or ""),
                    dispensed_quantity=str(item.get("dispensed_quantity") or ""),
                )
            )
    return tuple(entries)


def _serialize_medications(entries: Sequence[MedicationEntry]) -> list[dict[str, str]]:
    """MedicationEntry の列を JSON 配列へ直列化する。"""
    return [
        {
            "brand_name": entry.brand_name,
            "generic_name": entry.generic_name,
            "ingredient_name": entry.ingredient_name,
            "drug_code": entry.drug_code,
            "dosage": entry.dosage,
            "dose_per_time": entry.dose_per_time,
            "frequency_per_day": entry.frequency_per_day,
            "days": entry.days,
            "dispensed_quantity": entry.dispensed_quantity,
        }
        for entry in entries
    ]


def _optional_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value is not None else None


def _profile(row: RowMapping) -> ClinicalProfile:
    birth_raw = row["birth_date"]
    updated_raw = row["updated_at"]
    height_raw = row.get("height_cm") if hasattr(row, "get") else None
    weight_raw = row.get("weight_kg") if hasattr(row, "get") else None
    return ClinicalProfile(
        allergies=tuple(row["allergies"]),
        adverse_reactions=tuple(row["adverse_reactions"]),
        full_name=str(row["full_name"] or ""),
        full_name_kana=str(row["full_name_kana"] or ""),
        birth_date=date.fromisoformat(str(birth_raw)) if birth_raw is not None else None,
        sex=PatientSex(str(row["sex"])),
        has_ongoing_precaution=bool(row["has_ongoing_precaution"]),
        updated_at=(
            AwareDatetime(datetime.fromisoformat(str(updated_raw)))
            if updated_raw is not None
            else None
        ),
        concomitant_medications=_medication_entries(row["concomitant_medications"]),
        primary_pharmacist_consent_store_id=(
            StoreId(row["primary_pharmacist_consent_store_id"])
            if row["primary_pharmacist_consent_store_id"] is not None
            else None
        ),
        primary_pharmacist_consent_from=_optional_date(row["primary_pharmacist_consent_from"]),
        primary_pharmacist_consent_to=_optional_date(row["primary_pharmacist_consent_to"]),
        specific_management_target=bool(row["specific_management_target"]),
        specific_management_valid_from=_optional_date(row["specific_management_valid_from"]),
        specific_management_valid_to=_optional_date(row["specific_management_valid_to"]),
        public_ref=str(row.get("public_ref") or "") if hasattr(row, "get") else "",
        height_cm=Decimal(str(height_raw)) if height_raw is not None else None,
        weight_kg=Decimal(str(weight_raw)) if weight_raw is not None else None,
        address=str(row.get("address") or "") if hasattr(row, "get") else "",
        phone=str(row.get("phone") or "") if hasattr(row, "get") else "",
        version=int(row.get("version") or 1) if hasattr(row, "get") else 1,
    )


def _profile_columns(profile: ClinicalProfile) -> dict[str, object]:
    """ClinicalProfile を患者頭書き表の列辞書へ変換する。"""
    return {
        "allergies": list(profile.allergies),
        "adverse_reactions": list(profile.adverse_reactions),
        "full_name": profile.full_name,
        "full_name_kana": profile.full_name_kana,
        "birth_date": profile.birth_date.isoformat() if profile.birth_date is not None else None,
        "sex": profile.sex.value,
        "has_ongoing_precaution": profile.has_ongoing_precaution,
        "primary_pharmacist_consent_store_id": (
            profile.primary_pharmacist_consent_store_id.value
            if profile.primary_pharmacist_consent_store_id is not None
            else None
        ),
        "primary_pharmacist_consent_from": (
            profile.primary_pharmacist_consent_from.isoformat()
            if profile.primary_pharmacist_consent_from is not None
            else None
        ),
        "primary_pharmacist_consent_to": (
            profile.primary_pharmacist_consent_to.isoformat()
            if profile.primary_pharmacist_consent_to is not None
            else None
        ),
        "specific_management_target": profile.specific_management_target,
        "specific_management_valid_from": (
            profile.specific_management_valid_from.isoformat()
            if profile.specific_management_valid_from is not None
            else None
        ),
        "specific_management_valid_to": (
            profile.specific_management_valid_to.isoformat()
            if profile.specific_management_valid_to is not None
            else None
        ),
        "concomitant_medications": _serialize_medications(profile.concomitant_medications),
        "updated_at": profile.updated_at.value.isoformat()
        if profile.updated_at is not None
        else None,
        "public_ref": profile.public_ref or None,
        "height_cm": format(profile.height_cm, "f") if profile.height_cm is not None else None,
        "weight_kg": format(profile.weight_kg, "f") if profile.weight_kg is not None else None,
        "address": profile.address,
        "phone": profile.phone,
        "version": profile.version,
    }


def _serialize_profile_snapshot(
    snapshot: ClinicalProfileSnapshot | None,
) -> dict[str, object] | None:
    if snapshot is None:
        return None
    return {
        "allergies": list(snapshot.allergies),
        "adverse_reactions": list(snapshot.adverse_reactions),
        "concomitant_medications": _serialize_medications(snapshot.concomitant_medications),
        "has_ongoing_precaution": snapshot.has_ongoing_precaution,
        "captured_at": snapshot.captured_at.value.isoformat(),
    }


def _event(row: RowMapping) -> CareEvent:
    snapshot = row["clinical_profile_snapshot"]
    return CareEvent(
        id=CareEventId(row.id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        store_id=StoreId(row.store_id),
        event_type_id=row.event_type_id,
        event_type_name=row.event_type_name,
        occurred_at=AwareDatetime(datetime.fromisoformat(row.occurred_at)),
        created_at=AwareDatetime(datetime.fromisoformat(row.created_at)),
        created_by=UserId(row.created_by),
        settings=ResolvedCareSettings(
            row.corporation_settings_version,
            row.store_settings_version,
            tuple(CheckItem(item) for item in row.checklist),
            NsipsChangePolicy(row.nsips_change_policy),
        ),
        version=row.version,
        draft=MedicationDraft(
            UserId(row.author_id),
            MappingProxyType({CheckItem(item): value for item, value in row.draft_entries.items()}),
            on_behalf_of_user_id=UserId(row.draft_on_behalf_of_user_id)
            if row.draft_on_behalf_of_user_id is not None
            else None,
        )
        if row.draft_entries is not None
        else None,
        confirmed_by=UserId(row.confirmed_by) if row.confirmed_by is not None else None,
        confirmed_at=AwareDatetime(datetime.fromisoformat(row.confirmed_at))
        if row.confirmed_at is not None
        else None,
        nsips_receipt_version=row.nsips_receipt_version,
        reopen_pending=bool(row.reopen_pending),
        nsips_change_visible=bool(row.nsips_change_visible),
        public_ref=row.public_ref or "",
        source_content_hash=row.source_content_hash,
        scheduled_at=AwareDatetime(datetime.fromisoformat(row.scheduled_at))
        if row.scheduled_at is not None
        else None,
        is_scheduled_only=bool(row.is_scheduled_only),
        dispensed_medications=_medication_entries(row["dispensed_medications"]),
        clinical_profile_snapshot=(
            ClinicalProfileSnapshot(
                allergies=tuple(snapshot["allergies"]),
                adverse_reactions=tuple(snapshot["adverse_reactions"]),
                concomitant_medications=_medication_entries(snapshot["concomitant_medications"]),
                has_ongoing_precaution=snapshot["has_ongoing_precaution"],
                captured_at=AwareDatetime(datetime.fromisoformat(snapshot["captured_at"])),
            )
            if snapshot is not None
            else None
        ),
    )


_NsipsFailureSnapshot = tuple[
    Literal["validation", "conflict", "not_found"] | None,
    tuple[tuple[int, str, str], ...],
    int | None,
]


def _nsips_failure_snapshot(raw: object) -> _NsipsFailureSnapshot:
    """失敗詳細 JSON から種別・行別詳細・列数を復元する（未保持や破損は空扱い）。"""
    if not isinstance(raw, dict):
        return None, (), None
    kind_raw = raw.get("kind")
    kind = kind_raw if kind_raw in ("validation", "conflict", "not_found") else None
    row_errors: list[tuple[int, str, str]] = []
    entries = raw.get("row_errors")
    if isinstance(entries, list):
        for entry in entries:
            if (
                isinstance(entry, list)
                and len(entry) == 3
                and isinstance(entry[0], int)
                and isinstance(entry[1], str)
                and isinstance(entry[2], str)
            ):
                row_errors.append((entry[0], entry[1], entry[2]))
    column_count_raw = raw.get("column_count")
    column_count = column_count_raw if type(column_count_raw) is int else None
    return kind, tuple(row_errors), column_count


def _nsips_result_receipts(raw: object) -> tuple[tuple[str, str], ...]:
    """受付別結果 JSON から受付番号とイベントの対応を復元する（未保持や破損は空扱い）。"""
    if not isinstance(raw, list):
        return ()
    pairs: list[tuple[str, str]] = []
    for entry in raw:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("receipt_id"), str)
            and isinstance(entry.get("event_id"), str)
        ):
            pairs.append((entry["receipt_id"], entry["event_id"]))
    return tuple(pairs)


def _nsips_failure_details_json(record: NsipsImportFile) -> dict[str, object] | None:
    """失敗スナップショットを JSON 保存形式へ変換する（記録なしは NULL）。"""
    if (
        record.failure_kind is None
        and not record.failure_row_errors
        and record.failure_column_count is None
    ):
        return None
    return {
        "kind": record.failure_kind,
        "row_errors": [[row, column, reason] for row, column, reason in record.failure_row_errors],
        "column_count": record.failure_column_count,
    }


def _nsips_result_receipts_json(record: NsipsImportFile) -> list[dict[str, str]] | None:
    """受付別結果を JSON 保存形式へ変換する（記録なしは NULL）。"""
    if not record.result_receipts:
        return None
    return [
        {"receipt_id": receipt_id, "event_id": event_id}
        for receipt_id, event_id in record.result_receipts
    ]


def _legacy_payload_receipt_ids(
    raw_payload: str,
    payload_format: str | None,
    file_name: str,
) -> set[str]:
    """result_receipts 未保持の旧台帳行から本文に含まれる受付番号集合を抽出する。"""
    fmt = payload_format or ("csv" if file_name.lower().endswith(".csv") else "json")
    if fmt == "csv":
        try:
            # 現行 CSV フレームワークで検証する（未登録レイアウトは空集合）。
            parsed_csv = VersionedNsipsCsvParser().parse(raw_payload)
            return {receipt.receipt_id for receipt in parsed_csv.receipts}
        except NsipsCsvValidationError:
            return set()
    try:
        parsed = json.loads(raw_payload)
        if isinstance(parsed, dict) and isinstance(parsed.get("receiptId"), str):
            return {parsed["receiptId"]}
    except ValueError:
        return set()
    return set()


def _nsips_import_file(row: RowMapping) -> NsipsImportFile:
    """NSIPS 取込台帳行からドメイン集約を復元する（生データは repr へ出さない）。"""
    failure_kind, failure_row_errors, failure_column_count = _nsips_failure_snapshot(
        row.failure_details
    )
    return NsipsImportFile(
        id=NsipsImportFileId(row.id),
        tenant_id=TenantId(row.tenant_id),
        store_id=StoreId(row.store_id),
        file_name=NsipsFileName(row.file_name),
        file_id=NsipsFileId.from_persisted(row.file_id),
        operation=NsipsOperation(row.operation),
        status=NsipsImportStatus(row.status),
        received_at=AwareDatetime(datetime.fromisoformat(row.received_at)),
        raw_payload=row.raw_payload,
        recorded_by=UserId(row.recorded_by),
        is_bulk=bool(row.is_bulk),
        target_event_id=CareEventId(row.target_event_id) if row.target_event_id else None,
        target_event_ids=tuple(
            CareEventId(str(event_id)) for event_id in (row.target_event_ids or [])
        ),
        processed_at=AwareDatetime(datetime.fromisoformat(row.processed_at))
        if row.processed_at
        else None,
        failure_reason=NsipsFailureReason(row.failure_reason) if row.failure_reason else None,
        retention_until=AwareDatetime(datetime.fromisoformat(row.retention_until))
        if row.retention_until
        else None,
        payload_format=row.payload_format,
        patient_id=CarePatientId(row.patient_id) if row.patient_id else None,
        failure_code=row.failure_code,
        failure_kind=failure_kind,
        failure_row_errors=failure_row_errors,
        failure_column_count=failure_column_count,
        result_receipts=_nsips_result_receipts(row.result_receipts),
    )


def _revision(row: RowMapping) -> MedicationRevision:
    return MedicationRevision(
        id=MedicationRevisionId(row.id),
        event_id=CareEventId(row.event_id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        store_id=StoreId(row.store_id),
        author_id=UserId(row.author_id),
        kind=RevisionKind(row.kind),
        reason=RevisionReason(row.reason),
        before_entries=MappingProxyType(
            {CheckItem(item): value for item, value in row.before_entries.items()}
        ),
        entries=MappingProxyType({CheckItem(item): value for item, value in row.entries.items()}),
        recorded_at=AwareDatetime(datetime.fromisoformat(row.recorded_at)),
        base_event_version=row.base_event_version,
        confirmed_by=UserId(row.confirmed_by) if row.confirmed_by is not None else None,
        confirmed_at=AwareDatetime(datetime.fromisoformat(row.confirmed_at))
        if row.confirmed_at is not None
        else None,
    )


def _lab_result(row: RowMapping) -> LabResult:
    """検査値の追記行からドメインエンティティを復元する。"""
    return LabResult(
        id=LabResultId(row.id),
        series_id=LabResultSeriesId(row.series_id),
        revision=row.revision,
        supersedes_id=LabResultId(row.supersedes_id) if row.supersedes_id is not None else None,
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        store_id=StoreId(row.store_id),
        item_name=LabItemName(row.item_name),
        lab_item_name=row.lab_item_name,
        measured_value=LabMeasuredValue(Decimal(row.measured_value)),
        unit=LabResultUnit(row.unit),
        measured_on=row.measured_on,
        source=LabResultSource(row.source),
        correction_reason=RevisionReason(row.correction_reason)
        if row.correction_reason is not None
        else None,
        origin_created_at=AwareDatetime(datetime.fromisoformat(row.origin_created_at)),
        recorded_by=UserId(row.recorded_by),
        recorded_at=AwareDatetime(datetime.fromisoformat(row.recorded_at)),
    )


def _prescription_audit(row: RowMapping) -> PrescriptionAudit:
    """処方監査の追記行からドメインエンティティを復元する。"""
    return PrescriptionAudit(
        id=PrescriptionAuditId(row.id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        event_id=CareEventId(row.event_id),
        store_id=StoreId(row.store_id),
        audited_at=AwareDatetime(datetime.fromisoformat(row.audited_at)),
        interaction_status=AuditCheckStatus(row.interaction_status),
        duplication_status=AuditCheckStatus(row.duplication_status),
        contraindication_status=AuditCheckStatus(row.contraindication_status),
        confirmation_summary=PrescriptionAuditNote(row.confirmation_summary),
        recorded_by=UserId(row.recorded_by),
        recorded_at=AwareDatetime(datetime.fromisoformat(row.recorded_at)),
    )


def _prescription_inquiry(row: RowMapping) -> PrescriptionInquiry:
    """疑義照会の追記行からドメインエンティティを復元する。"""
    return PrescriptionInquiry(
        id=PrescriptionInquiryId(row.id),
        audit_id=PrescriptionAuditId(row.audit_id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        store_id=StoreId(row.store_id),
        inquired_at=AwareDatetime(datetime.fromisoformat(row.inquired_at)),
        inquiry_content=PrescriptionInquiryContent(row.inquiry_content),
        response_content=(
            PrescriptionInquiryResponse(row.response_content)
            if row.response_content is not None
            else None
        ),
        prescription_changed=bool(row.prescription_changed),
        recorded_by=UserId(row.recorded_by),
        recorded_at=AwareDatetime(datetime.fromisoformat(row.recorded_at)),
    )


def _remaining_medication(row: RowMapping) -> RemainingMedicationStatus:
    """残薬確認の追記行からドメインエンティティを復元する。"""
    return RemainingMedicationStatus(
        id=RemainingMedicationStatusId(row.id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        event_id=CareEventId(row.event_id),
        store_id=StoreId(row.store_id),
        confirmed=bool(row.confirmed),
        has_remaining=bool(row.has_remaining) if row.has_remaining is not None else None,
        remaining_quantity=(
            RemainingMedicationQuantity(row.remaining_quantity)
            if row.remaining_quantity is not None
            else None
        ),
        reason=RemainingMedicationReason(row.reason) if row.reason is not None else None,
        next_confirmation_plan=(
            NextConfirmationPlan(row.next_confirmation_plan)
            if row.next_confirmation_plan is not None
            else None
        ),
        recorded_by=UserId(row.recorded_by),
        recorded_at=AwareDatetime(datetime.fromisoformat(row.recorded_at)),
    )


def _link(row: RowMapping) -> CareEventLink:
    return CareEventLink(
        id=CareEventLinkId(row.id),
        tenant_id=TenantId(row.tenant_id),
        patient_id=CarePatientId(row.patient_id),
        source_event_id=CareEventId(row.source_event_id),
        target_event_id=CareEventId(row.target_event_id),
        relation_type=CareEventRelationType(row.relation_type),
        registered_by=UserId(row.registered_by),
        registered_at=AwareDatetime(datetime.fromisoformat(row.registered_at)),
    )


class SqlAlchemyMedicationHistoryRepository:
    """テナントで絞り込んで薬歴と設定を読み書きする。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_profile(self, tenant_id: TenantId, patient_id: CarePatientId) -> ClinicalProfile | None:
        table = care_patient_profiles_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value, table.c.patient_id == patient_id.value
                )
            )
            .mappings()
            .one_or_none()
        )
        return _profile(row) if row is not None else None

    def get_profile_by_public_ref(
        self, tenant_id: TenantId, public_ref: str
    ) -> tuple[CarePatientId, ClinicalProfile] | None:
        """公開参照キーで患者頭書きを法人内で引く（内部IDも併せて返す）。"""
        if not public_ref:
            return None
        table = care_patient_profiles_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.public_ref == public_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return CarePatientId(str(row["patient_id"])), _profile(row)

    def get_profiles(
        self, tenant_id: TenantId, patient_ids: Sequence[CarePatientId]
    ) -> dict[CarePatientId, ClinicalProfile]:
        if not patient_ids:
            return {}
        table = care_patient_profiles_table
        rows = self._connection.execute(
            select(table).where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id.in_([patient_id.value for patient_id in patient_ids]),
            )
        ).mappings()
        return {CarePatientId(str(row["patient_id"])): _profile(row) for row in rows}

    def list_profiles_for_search(
        self,
        tenant_id: TenantId,
        *,
        visible_stores: tuple[StoreId, ...],
        scope_store_id: StoreId | None,
        birth_date: date | None,
        sex: PatientSex | None,
    ) -> dict[CarePatientId, ClinicalProfile]:
        """テナント・補助条件・閲覧可能店舗範囲で検索候補プロファイルを SQL 抽出する。

        店舗未指定時は詳細画面と同じ患者可視性境界を用い、閲覧可能店舗に
        イベントも検査値も処方監査も残薬確認もなく権限外店舗にのみ記録がある患者を除外する。
        """
        profiles = care_patient_profiles_table
        events = care_events_table
        conditions = [profiles.c.tenant_id == tenant_id.value]
        if birth_date is not None:
            conditions.append(profiles.c.birth_date == birth_date.isoformat())
        if sex is not None:
            conditions.append(profiles.c.sex == sex.value)
        if scope_store_id is not None:
            conditions.append(
                exists(
                    select(1).where(
                        events.c.tenant_id == profiles.c.tenant_id,
                        events.c.patient_id == profiles.c.patient_id,
                        events.c.store_id == scope_store_id.value,
                    )
                )
            )
        else:
            # 検査値は訂正しても記録店舗が変わらないため、行の存在で可視性を判定できる。
            labs = care_lab_results_table
            audits = care_prescription_audits_table
            remainings = care_remaining_medications_table
            no_events = ~exists(
                select(1).where(
                    events.c.tenant_id == profiles.c.tenant_id,
                    events.c.patient_id == profiles.c.patient_id,
                )
            )
            no_labs = ~exists(
                select(1).where(
                    labs.c.tenant_id == profiles.c.tenant_id,
                    labs.c.patient_id == profiles.c.patient_id,
                )
            )
            no_audits = ~exists(
                select(1).where(
                    audits.c.tenant_id == profiles.c.tenant_id,
                    audits.c.patient_id == profiles.c.patient_id,
                )
            )
            no_remainings = ~exists(
                select(1).where(
                    remainings.c.tenant_id == profiles.c.tenant_id,
                    remainings.c.patient_id == profiles.c.patient_id,
                )
            )
            if visible_stores:
                visible_values = [store.value for store in visible_stores]
                in_visible_event = exists(
                    select(1).where(
                        events.c.tenant_id == profiles.c.tenant_id,
                        events.c.patient_id == profiles.c.patient_id,
                        events.c.store_id.in_(visible_values),
                    )
                )
                in_visible_lab = exists(
                    select(1).where(
                        labs.c.tenant_id == profiles.c.tenant_id,
                        labs.c.patient_id == profiles.c.patient_id,
                        labs.c.store_id.in_(visible_values),
                    )
                )
                in_visible_audit = exists(
                    select(1).where(
                        audits.c.tenant_id == profiles.c.tenant_id,
                        audits.c.patient_id == profiles.c.patient_id,
                        audits.c.store_id.in_(visible_values),
                    )
                )
                in_visible_remaining = exists(
                    select(1).where(
                        remainings.c.tenant_id == profiles.c.tenant_id,
                        remainings.c.patient_id == profiles.c.patient_id,
                        remainings.c.store_id.in_(visible_values),
                    )
                )
                conditions.append(
                    or_(
                        in_visible_event,
                        in_visible_lab,
                        in_visible_audit,
                        in_visible_remaining,
                        and_(no_events, no_labs, no_audits, no_remainings),
                    )
                )
            else:
                conditions.append(and_(no_events, no_labs, no_audits, no_remainings))
        rows = self._connection.execute(select(profiles).where(*conditions)).mappings()
        return {CarePatientId(str(row["patient_id"])): _profile(row) for row in rows}

    def list_latest_actual_events_for_patients(
        self,
        tenant_id: TenantId,
        patient_ids: Sequence[CarePatientId],
        visible_stores: tuple[StoreId, ...],
        now: AwareDatetime,
    ) -> dict[CarePatientId, tuple[StoreId, AwareDatetime]]:
        """各患者の現在以前・閲覧可能店舗内の最新実績イベント（店舗ID・発生日時）を返す。"""
        if not patient_ids or not visible_stores:
            return {}
        table = care_events_table
        rows = self._connection.execute(
            select(
                table.c.patient_id,
                table.c.store_id,
                table.c.occurred_at,
                table.c.reference_at_utc,
                table.c.created_at_utc,
                table.c.id,
            )
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id.in_([patient_id.value for patient_id in patient_ids]),
                table.c.store_id.in_([store.value for store in visible_stores]),
                table.c.is_scheduled_only.is_(False),
                table.c.reference_at_utc <= _canonical_utc(now.value),
            )
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
        ).mappings()
        latest: dict[CarePatientId, tuple[StoreId, AwareDatetime]] = {}
        for row in rows:
            pid = CarePatientId(str(row["patient_id"]))
            if pid in latest:
                continue
            latest[pid] = (
                StoreId(str(row["store_id"])),
                AwareDatetime(datetime.fromisoformat(str(row["occurred_at"]))),
            )
        return latest

    def list_events_in_period(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime,
        end_utc: AwareDatetime,
    ) -> tuple[CareEvent, ...]:
        """対象期間（半開区間）・対象店舗の実績イベントを SQL 絞込で返す。"""
        if not store_ids:
            return ()
        table = care_events_table
        rows = self._connection.execute(
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.store_id.in_([store.value for store in store_ids]),
                table.c.is_scheduled_only.is_(False),
                table.c.reference_at_utc >= _canonical_utc(start_utc.value),
                table.c.reference_at_utc < _canonical_utc(end_utc.value),
            )
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
        ).mappings()
        return tuple(_event(row) for row in rows)

    def list_events_for_text_search(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime | None,
        end_utc: AwareDatetime | None,
        event_type_id: str | None,
    ) -> tuple[CareEvent, ...]:
        """認可済み店舗の実績イベントから記載済みの候補を絞る。"""
        if not store_ids:
            return ()
        table = care_events_table
        query = select(table).where(
            table.c.tenant_id == tenant_id.value,
            table.c.store_id.in_([store.value for store in store_ids]),
            table.c.is_scheduled_only.is_(False),
            table.c.draft_entries.is_not(None),
        )
        if start_utc is not None:
            query = query.where(table.c.reference_at_utc >= _canonical_utc(start_utc.value))
        if end_utc is not None:
            query = query.where(table.c.reference_at_utc < _canonical_utc(end_utc.value))
        if event_type_id is not None:
            query = query.where(table.c.event_type_id == event_type_id)
        rows = self._connection.execute(
            query.order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
        ).mappings()
        return tuple(_event(row) for row in rows)

    def list_events_for_status_filter(
        self,
        tenant_id: TenantId,
        *,
        store_ids: tuple[StoreId, ...],
        start_utc: AwareDatetime,
        end_utc: AwareDatetime,
    ) -> tuple[CareEvent, ...]:
        """対象店舗の全実績と当日の未実施フォロー予定を、基準日時の降順で返す。"""
        if not store_ids:
            return ()
        table = care_events_table
        rows = self._connection.execute(
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.store_id.in_([store.value for store in store_ids]),
                or_(
                    table.c.is_scheduled_only.is_(False),
                    (table.c.event_type_id == "follow_up")
                    & (table.c.reference_at_utc >= _canonical_utc(start_utc.value))
                    & (table.c.reference_at_utc < _canonical_utc(end_utc.value)),
                ),
            )
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
        ).mappings()
        return tuple(_event(row) for row in rows)

    def list_confirmed_revisions_for_events(
        self,
        tenant_id: TenantId,
        event_ids: Sequence[CareEventId],
    ) -> dict[CareEventId, tuple[MedicationRevision, ...]]:
        """対象イベント群の確定済み追記・訂正履歴を一括取得する。"""
        if not event_ids:
            return {}
        table = medication_revision_records_table
        rows = self._connection.execute(
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.event_id.in_([event_id.value for event_id in event_ids]),
                table.c.confirmed_at.is_not(None),
            )
            .order_by(table.c.recorded_at, table.c.id)
        ).mappings()
        grouped: dict[CareEventId, list[MedicationRevision]] = {}
        for row in rows:
            rev = _revision(row)
            grouped.setdefault(rev.event_id, []).append(rev)
        return {event_id: tuple(items) for event_id, items in grouped.items()}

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
    ) -> tuple[tuple[CareEvent, ...], int]:
        """対象日の半開区間・進捗・ページ範囲を SQL 側で絞ってイベントと総件数を返す。"""
        table = care_events_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.store_id == store_id.value,
            table.c.reference_at_utc >= _canonical_utc(start_utc.value),
            table.c.reference_at_utc < _canonical_utc(end_utc.value),
        ]
        if scheduled_only:
            conditions.append(table.c.is_scheduled_only.is_(True))
        if progress == DailyProgressStatus.UNSTARTED:
            conditions.append(table.c.confirmed_at.is_(None))
            conditions.append(table.c.draft_entries.is_(None))
        elif progress == DailyProgressStatus.DRAFT:
            conditions.append(table.c.confirmed_at.is_(None))
            conditions.append(table.c.draft_entries.is_not(None))
        elif progress == DailyProgressStatus.CONFIRMED:
            conditions.append(table.c.confirmed_at.is_not(None))
            conditions.append(table.c.reopen_pending.is_(False))
        elif progress == DailyProgressStatus.REOPEN_PENDING:
            conditions.append(table.c.confirmed_at.is_not(None))
            conditions.append(table.c.reopen_pending.is_(True))

        total_count = int(
            self._connection.execute(
                select(func.count()).select_from(table).where(*conditions)
            ).scalar_one()
        )
        offset = (page - 1) * page_size
        if total_count == 0 or offset >= total_count:
            return (), total_count
        rows = self._connection.execute(
            select(table)
            .where(*conditions)
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
            .limit(page_size)
            .offset(offset)
        ).mappings()
        return tuple(_event(row) for row in rows), total_count

    def list_events_for_patients(
        self,
        tenant_id: TenantId,
        patient_ids: Sequence[CarePatientId],
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime | None = None,
    ) -> tuple[CareEvent, ...]:
        if not patient_ids or not visible_stores:
            return ()
        table = care_events_table
        query = select(table).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id.in_([patient_id.value for patient_id in patient_ids]),
            table.c.store_id.in_([store.value for store in visible_stores]),
        )
        if actual_until is not None:
            query = query.where(
                table.c.is_scheduled_only.is_(False),
                table.c.reference_at_utc <= _canonical_utc(actual_until.value),
            )
        rows = self._connection.execute(query).mappings()
        return tuple(_event(row) for row in rows)

    def list_events(
        self, tenant_id: TenantId, patient_id: CarePatientId, visible_stores: tuple[StoreId, ...]
    ) -> tuple[CareEvent, ...]:
        if not visible_stores:
            return ()
        table = care_events_table
        rows = self._connection.execute(
            select(table).where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                table.c.store_id.in_([store.value for store in visible_stores]),
            )
        ).mappings()
        return tuple(_event(row) for row in rows)

    def list_events_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[CareEvent, ...], int]:
        """未来日時・予定のみを除く実績イベントを SQL 側でページングして返す。"""
        if page < 1 or not (1 <= page_size <= 50):
            raise ApplicationConflictError("ページ指定が不正です。")
        if not visible_stores:
            return (), 0
        table = care_events_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id.in_([store.value for store in visible_stores]),
            table.c.is_scheduled_only.is_(False),
            table.c.reference_at_utc <= _canonical_utc(actual_until.value),
        ]
        total_count = int(
            self._connection.execute(
                select(func.count()).select_from(table).where(*conditions)
            ).scalar_one()
        )
        offset = (page - 1) * page_size
        if total_count == 0 or offset >= total_count:
            return (), total_count
        rows = self._connection.execute(
            select(table)
            .where(*conditions)
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
            .limit(page_size)
            .offset(offset)
        ).mappings()
        return tuple(_event(row) for row in rows), total_count

    def list_confirmed_actual_events(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        limit: int | None = 50,
        offset: int = 0,
    ) -> tuple[tuple[CareEvent, ...], int]:
        """確定済み実績イベントを最新順に上限件（None は全件）返し、総件数を併せて返す。"""
        if not visible_stores:
            return (), 0
        table = care_events_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id.in_([store.value for store in visible_stores]),
            table.c.is_scheduled_only.is_(False),
            table.c.confirmed_at.is_not(None),
            table.c.reopen_pending.is_(False),
            table.c.reference_at_utc <= _canonical_utc(actual_until.value),
        ]
        total_count = int(
            self._connection.execute(
                select(func.count()).select_from(table).where(*conditions)
            ).scalar_one()
        )
        if total_count == 0:
            return (), 0
        query = (
            select(table)
            .where(*conditions)
            .order_by(
                table.c.reference_at_utc.desc(),
                table.c.created_at_utc.desc(),
                table.c.id.desc(),
            )
        )
        if limit is not None:
            query = query.limit(limit)
        if offset:
            query = query.offset(offset)
        rows = self._connection.execute(query).mappings()
        return tuple(_event(row) for row in rows), total_count

    def list_prescription_matrix_window(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        requested_offset: int,
    ) -> tuple[tuple[tuple[int, CareEvent], ...], int]:
        """総件数と表示・直前回に必要な行だけを単一 SQL スナップショットで返す。

        件数を別 SQL で数え直さず窓関数で同一文内に載せるため、取得途中の確定増減でも
        総件数と行がずれない。遡行先は同一文内で総件数から確定し、呼び出し元へ渡る行は
        最新2件と遡行先最大3件に限る。
        """
        if not visible_stores:
            return (), 0
        table = care_events_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id.in_([store.value for store in visible_stores]),
            table.c.is_scheduled_only.is_(False),
            table.c.confirmed_at.is_not(None),
            table.c.reopen_pending.is_(False),
            table.c.reference_at_utc <= _canonical_utc(actual_until.value),
        ]
        ordering = (
            table.c.reference_at_utc.desc(),
            table.c.created_at_utc.desc(),
            table.c.id.desc(),
        )
        ranked = (
            select(
                table,
                func.row_number().over(order_by=ordering).label("_matrix_rn"),
                func.count().over().label("_matrix_total"),
            )
            .where(*conditions)
            .subquery()
        )
        rank_column = ranked.c._matrix_rn
        total_column = ranked.c._matrix_total
        # 巨大な offset は SQL の bigint 範囲へ載るよう共有上限で丸める。サービス側の再計算も
        # 同じ上限を使うため、境界付近でも有効 offset がずれず総件数を誤って縮めない。
        # 有効 offset は総件数由来の上限まで進み、int32 上限で止まらない。
        # 比較側のバインドも BigInteger で明示する。型を推論させると PostgreSQL では
        # INTEGER と注釈され、int32 上限を超えた値が実行時に integer out of range になる。
        bounded_offset = literal(
            min(max(requested_offset, 0), PRESCRIPTION_MATRIX_OFFSET_CAP), BigInteger
        )
        effective_offset = case(
            (total_column - 3 < 0, 0),
            (bounded_offset < total_column - 3, bounded_offset),
            else_=total_column - 3,
        )
        # 添字0・1（行番号1・2）と、遡行先2件＋最左列の直前回を含む最大3件だけを返す。
        rows = (
            self._connection.execute(
                select(ranked)
                .where(
                    or_(
                        rank_column.in_([1, 2]),
                        rank_column.between(effective_offset + 2, effective_offset + 4),
                    )
                )
                .order_by(rank_column.asc())
            )
            .mappings()
            .all()
        )
        if not rows:
            return (), 0
        indexed_events = tuple((int(row["_matrix_rn"]) - 1, _event(row)) for row in rows)
        return indexed_events, int(rows[0]["_matrix_total"])

    def count_all_events_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int:
        """患者の全イベント件数を返す。店舗集合を渡した場合はその範囲内の件数。"""
        table = care_events_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
        ]
        if visible_stores is not None:
            if not visible_stores:
                return 0
            conditions.append(table.c.store_id.in_([store.value for store in visible_stores]))
        return int(
            self._connection.execute(
                select(func.count()).select_from(table).where(*conditions)
            ).scalar_one()
        )

    def get_event(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> CareEvent | None:
        table = care_events_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.store_id == store_id.value,
                    table.c.id == event_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _event(row) if row is not None else None

    def get_event_by_receipt(
        self, tenant_id: TenantId, store_id: StoreId, receipt_id: str
    ) -> CareEvent | None:
        table = care_events_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.store_id == store_id.value,
                    table.c.source_receipt_id == receipt_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _event(row) if row is not None else None

    def get_event_by_public_ref(self, tenant_id: TenantId, public_ref: str) -> CareEvent | None:
        table = care_events_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.public_ref == public_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _event(row) if row is not None else None

    def update_event_csv_state(self, event: CareEvent, expected_version: int) -> None:
        """NSIPS取込による上書きを版ガード付きで保存する（確定済みも対象）。"""
        table = care_events_table
        result = self._connection.execute(
            update(table)
            .where(
                table.c.tenant_id == event.tenant_id.value,
                table.c.id == event.id.value,
                table.c.version == expected_version,
            )
            .values(
                version=event.version,
                occurred_at=event.occurred_at.value.isoformat(),
                dispensed_medications=_serialize_medications(event.dispensed_medications),
                reopen_pending=event.reopen_pending,
                source_content_hash=event.source_content_hash,
                nsips_receipt_version=event.nsips_receipt_version,
                nsips_change_visible=event.nsips_change_visible,
                reference_at_utc=_canonical_utc(event.reference_at.value),
            )
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("薬歴が更新されています。")

    def find_patient_by_external_id(
        self, tenant_id: TenantId, store_id: StoreId, kind: str, ref_a: str, ref_b: str
    ) -> CarePatientId | None:
        table = care_patient_external_ids_table
        conditions = [
            table.c.tenant_id == tenant_id.value,
            table.c.kind == kind,
            table.c.ref_a == ref_a,
            table.c.ref_b == ref_b,
        ]
        # 保険証は法人スコープ、レセコン患者番号は店舗スコープで突合する（#1077）。
        if kind != "insurance":
            conditions.append(table.c.store_id == store_id.value)
        row = (
            self._connection.execute(select(table.c.patient_id).where(*conditions))
            .mappings()
            .one_or_none()
        )
        return CarePatientId(str(row["patient_id"])) if row is not None else None

    def add_profile(
        self, tenant_id: TenantId, patient_id: CarePatientId, profile: ClinicalProfile
    ) -> None:
        self._connection.execute(
            insert(care_patient_profiles_table).values(
                tenant_id=tenant_id.value,
                patient_id=patient_id.value,
                **_profile_columns(profile),
            )
        )

    def save_profile(
        self, tenant_id: TenantId, patient_id: CarePatientId, profile: ClinicalProfile
    ) -> None:
        """版番号が一致したときだけ更新し、版番号を1つ進める（楽観的排他）。"""
        table = care_patient_profiles_table
        columns = _profile_columns(profile)
        columns["version"] = profile.version + 1
        result = self._connection.execute(
            update(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                table.c.version == profile.version,
            )
            .values(**columns)
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("患者頭書きが更新されています。")

    def link_external_id(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        kind: str,
        ref_a: str,
        ref_b: str,
        patient_id: CarePatientId,
        at: AwareDatetime,
    ) -> None:
        try:
            self._connection.execute(
                insert(care_patient_external_ids_table).values(
                    tenant_id=tenant_id.value,
                    store_id=store_id.value,
                    kind=kind,
                    ref_a=ref_a,
                    ref_b=ref_b,
                    patient_id=patient_id.value,
                    created_at=at.value.isoformat(),
                )
            )
        except IntegrityError as exc:
            message = (
                "同じ保険証情報が別の患者に紐付いています。"
                if kind == "insurance"
                else "同じレセコン患者番号が別の患者に紐付いています。"
            )
            raise ApplicationConflictError(message) from exc

    def add_event(self, event: CareEvent, *, source_receipt_id: str | None = None) -> None:
        self._connection.execute(
            insert(care_events_table).values(
                id=event.id.value,
                tenant_id=event.tenant_id.value,
                patient_id=event.patient_id.value,
                store_id=event.store_id.value,
                event_type_id=event.event_type_id,
                event_type_name=event.event_type_name,
                source_receipt_id=source_receipt_id,
                public_ref=event.public_ref,
                source_content_hash=event.source_content_hash,
                nsips_receipt_version=event.nsips_receipt_version,
                occurred_at=event.occurred_at.value.isoformat(),
                created_at=event.created_at.value.isoformat(),
                created_by=event.created_by.value,
                corporation_settings_version=event.settings.corporation_version,
                store_settings_version=event.settings.store_version,
                checklist=[item.value for item in event.settings.checklist],
                nsips_change_policy=event.settings.nsips_change_policy.value,
                version=event.version,
                scheduled_at=event.scheduled_at.value.isoformat()
                if event.scheduled_at is not None
                else None,
                is_scheduled_only=event.is_scheduled_only,
                dispensed_medications=_serialize_medications(event.dispensed_medications),
                clinical_profile_snapshot=_serialize_profile_snapshot(
                    event.clinical_profile_snapshot
                ),
                reference_at_utc=_canonical_utc(event.reference_at.value),
                created_at_utc=_canonical_utc(event.created_at.value),
            )
        )

    def update_event(self, event: CareEvent) -> None:
        table = care_events_table
        draft = event.draft
        result = self._connection.execute(
            update(table)
            .where(
                table.c.tenant_id == event.tenant_id.value,
                table.c.store_id == event.store_id.value,
                table.c.id == event.id.value,
                table.c.version == event.version - 1,
                table.c.confirmed_at.is_(None),
            )
            .values(
                version=event.version,
                occurred_at=event.occurred_at.value.isoformat(),
                is_scheduled_only=event.is_scheduled_only,
                dispensed_medications=_serialize_medications(event.dispensed_medications),
                reference_at_utc=_canonical_utc(event.reference_at.value),
                draft_entries={item.value: value for item, value in draft.entries.items()}
                if draft
                else None,
                author_id=draft.author_id.value if draft else None,
                draft_on_behalf_of_user_id=(
                    draft.on_behalf_of_user_id.value
                    if draft and draft.on_behalf_of_user_id is not None
                    else None
                ),
                confirmed_by=event.confirmed_by.value if event.confirmed_by else None,
                confirmed_at=event.confirmed_at.value.isoformat() if event.confirmed_at else None,
                clinical_profile_snapshot=_serialize_profile_snapshot(
                    event.clinical_profile_snapshot
                ),
            )
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("薬歴が更新されています。")

    def get_settings(self, tenant_id: TenantId, store_id: StoreId | None) -> CareSettings:
        table = care_settings_revisions_table
        row = self._connection.execute(
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.store_id == (store_id.value if store_id else None),
            )
            .order_by(table.c.sequence.desc())
            .limit(1)
        ).one_or_none()
        if row is None:
            return CareSettings(None, MappingProxyType({}), None)
        return CareSettings(
            row.version,
            MappingProxyType(
                {
                    key: tuple(CheckItem(item) for item in items)
                    for key, items in row.checklists.items()
                }
            ),
            NsipsChangePolicy(row.nsips_change_policy) if row.nsips_change_policy else None,
            _masters_from_json(row.store_masters),
            _footer_from_json(row.footer_display),
        )

    def add_settings(
        self,
        tenant_id: TenantId,
        store_id: StoreId | None,
        settings: CareSettings,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None:
        self._connection.execute(
            insert(care_settings_revisions_table).values(
                version=settings.version,
                tenant_id=tenant_id.value,
                store_id=store_id.value if store_id else None,
                checklists={
                    key: [item.value for item in items]
                    for key, items in settings.checklists.items()
                },
                nsips_change_policy=settings.nsips_change_policy.value
                if settings.nsips_change_policy
                else None,
                store_masters=_masters_to_json(settings.masters),
                footer_display=_footer_to_json(settings.footer_display),
                recorded_by=actor_id.value,
                recorded_at=at.value.isoformat(),
            )
        )

    def list_custom_event_types(self, tenant_id: TenantId) -> tuple[CustomEventType, ...]:
        table = care_custom_event_types_table
        rows = self._connection.execute(
            select(table)
            .where(table.c.tenant_id == tenant_id.value)
            .order_by(table.c.name, table.c.id)
        )
        return tuple(CustomEventType(row.id, EventTypeName(row.name), row.active) for row in rows)

    def add_custom_event_type(self, tenant_id: TenantId, event_type: CustomEventType) -> None:
        self._connection.execute(
            insert(care_custom_event_types_table).values(
                tenant_id=tenant_id.value,
                id=event_type.id,
                name=event_type.name.value,
                active=event_type.active,
            )
        )

    def stop_custom_event_type(self, tenant_id: TenantId, event_type_id: str) -> None:
        table = care_custom_event_types_table
        self._connection.execute(
            update(table)
            .where(table.c.tenant_id == tenant_id.value, table.c.id == event_type_id)
            .values(active=False)
        )

    def get_personal_order(self, tenant_id: TenantId, user_id: UserId) -> HistoryOrder:
        table = care_personal_settings_table
        order = self._connection.execute(
            select(table.c.history_order).where(
                table.c.tenant_id == tenant_id.value, table.c.user_id == user_id.value
            )
        ).scalar_one_or_none()
        return HistoryOrder(order) if order is not None else HistoryOrder.NEWEST_FIRST

    def set_personal_order(self, tenant_id: TenantId, user_id: UserId, order: HistoryOrder) -> None:
        table = care_personal_settings_table
        updated = self._connection.execute(
            update(table)
            .where(table.c.tenant_id == tenant_id.value, table.c.user_id == user_id.value)
            .values(history_order=order.value)
        )
        if updated.rowcount == 0:
            self._connection.execute(
                insert(table).values(
                    tenant_id=tenant_id.value, user_id=user_id.value, history_order=order.value
                )
            )

    def get_personal_footer(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[FooterItem, ...] | None:
        table = care_personal_settings_table
        raw = self._connection.execute(
            select(table.c.footer_display).where(
                table.c.tenant_id == tenant_id.value, table.c.user_id == user_id.value
            )
        ).scalar_one_or_none()
        return _footer_from_json(raw)

    def set_personal_footer(
        self, tenant_id: TenantId, user_id: UserId, footer: tuple[FooterItem, ...] | None
    ) -> None:
        table = care_personal_settings_table
        updated = self._connection.execute(
            update(table)
            .where(table.c.tenant_id == tenant_id.value, table.c.user_id == user_id.value)
            .values(footer_display=_footer_to_json(footer))
        )
        if updated.rowcount == 0:
            self._connection.execute(
                insert(table).values(
                    tenant_id=tenant_id.value,
                    user_id=user_id.value,
                    history_order=HistoryOrder.NEWEST_FIRST.value,
                    footer_display=_footer_to_json(footer),
                )
            )

    def get_event_any_store(self, tenant_id: TenantId, event_id: CareEventId) -> CareEvent | None:
        """同一テナント内で店舗を問わずイベントを取得する（関連・引継ぎの検証用）。"""
        table = care_events_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.id == event_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _event(row) if row is not None else None

    def update_event_nsips_state(self, event: CareEvent, expected_version: int) -> None:
        """NSIPS 反映・差分確認再完了の状態遷移を版ガード付きで保存する（確定済みも対象）。"""
        table = care_events_table
        result = self._connection.execute(
            update(table)
            .where(
                table.c.tenant_id == event.tenant_id.value,
                table.c.id == event.id.value,
                table.c.version == expected_version,
            )
            .values(
                version=event.version,
                nsips_receipt_version=event.nsips_receipt_version,
                reopen_pending=event.reopen_pending,
                nsips_change_visible=event.nsips_change_visible,
            )
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("薬歴が更新されています。")

    def add_revision(self, revision: MedicationRevision) -> None:
        self._connection.execute(
            insert(medication_revision_records_table).values(
                id=revision.id.value,
                tenant_id=revision.tenant_id.value,
                event_id=revision.event_id.value,
                patient_id=revision.patient_id.value,
                store_id=revision.store_id.value,
                author_id=revision.author_id.value,
                kind=revision.kind.value,
                reason=revision.reason.value,
                before_entries={
                    item.value: value for item, value in revision.before_entries.items()
                },
                entries={item.value: value for item, value in revision.entries.items()},
                recorded_at=revision.recorded_at.value.isoformat(),
                base_event_version=revision.base_event_version,
                confirmed_by=revision.confirmed_by.value if revision.confirmed_by else None,
                confirmed_at=revision.confirmed_at.value.isoformat()
                if revision.confirmed_at
                else None,
            )
        )

    def confirm_revision(self, revision: MedicationRevision) -> None:
        """未確定の追記・訂正履歴を本人確定済みへ遷移させる（確定済み行は更新しない）。"""
        table = medication_revision_records_table
        result = self._connection.execute(
            update(table)
            .where(
                table.c.id == revision.id.value,
                table.c.tenant_id == revision.tenant_id.value,
                table.c.confirmed_at.is_(None),
            )
            .values(
                confirmed_by=revision.confirmed_by.value if revision.confirmed_by else None,
                confirmed_at=revision.confirmed_at.value.isoformat()
                if revision.confirmed_at
                else None,
            )
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("追記・訂正履歴が更新されています。")

    def get_revision(
        self, tenant_id: TenantId, revision_id: MedicationRevisionId
    ) -> MedicationRevision | None:
        table = medication_revision_records_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.id == revision_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _revision(row) if row is not None else None

    def list_revisions(
        self, tenant_id: TenantId, event_id: CareEventId, limit: int | None = None
    ) -> tuple[MedicationRevision, ...]:
        table = medication_revision_records_table
        query = (
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.event_id == event_id.value,
            )
            .order_by(table.c.recorded_at, table.c.id)
        )
        if limit is not None:
            query = query.limit(limit)
        rows = self._connection.execute(query).mappings()
        return tuple(_revision(row) for row in rows)

    def add_nsips_confirmation(
        self, record_id: str, confirmation: NsipsDifferenceConfirmation
    ) -> None:
        self._connection.execute(
            insert(nsips_difference_confirmations_table).values(
                id=record_id,
                tenant_id=confirmation.tenant_id.value,
                event_id=confirmation.event_id.value,
                store_id=confirmation.store_id.value,
                receipt_version=confirmation.receipt_version.value,
                confirmed_by=confirmation.confirmed_by.value,
                confirmed_at=confirmation.confirmed_at.value.isoformat(),
                base_event_version=confirmation.base_event_version,
            )
        )

    def add_event_link(self, link: CareEventLink) -> None:
        self._connection.execute(
            insert(care_event_links_table).values(
                id=link.id.value,
                tenant_id=link.tenant_id.value,
                patient_id=link.patient_id.value,
                source_event_id=link.source_event_id.value,
                target_event_id=link.target_event_id.value,
                relation_type=link.relation_type.value,
                registered_by=link.registered_by.value,
                registered_at=link.registered_at.value.isoformat(),
            )
        )

    def list_event_links(
        self, tenant_id: TenantId, event_id: CareEventId, limit: int | None = None
    ) -> tuple[CareEventLink, ...]:
        table = care_event_links_table
        query = (
            select(table)
            .where(
                table.c.tenant_id == tenant_id.value,
                (table.c.source_event_id == event_id.value)
                | (table.c.target_event_id == event_id.value),
            )
            .order_by(table.c.registered_at, table.c.id)
        )
        if limit is not None:
            query = query.limit(limit)
        rows = self._connection.execute(query).mappings()
        return tuple(_link(row) for row in rows)

    def add_follow_up_handover(self, handover: FollowUpHandover) -> None:
        self._connection.execute(
            insert(follow_up_handover_records_table).values(
                record_id=handover.record_id.value,
                tenant_id=handover.tenant_id.value,
                patient_id=handover.patient_id.value,
                source_event_id=handover.source_event_id.value,
                source_store_id=handover.source_store_id.value,
                receiving_store_id=handover.receiving_store_id.value,
                receiving_event_id=handover.receiving_event_id,
                implemented_by=handover.implemented_by.value,
                implemented_at=handover.implemented_at.value.isoformat(),
            )
        )

    def _effective_lab_results_query(self, tenant_id: TenantId, patient_id: CarePatientId):
        """各シリーズ最新改訂（有効値）のみの検査値行を返す結合クエリを組み立てる。"""
        table = care_lab_results_table
        latest = (
            select(
                table.c.series_id.label("series_id"),
                func.max(table.c.revision).label("max_revision"),
            )
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
            )
            .group_by(table.c.series_id)
            .subquery()
        )
        return select(table).join(
            latest,
            and_(
                table.c.series_id == latest.c.series_id,
                table.c.revision == latest.c.max_revision,
            ),
        )

    def add_lab_result(self, lab_result: LabResult) -> None:
        """検査値の追記行を保存する（既存行の上書きは行わない）。"""
        self._connection.execute(
            insert(care_lab_results_table).values(
                id=lab_result.id.value,
                series_id=lab_result.series_id.value,
                revision=lab_result.revision,
                supersedes_id=lab_result.supersedes_id.value
                if lab_result.supersedes_id is not None
                else None,
                tenant_id=lab_result.tenant_id.value,
                patient_id=lab_result.patient_id.value,
                store_id=lab_result.store_id.value,
                item_name=lab_result.item_name.value,
                item_name_normalized=normalize_lab_item_name(lab_result.item_name.value),
                lab_item_name=lab_result.lab_item_name,
                measured_value=lab_result.measured_value.format_canonical(),
                unit=lab_result.unit.value,
                measured_on=lab_result.measured_on,
                source=lab_result.source.value,
                correction_reason=lab_result.correction_reason.value
                if lab_result.correction_reason is not None
                else None,
                origin_created_at=lab_result.origin_created_at.value.isoformat(),
                origin_created_at_utc=_canonical_utc(lab_result.origin_created_at.value),
                recorded_by=lab_result.recorded_by.value,
                recorded_at=lab_result.recorded_at.value.isoformat(),
                recorded_at_utc=_canonical_utc(lab_result.recorded_at.value),
            )
        )

    def list_effective_lab_results_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        max_measured_on: date,
        page: int,
        page_size: int,
    ) -> tuple[tuple[LabResult, ...], int]:
        """閲覧可能店舗の有効な検査値を新しい検査日順（同日は初回登録順）でページング取得する。"""
        if not visible_stores:
            return (), 0
        table = care_lab_results_table
        base_query = self._effective_lab_results_query(tenant_id, patient_id).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id.in_([store.value for store in visible_stores]),
            table.c.measured_on <= max_measured_on,
        )
        total_count = int(
            self._connection.execute(
                select(func.count()).select_from(base_query.subquery())
            ).scalar_one()
        )
        offset = (page - 1) * page_size
        if total_count == 0 or offset >= total_count:
            return (), total_count
        rows = self._connection.execute(
            base_query.order_by(
                table.c.measured_on.desc(),
                table.c.origin_created_at_utc.asc(),
                table.c.series_id.asc(),
            )
            .limit(page_size)
            .offset(offset)
        ).mappings()
        return tuple(_lab_result(row) for row in rows), total_count

    def get_latest_lab_result_by_series(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        series_id: LabResultSeriesId,
    ) -> LabResult | None:
        """シリーズ ID の最新改訂検査値を取得する。"""
        table = care_lab_results_table
        row = (
            self._connection.execute(
                select(table)
                .where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.patient_id == patient_id.value,
                    table.c.series_id == series_id.value,
                )
                .order_by(table.c.revision.desc())
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
        return _lab_result(row) if row is not None else None

    def has_active_lab_result_for_item_on_date(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        store_id: StoreId,
        item_name_normalized: str,
        measured_on: date,
        *,
        exclude_series_id: LabResultSeriesId | None = None,
    ) -> bool:
        """同一店舗・患者・正規化項目名・検査日の有効記録があるか確認する。"""
        table = care_lab_results_table
        query = self._effective_lab_results_query(tenant_id, patient_id).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id == store_id.value,
            table.c.item_name_normalized == item_name_normalized,
            table.c.measured_on == measured_on,
        )
        if exclude_series_id is not None:
            query = query.where(table.c.series_id != exclude_series_id.value)
        return (
            self._connection.execute(
                select(func.count()).select_from(query.subquery())
            ).scalar_one()
            > 0
        )

    def count_lab_results_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int:
        """患者の有効な検査値件数を返す。店舗集合を渡した場合はその範囲内の件数。"""
        table = care_lab_results_table
        query = self._effective_lab_results_query(tenant_id, patient_id).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
        )
        if visible_stores is not None:
            if not visible_stores:
                return 0
            query = query.where(table.c.store_id.in_([store.value for store in visible_stores]))
        return int(
            self._connection.execute(
                select(func.count()).select_from(query.subquery())
            ).scalar_one()
        )

    def add_prescription_audit(self, audit: PrescriptionAudit) -> None:
        """処方監査の追記行を保存する（同一受付の重複は一意制約で競合として拒否する）。"""
        try:
            self._connection.execute(
                insert(care_prescription_audits_table).values(
                    id=audit.id.value,
                    tenant_id=audit.tenant_id.value,
                    patient_id=audit.patient_id.value,
                    event_id=audit.event_id.value,
                    store_id=audit.store_id.value,
                    audited_at=audit.audited_at.value.isoformat(),
                    audited_at_utc=_canonical_utc(audit.audited_at.value),
                    interaction_status=audit.interaction_status.value,
                    duplication_status=audit.duplication_status.value,
                    contraindication_status=audit.contraindication_status.value,
                    confirmation_summary=audit.confirmation_summary.value,
                    recorded_by=audit.recorded_by.value,
                    recorded_at=audit.recorded_at.value.isoformat(),
                    recorded_at_utc=_canonical_utc(audit.recorded_at.value),
                )
            )
        except IntegrityError as exc:
            if not _is_prescription_audit_unique_violation(exc):
                raise
            raise ApplicationConflictError(
                "同一受付への処方監査は登録済みです。再読み込みしてください。",
                code="PRESCRIPTION_AUDIT_DUPLICATE",
            ) from exc

    def add_prescription_inquiry(self, inquiry: PrescriptionInquiry) -> None:
        """疑義照会の追記行を保存する（既存行の上書きは行わない）。"""
        self._connection.execute(
            insert(care_prescription_inquiries_table).values(
                id=inquiry.id.value,
                audit_id=inquiry.audit_id.value,
                tenant_id=inquiry.tenant_id.value,
                patient_id=inquiry.patient_id.value,
                store_id=inquiry.store_id.value,
                inquired_at=inquiry.inquired_at.value.isoformat(),
                inquired_at_utc=_canonical_utc(inquiry.inquired_at.value),
                inquiry_content=inquiry.inquiry_content.value,
                response_content=(
                    inquiry.response_content.value if inquiry.response_content is not None else None
                ),
                prescription_changed=inquiry.prescription_changed,
                recorded_by=inquiry.recorded_by.value,
                recorded_at=inquiry.recorded_at.value.isoformat(),
                recorded_at_utc=_canonical_utc(inquiry.recorded_at.value),
            )
        )

    def get_prescription_audit_by_id(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        audit_id: PrescriptionAuditId,
    ) -> PrescriptionAudit | None:
        """監査 ID で処方監査を取得する。"""
        table = care_prescription_audits_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.patient_id == patient_id.value,
                    table.c.id == audit_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _prescription_audit(row) if row is not None else None

    def get_prescription_audit_by_event(
        self,
        tenant_id: TenantId,
        event_id: CareEventId,
    ) -> PrescriptionAudit | None:
        """受付イベント ID で処方監査を取得する。"""
        table = care_prescription_audits_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.event_id == event_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _prescription_audit(row) if row is not None else None

    def list_prescription_audits_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[tuple[PrescriptionAudit, str, str], ...], int]:
        """閲覧可能店舗の処方監査を新しい監査日順でページング取得する（未来監査日は除外）。

        ページサイズに上限はないため、SQL の LIMIT は残件数で安全にクランプする。
        店舗名は素の店舗名を返し、屋号込みの表示名解決は呼び出し側で行う。
        受付参照はイベントの公開参照キーを返す（内部イベントIDは露出しない）。
        """
        if not visible_stores:
            return (), 0
        table = care_prescription_audits_table
        base_query = select(table).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.store_id.in_([store.value for store in visible_stores]),
            table.c.audited_at_utc <= _canonical_utc(actual_until.value),
        )
        total_count = int(
            self._connection.execute(
                select(func.count()).select_from(base_query.subquery())
            ).scalar_one()
        )
        offset = (page - 1) * page_size
        if total_count == 0 or offset >= total_count:
            return (), total_count
        effective_limit = min(page_size, total_count - offset)
        events = care_events_table
        rows = self._connection.execute(
            select(table, events.c.public_ref.label("reception_ref"))
            .select_from(table.join(events, events.c.id == table.c.event_id))
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                table.c.store_id.in_([store.value for store in visible_stores]),
                table.c.audited_at_utc <= _canonical_utc(actual_until.value),
            )
            .order_by(
                table.c.audited_at_utc.desc(),
                table.c.recorded_at_utc.desc(),
                table.c.id.desc(),
            )
            .limit(effective_limit)
            .offset(offset)
        ).mappings()
        audits = tuple((_prescription_audit(row), str(row["reception_ref"] or "")) for row in rows)
        store_ids = tuple({audit.store_id for audit, _ref in audits})
        name_rows = self._connection.execute(
            select(stores_table.c.id, stores_table.c.name).where(
                stores_table.c.id.in_([store.value for store in store_ids])
            )
        ).mappings()
        store_names = {str(row["id"]): str(row["name"]) for row in name_rows}
        return (
            tuple(
                (audit, store_names.get(audit.store_id.value, ""), reception_ref)
                for audit, reception_ref in audits
            ),
            total_count,
        )

    def list_prescription_inquiries_for_audits(
        self,
        tenant_id: TenantId,
        audit_ids: Sequence[PrescriptionAuditId],
        *,
        actual_until: AwareDatetime,
    ) -> dict[PrescriptionAuditId, tuple[PrescriptionInquiry, ...]]:
        """監査 ID 群に連動する疑義照会を新しい照会日順で取得する（未来照会日は除外）。

        ページサイズに上限はないため、IN句の変数上限（SQLite 32766等）を避ける内部分割で取得し、
        分割をまたいで照会日・記録日時・IDの降順へ再整列してページ全体を返す。
        """
        if not audit_ids:
            return {}
        table = care_prescription_inquiries_table
        inquiries: list[PrescriptionInquiry] = []
        for start in range(0, len(audit_ids), _INQUIRY_AUDIT_ID_CHUNK_SIZE):
            chunk = audit_ids[start : start + _INQUIRY_AUDIT_ID_CHUNK_SIZE]
            rows = self._connection.execute(
                select(table)
                .where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.audit_id.in_([audit_id.value for audit_id in chunk]),
                    table.c.inquired_at_utc <= _canonical_utc(actual_until.value),
                )
                .order_by(
                    table.c.inquired_at_utc.desc(),
                    table.c.recorded_at_utc.desc(),
                    table.c.id.desc(),
                )
            ).mappings()
            inquiries.extend(_prescription_inquiry(row) for row in rows)
        inquiries.sort(
            key=lambda item: (item.inquired_at.value, item.recorded_at.value, item.id.value),
            reverse=True,
        )
        grouped: dict[PrescriptionAuditId, list[PrescriptionInquiry]] = {}
        for inquiry in inquiries:
            grouped.setdefault(inquiry.audit_id, []).append(inquiry)
        return {audit_id: tuple(items) for audit_id, items in grouped.items()}

    def count_prescription_audits_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
        *,
        actual_until: AwareDatetime,
    ) -> int:
        """患者の処方監査件数を返す（未来監査日は除外）。店舗集合を渡した場合はその範囲内の件数。"""
        table = care_prescription_audits_table
        query = select(func.count()).where(
            table.c.tenant_id == tenant_id.value,
            table.c.patient_id == patient_id.value,
            table.c.audited_at_utc <= _canonical_utc(actual_until.value),
        )
        if visible_stores is not None:
            if not visible_stores:
                return 0
            query = query.where(table.c.store_id.in_([store.value for store in visible_stores]))
        return int(self._connection.execute(query).scalar_one())

    def add_remaining_medication(self, status: RemainingMedicationStatus) -> None:
        """残薬確認の追記行を保存する（同一受付の重複は一意制約で競合として拒否する）。"""
        try:
            self._connection.execute(
                insert(care_remaining_medications_table).values(
                    id=status.id.value,
                    tenant_id=status.tenant_id.value,
                    patient_id=status.patient_id.value,
                    event_id=status.event_id.value,
                    store_id=status.store_id.value,
                    confirmed=status.confirmed,
                    has_remaining=status.has_remaining,
                    remaining_quantity=(
                        status.remaining_quantity.value
                        if status.remaining_quantity is not None
                        else None
                    ),
                    reason=status.reason.value if status.reason is not None else None,
                    next_confirmation_plan=(
                        status.next_confirmation_plan.value
                        if status.next_confirmation_plan is not None
                        else None
                    ),
                    recorded_by=status.recorded_by.value,
                    recorded_at=status.recorded_at.value.isoformat(),
                    recorded_at_utc=_canonical_utc(status.recorded_at.value),
                )
            )
        except IntegrityError as exc:
            if not _is_remaining_medication_unique_violation(exc):
                raise
            raise ApplicationConflictError(
                "同一受付への残薬確認は登録済みです。再読み込みしてください。",
                code="REMAINING_MEDICATION_DUPLICATE",
            ) from exc

    def get_remaining_medication_by_event(
        self,
        tenant_id: TenantId,
        event_id: CareEventId,
    ) -> RemainingMedicationStatus | None:
        """受付イベント ID で残薬確認を取得する。"""
        table = care_remaining_medications_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.event_id == event_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _remaining_medication(row) if row is not None else None

    def list_remaining_medications_page(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        page: int,
        page_size: int,
    ) -> tuple[tuple[tuple[RemainingMedicationStatus, str, str, AwareDatetime], ...], int]:
        """閲覧可能店舗の残薬確認を新しい受付日順でページング取得する。

        未実施予定・未来受付の記録は一覧・総件数から除外する。店舗名は素の店舗名を返し、
        屋号込みの表示名解決は呼び出し側で行う。受付参照はイベントの公開参照キーを返す。
        """
        if not visible_stores:
            return (), 0
        table = care_remaining_medications_table
        events = care_events_table
        actual_filter = (
            events.c.is_scheduled_only.is_(False),
            events.c.reference_at_utc <= _canonical_utc(actual_until.value),
        )
        base_query = (
            select(func.count())
            .select_from(table.join(events, events.c.id == table.c.event_id))
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                table.c.store_id.in_([store.value for store in visible_stores]),
                *actual_filter,
            )
        )
        total_count = int(self._connection.execute(base_query).scalar_one())
        offset = (page - 1) * page_size
        if total_count == 0 or offset >= total_count:
            return (), total_count
        rows = self._connection.execute(
            select(
                table,
                events.c.public_ref.label("reception_ref"),
                events.c.occurred_at.label("reception_at_raw"),
            )
            .select_from(table.join(events, events.c.id == table.c.event_id))
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                table.c.store_id.in_([store.value for store in visible_stores]),
                *actual_filter,
            )
            .order_by(
                events.c.reference_at_utc.desc(),
                table.c.recorded_at_utc.desc(),
                table.c.id.desc(),
            )
            .limit(page_size)
            .offset(offset)
        ).mappings()
        statuses = tuple(
            (
                _remaining_medication(row),
                str(row["reception_ref"] or ""),
                AwareDatetime(datetime.fromisoformat(str(row["reception_at_raw"]))),
            )
            for row in rows
        )
        store_ids = tuple({status.store_id for status, _ref, _at in statuses})
        name_rows = self._connection.execute(
            select(stores_table.c.id, stores_table.c.name).where(
                stores_table.c.id.in_([store.value for store in store_ids])
            )
        ).mappings()
        store_names = {str(row["id"]): str(row["name"]) for row in name_rows}
        return (
            tuple(
                (status, store_names.get(status.store_id.value, ""), reception_ref, reception_at)
                for status, reception_ref, reception_at in statuses
            ),
            total_count,
        )

    def count_remaining_medications_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
        *,
        actual_until: AwareDatetime,
    ) -> int:
        """患者の残薬確認件数を返す（未来受付・未実施予定は除外）。店舗集合を渡した場合はその範囲内。"""
        table = care_remaining_medications_table
        events = care_events_table
        query = (
            select(func.count())
            .select_from(table.join(events, events.c.id == table.c.event_id))
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.patient_id == patient_id.value,
                events.c.is_scheduled_only.is_(False),
                events.c.reference_at_utc <= _canonical_utc(actual_until.value),
            )
        )
        if visible_stores is not None:
            if not visible_stores:
                return 0
            query = query.where(table.c.store_id.in_([store.value for store in visible_stores]))
        return int(self._connection.execute(query).scalar_one())

    def add_nsips_import_file(self, record: NsipsImportFile) -> None:
        try:
            self._connection.execute(
                insert(nsips_import_files_table).values(
                    id=record.id.value,
                    tenant_id=record.tenant_id.value,
                    store_id=record.store_id.value,
                    file_name=record.file_name.value,
                    file_id=record.file_id.value,
                    operation=record.operation.value,
                    status=record.status.value,
                    is_bulk=record.is_bulk,
                    received_at=record.received_at.value.isoformat(),
                    received_at_utc=_canonical_utc(record.received_at.value),
                    raw_payload=record.raw_payload,
                    target_event_id=record.target_event_id.value
                    if record.target_event_id is not None
                    else None,
                    target_event_ids=[event_id.value for event_id in record.target_event_ids],
                    processed_at=record.processed_at.value.isoformat()
                    if record.processed_at is not None
                    else None,
                    failure_reason=record.failure_reason.value
                    if record.failure_reason is not None
                    else None,
                    failure_code=record.failure_code,
                    failure_details=_nsips_failure_details_json(record),
                    result_receipts=_nsips_result_receipts_json(record),
                    retention_until=record.retention_until.value.isoformat()
                    if record.retention_until is not None
                    else None,
                    payload_format=record.payload_format,
                    patient_id=record.patient_id.value if record.patient_id is not None else None,
                    recorded_by=record.recorded_by.value,
                )
            )
        except IntegrityError as exc:
            if _is_nsips_import_unique_violation(exc):
                raise ApplicationConflictError(
                    "同一のNSIPS取込ファイルが競合しました。再試行してください。",
                    code="NSIPS_IMPORT_CONFLICT",
                ) from exc
            raise

    def update_nsips_import_file(self, record: NsipsImportFile) -> None:
        table = nsips_import_files_table
        result = self._connection.execute(
            update(table)
            .where(
                table.c.tenant_id == record.tenant_id.value,
                table.c.store_id == record.store_id.value,
                table.c.id == record.id.value,
                # 適用済み台帳への上書き・並列再処理の二重適用を条件付き UPDATE で防ぐ（#1079）。
                table.c.status != NsipsImportStatus.APPLIED.value,
            )
            .values(
                status=record.status.value,
                raw_payload=record.raw_payload,
                target_event_id=record.target_event_id.value
                if record.target_event_id is not None
                else None,
                target_event_ids=[event_id.value for event_id in record.target_event_ids],
                processed_at=record.processed_at.value.isoformat()
                if record.processed_at is not None
                else None,
                failure_reason=record.failure_reason.value
                if record.failure_reason is not None
                else None,
                failure_code=record.failure_code,
                failure_details=_nsips_failure_details_json(record),
                result_receipts=_nsips_result_receipts_json(record),
                retention_until=record.retention_until.value.isoformat()
                if record.retention_until is not None
                else None,
                patient_id=record.patient_id.value if record.patient_id is not None else None,
            )
        )
        if result.rowcount != 1:
            raise ApplicationConflictError("NSIPS取込台帳が更新されています。")

    def get_nsips_import_file(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        import_file_id: NsipsImportFileId,
    ) -> NsipsImportFile | None:
        table = nsips_import_files_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.store_id == store_id.value,
                    table.c.id == import_file_id.value,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _nsips_import_file(row) if row is not None else None

    def get_nsips_import_file_by_key(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        file_id: NsipsFileId,
        operation: NsipsOperation,
        *,
        is_bulk: bool = False,
    ) -> NsipsImportFile | None:
        table = nsips_import_files_table
        row = (
            self._connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id.value,
                    table.c.store_id == store_id.value,
                    table.c.file_id == file_id.value,
                    table.c.operation == operation.value,
                    table.c.is_bulk == is_bulk,
                )
            )
            .mappings()
            .one_or_none()
        )
        return _nsips_import_file(row) if row is not None else None

    def find_newer_applied_target(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt_id: str,
        reception_date: date,
        patient_id: CarePatientId,
        *,
        received_at: AwareDatetime,
        ledger_id: NsipsImportFileId,
    ) -> CareEventId | None:
        """元台帳より厳密に新しい適用済み台帳が同一受付を反映済みなら対象イベントIDを返す。"""
        table = nsips_import_files_table
        events = care_events_table
        received_at_utc = _canonical_utc(received_at.value)
        result = self._connection.execute(
            select(
                table.c.id,
                table.c.result_receipts,
                table.c.target_event_id,
                table.c.target_event_ids,
                table.c.payload_format,
                table.c.file_name,
            )
            .where(
                table.c.tenant_id == tenant_id.value,
                table.c.store_id == store_id.value,
                table.c.status == "applied",
                or_(
                    table.c.received_at_utc > received_at_utc,
                    and_(
                        table.c.received_at_utc == received_at_utc,
                        table.c.id > ledger_id.value,
                    ),
                ),
            )
            .order_by(table.c.received_at_utc.desc(), table.c.id.desc())
        )
        for row in result.mappings():
            pairs = _nsips_result_receipts(row.result_receipts)
            is_legacy = not pairs
            if is_legacy:
                targets = [str(event_id) for event_id in (row.target_event_ids or [])]
                if not targets and row.target_event_id is not None:
                    targets = [str(row.target_event_id)]
                if not targets:
                    continue
                raw_payload = self._connection.execute(
                    select(table.c.raw_payload).where(
                        table.c.tenant_id == tenant_id.value,
                        table.c.store_id == store_id.value,
                        table.c.id == row.id,
                    )
                ).scalar_one_or_none()
                if raw_payload is None:
                    continue
                if receipt_id not in _legacy_payload_receipt_ids(
                    raw_payload,
                    row.payload_format,
                    row.file_name,
                ):
                    continue
                candidate_event_ids = targets
            else:
                candidate_event_ids = [
                    event_id for rcpt, event_id in pairs if rcpt == receipt_id and event_id
                ]
            if not candidate_event_ids:
                continue
            event_rows = (
                self._connection.execute(
                    select(
                        events.c.id,
                        events.c.patient_id,
                        events.c.occurred_at,
                        events.c.source_receipt_id,
                    ).where(
                        events.c.tenant_id == tenant_id.value,
                        events.c.store_id == store_id.value,
                        events.c.id.in_(candidate_event_ids),
                    )
                )
                .mappings()
                .all()
            )
            by_id = {str(event_row.id): event_row for event_row in event_rows}
            matched_unlinked: CareEventId | None = None
            for event_id in candidate_event_ids:
                event_row = by_id.get(event_id)
                if event_row is None:
                    continue
                if str(event_row.patient_id) != patient_id.value:
                    continue
                # 調剤日訂正の後発適用済み台帳を逃さないため日付不一致でスキップしない（#1078）。
                if not is_legacy:
                    return CareEventId(event_id)
                # 旧台帳は位置対応ではなく、対象イベント側の受付紐付けで照合する。
                source_receipt = event_row.source_receipt_id
                if source_receipt == receipt_id:
                    return CareEventId(event_id)
                if source_receipt is None and matched_unlinked is None:
                    matched_unlinked = CareEventId(event_id)
            if matched_unlinked is not None:
                return matched_unlinked
        return None

    def unlink_event_nsips_source(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        event_id: CareEventId,
    ) -> None:
        events = care_events_table
        self._connection.execute(
            update(events)
            .where(
                events.c.tenant_id == tenant_id.value,
                events.c.store_id == store_id.value,
                events.c.id == event_id.value,
            )
            .values(source_receipt_id=None)
        )

    def get_event_source_receipt_id(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> str | None:
        """イベントに紐付くNSIPS受付番号を返す（解除済み・不存在は None）。"""
        events = care_events_table
        return (
            self._connection.execute(
                select(events.c.source_receipt_id).where(
                    events.c.tenant_id == tenant_id.value,
                    events.c.store_id == store_id.value,
                    events.c.id == event_id.value,
                )
            )
            .scalars()
            .one_or_none()
        )
