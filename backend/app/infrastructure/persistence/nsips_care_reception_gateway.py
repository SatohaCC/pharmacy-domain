"""NSIPS 取込による薬歴受付への反映を同一接続上で行う Gateway 実装。"""

import hashlib
import secrets
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

from sqlalchemy import Connection

from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import IdGenerator
from app.application.nsips.contracts import NsipsCsvReceiptResult
from app.application.nsips.ports import NsipsAppliedEventSummary
from app.application.nsips.reception import (
    NsipsCsvReceipt,
    ParsedNsipsPatient,
    ParsedNsipsPayload,
    ParsedNsipsPrescription,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME, is_off_hours_jst
from app.domain.medication_history.entities import CareEvent
from app.domain.medication_history.identifiers import CareEventId, CarePatientId
from app.domain.medication_history.value_objects import (
    COMMON_EVENT_TYPES,
    ClinicalProfile,
    MedicationEntry,
    PatientSex,
)
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import AuditLog
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import (
    AuditAnomalyType,
    AuditOperationType,
    AuditOutcome,
)
from app.infrastructure.persistence.medication_history_repository import (
    SqlAlchemyMedicationHistoryRepository,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)


def _dispensing_datetime(dispensing_date: date) -> datetime:
    """調剤年月日を JST 00:00 の UTC aware datetime へ変換する。"""
    return datetime(
        dispensing_date.year,
        dispensing_date.month,
        dispensing_date.day,
        tzinfo=JAPAN_TIME,
    ).astimezone(UTC)


def _prescription_medications(prescription: ParsedNsipsPrescription) -> tuple[MedicationEntry, ...]:
    """構造化処方の RP 薬剤明細を MedicationEntry タプルへ変換する。"""
    entries: list[MedicationEntry] = []
    for group in prescription.rp_groups:
        freq = str(group.daily_frequency) if group.daily_frequency is not None else ""
        for drug in group.drugs:
            entries.append(
                MedicationEntry(
                    brand_name=drug.drug_name,
                    drug_code=drug.drug_code,
                    dosage=drug.dosage,
                    dose_per_time=(
                        str(drug.single_dose_amount) if drug.single_dose_amount is not None else ""
                    ),
                    frequency_per_day=freq,
                    days=str(drug.days_supply),
                    dispensed_quantity=(
                        str(drug.dosage_quantity) if drug.dosage_quantity is not None else ""
                    ),
                )
            )
    return tuple(entries)


def _structured_content_hash(file_id: str, payload: ParsedNsipsPayload) -> str:
    """構造化 NSIPS ペイロードの内容ハッシュを算出する。"""
    parts = [file_id]
    if payload.patient is not None:
        p = payload.patient
        parts.extend(
            [
                p.insurance_symbol,
                p.insurance_number,
                p.name,
                p.kana,
                p.date_of_birth.isoformat(),
                p.sex,
                p.address,
                p.local_patient_number,
            ]
        )
    if payload.prescription is not None:
        rx = payload.prescription
        parts.extend(
            [
                rx.institution_name,
                rx.department_name,
                rx.prescriber_name,
                rx.prescription_date.isoformat(),
                rx.dispensing_date.isoformat(),
                rx.expiration_date.isoformat() if rx.expiration_date is not None else "",
                rx.remaining_medication_check_code,
                str(rx.refill_total_uses) if rx.refill_total_uses is not None else "",
            ]
        )
        for group in rx.rp_groups:
            parts.extend(
                [
                    str(group.rp_number),
                    group.dosage_form_code,
                    group.usage_code,
                    group.usage_name,
                    str(group.dispensing_quantity),
                ]
            )
            for drug in group.drugs:
                parts.extend(
                    [
                        drug.drug_code,
                        drug.drug_name,
                        drug.dosage,
                        str(drug.days_supply),
                        drug.yj_code,
                    ]
                )
    if payload.billing is not None:
        for point in payload.billing.points:
            parts.extend([point.code, point.name, str(point.points), point.category])
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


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


def _summary(event: CareEvent) -> NsipsAppliedEventSummary:
    return NsipsAppliedEventSummary(
        event_id=event.id,
        version=event.version,
        public_ref=event.public_ref,
        patient_id=event.patient_id,
    )


class SqlAlchemyNsipsCareReceptionGateway:
    """薬歴リポジトリと同じ接続で受付反映・患者照合・監査を行う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._repo = SqlAlchemyMedicationHistoryRepository(connection)

    def get_event_summary(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> NsipsAppliedEventSummary | None:
        event = self._repo.get_event(tenant_id, store_id, event_id)
        return _summary(event) if event is not None else None

    def lookup_csv_patient(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt: NsipsCsvReceipt,
    ) -> CarePatientId | None:
        """保険証・レセコン患者番号から患者を読取専用で照合する（相互矛盾は409）。"""
        repo = self._repo
        found = repo.find_patient_by_external_id(
            tenant_id,
            store_id,
            "insurance",
            receipt.insurance_symbol,
            receipt.insurance_number,
        )
        by_rececon = repo.find_patient_by_external_id(
            tenant_id,
            store_id,
            "rececon",
            receipt.rececon_patient_id,
            "",
        )
        if found is None:
            return by_rececon
        if by_rececon is not None and by_rececon != found:
            raise ApplicationConflictError("同じレセコン患者番号が別の患者に紐付いています。")
        return found

    def find_reception(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt_id: str,
        reception_date: date,
        patient_id: CarePatientId | None,
    ) -> NsipsAppliedEventSummary | None:
        """受付番号・JST暦日・患者IDで有効な受付を照合する（同番号衝突は409）。"""
        event = self._repo.get_event_by_receipt(tenant_id, store_id, receipt_id)
        if event is None:
            return None
        event_date = event.occurred_at.value.astimezone(JAPAN_TIME).date()
        if patient_id is None or event_date != reception_date or event.patient_id != patient_id:
            raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
        return _summary(event)

    def find_reception_by_file_id(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        file_id: str,
    ) -> NsipsAppliedEventSummary | None:
        """file_id（source_receipt_id）に紐づく有効な受付を照合する。"""
        event = self._repo.get_event_by_receipt(tenant_id, store_id, file_id)
        return _summary(event) if event is not None else None

    def _resolve_json_patient(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        now: AwareDatetime,
        ids: IdGenerator,
        patient: ParsedNsipsPatient,
    ) -> CarePatientId:
        """(insurance_symbol, insurance_number) で患者を突合し、未登録なら新規作成する。"""
        repo = self._repo
        found = repo.find_patient_by_external_id(
            tenant_id,
            store_id,
            "insurance",
            patient.insurance_symbol,
            patient.insurance_number,
        )
        if found is not None:
            profile = repo.get_profile(tenant_id, found)
            if profile is not None and (
                profile.full_name != patient.name
                or profile.full_name_kana != patient.kana
                or profile.birth_date != patient.date_of_birth
                or profile.sex.value != patient.sex
                or profile.address != patient.address
            ):
                repo.save_profile(
                    tenant_id,
                    found,
                    replace(
                        profile,
                        full_name=patient.name,
                        full_name_kana=patient.kana,
                        birth_date=patient.date_of_birth,
                        sex=PatientSex(patient.sex),
                        address=patient.address,
                        updated_at=now,
                    ),
                )
            return found
        patient_id = CarePatientId(ids.new_id())
        repo.add_profile(
            tenant_id,
            patient_id,
            ClinicalProfile(
                allergies=(),
                adverse_reactions=(),
                full_name=patient.name,
                full_name_kana=patient.kana,
                birth_date=patient.date_of_birth,
                sex=PatientSex(patient.sex),
                address=patient.address,
                updated_at=now,
                public_ref=self._new_patient_public_ref(tenant_id),
            ),
        )
        repo.link_external_id(
            tenant_id,
            store_id,
            "insurance",
            patient.insurance_symbol,
            patient.insurance_number,
            patient_id,
            now,
        )
        if patient.local_patient_number:
            repo.link_external_id(
                tenant_id,
                store_id,
                "rececon",
                patient.local_patient_number,
                "",
                patient_id,
                now,
            )
        return patient_id

    def register_json_reception(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        file_id: str,
        payload: ParsedNsipsPayload,
    ) -> NsipsAppliedEventSummary:
        if payload.patient is None or payload.prescription is None:
            raise ApplicationValidationError("登録には patient と prescription が必須です。")
        repo = self._repo
        patient_id = self._resolve_json_patient(tenant_id, store_id, now, ids, payload.patient)
        occurred = AwareDatetime(_dispensing_datetime(payload.prescription.dispensing_date))
        if occurred.value > now.value:
            raise ApplicationValidationError(
                "未来日時の実績イベントは作成できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )
        content_hash = _structured_content_hash(file_id, payload)
        medications = _prescription_medications(payload.prescription)
        existing = repo.get_event_by_receipt(tenant_id, store_id, file_id)
        if existing is not None:
            if existing.patient_id != patient_id:
                raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
            if existing.source_content_hash == content_hash:
                return _summary(existing)
            return self.update_json_reception(
                tenant_id=tenant_id,
                store_id=store_id,
                actor_user_id=actor_user_id,
                now=now,
                ids=ids,
                event_id=existing.id,
                file_id=file_id,
                payload=payload,
            )
        type_id, type_name = self._resolve_event_type(tenant_id, "prescription")
        if type_id is None:
            raise ApplicationValidationError(
                "受付取込用のイベント種別が利用できないため、取込できません。"
            )
        settings = repo.get_settings(tenant_id, None).resolve(
            repo.get_settings(tenant_id, store_id), type_id
        )
        event = CareEvent(
            CareEventId(ids.new_id()),
            tenant_id,
            patient_id,
            store_id,
            type_id,
            type_name,
            occurred,
            now,
            actor_user_id,
            settings,
            public_ref=self._new_public_ref(tenant_id),
            source_content_hash=content_hash,
            nsips_receipt_version=1,
            dispensed_medications=medications,
        )
        repo.add_event(event, source_receipt_id=file_id)
        self._audit(
            tenant_id,
            actor_user_id,
            ids,
            now,
            "create",
            "care_event_nsips_import",
            event.id.value,
            store_id,
            patient_id.value,
            after={"event_type_id": event.event_type_id, "version": event.version},
        )
        return _summary(event)

    def update_json_reception(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        event_id: CareEventId,
        file_id: str,
        payload: ParsedNsipsPayload,
    ) -> NsipsAppliedEventSummary:
        if payload.patient is None or payload.prescription is None:
            raise ApplicationValidationError("更新には patient と prescription が必須です。")
        repo = self._repo
        event = repo.get_event(tenant_id, store_id, event_id)
        if event is None:
            raise ApplicationNotFoundError("更新対象の適用済み登録が見つかりません。")
        patient_id = self._resolve_json_patient(tenant_id, store_id, now, ids, payload.patient)
        if event.patient_id != patient_id:
            raise ApplicationConflictError("同じ受付番号で異なる受付データが登録済みです。")
        occurred = AwareDatetime(_dispensing_datetime(payload.prescription.dispensing_date))
        if occurred.value > now.value:
            raise ApplicationValidationError(
                "未来日時の実績イベントは作成できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )
        content_hash = _structured_content_hash(file_id, payload)
        if event.source_content_hash == content_hash:
            return _summary(event)
        medications = _prescription_medications(payload.prescription)
        mutated = event.apply_nsips_change(
            receipt_version=(event.nsips_receipt_version or 0) + 1,
            version=event.version,
            occurred_at=occurred,
            dispensed_medications=medications,
            source_content_hash=content_hash,
            replace_content_hash=True,
        )
        repo.update_event_csv_state(mutated, event.version)
        self._audit(
            tenant_id,
            actor_user_id,
            ids,
            now,
            "update",
            "care_event_nsips_import",
            mutated.id.value,
            store_id,
            event.patient_id.value,
            after={"event_type_id": mutated.event_type_id, "version": mutated.version},
        )
        return _summary(mutated)

    def unlink_json_registration_targets(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        target_ids: tuple[CareEventId, ...],
        fallback_receipt_id: str,
    ) -> (
        tuple[NsipsAppliedEventSummary, tuple[CareEventId, ...], tuple[tuple[str, str], ...]] | None
    ):
        """登録対象の紐付けをすべて解除し、代表イベント・対象集合・受付別結果を返す。"""
        repo = self._repo
        events: list[CareEvent] = []
        for target_id in target_ids:
            event = repo.get_event(tenant_id, store_id, target_id)
            if event is None:
                continue
            events.append(event)
        if not events:
            return None
        pairs = tuple(
            (
                repo.get_event_source_receipt_id(tenant_id, store_id, event.id)
                or fallback_receipt_id,
                event.id.value,
            )
            for event in events
        )
        for event in events:
            repo.unlink_event_nsips_source(tenant_id, store_id, event.id)
            self._audit(
                tenant_id,
                actor_user_id,
                ids,
                now,
                "update",
                "care_event_nsips_import",
                event.id.value,
                store_id,
                event.patient_id.value,
                after={"event_type_id": event.event_type_id, "version": event.version},
            )
        return _summary(events[0]), tuple(event.id for event in events), pairs

    def unlink_csv_registration_targets(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        target_ids: tuple[CareEventId, ...],
        receipt_ids: Sequence[str],
    ) -> list[NsipsCsvReceiptResult]:
        repo = self._repo
        results: list[NsipsCsvReceiptResult] = []
        for index, target_id in enumerate(target_ids):
            event = repo.get_event(tenant_id, store_id, target_id)
            if event is None:
                continue
            # 削除対象の受付番号は解除前の生の紐付けから特定し、削除本文の順序に依存しない。
            live_receipt_id = repo.get_event_source_receipt_id(tenant_id, store_id, target_id)
            if live_receipt_id is None:
                live_receipt_id = receipt_ids[index] if index < len(receipt_ids) else ""
            repo.unlink_event_nsips_source(tenant_id, store_id, target_id)
            self._audit(
                tenant_id,
                actor_user_id,
                ids,
                now,
                "update",
                "care_event_nsips_import",
                event.id.value,
                store_id,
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
        return results

    def apply_csv_receipt(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        receipt: NsipsCsvReceipt,
    ) -> NsipsCsvReceiptResult:
        repo = self._repo
        patient_id, created_patient = self._resolve_csv_patient(
            tenant_id, store_id, now, ids, receipt
        )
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
        existing = repo.get_event_by_receipt(tenant_id, store_id, receipt.receipt_id)
        if existing is None:
            event = CareEvent(
                CareEventId(ids.new_id()),
                tenant_id,
                patient_id,
                store_id,
                "prescription",
                COMMON_EVENT_TYPES["prescription"],
                AwareDatetime(receipt.received_at),
                now,
                actor_user_id,
                repo.get_settings(tenant_id, None).resolve(
                    repo.get_settings(tenant_id, store_id), "prescription"
                ),
                public_ref=self._new_public_ref(tenant_id),
                source_content_hash=content_hash,
                nsips_receipt_version=1,
                dispensed_medications=dispensed,
            )
            repo.add_event(event, source_receipt_id=receipt.receipt_id)
            self._audit(
                tenant_id,
                actor_user_id,
                ids,
                now,
                "create",
                "care_event_nsips_csv_import",
                event.id.value,
                store_id,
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
        existing_date = existing.occurred_at.value.astimezone(JAPAN_TIME).date()
        received_date = receipt.received_at.astimezone(JAPAN_TIME).date()
        if existing.patient_id != patient_id or existing_date != received_date:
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
        self._audit(
            tenant_id,
            actor_user_id,
            ids,
            now,
            "update",
            "care_event_nsips_csv_import",
            overwritten.id.value,
            store_id,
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
        tenant_id: TenantId,
        store_id: StoreId,
        now: AwareDatetime,
        ids: IdGenerator,
        receipt: NsipsCsvReceipt,
    ) -> tuple[CarePatientId, bool]:
        """保険証で患者を照合し、未登録ならレセコンID・NSIPS氏名で特定・登録する。"""
        repo = self._repo
        found = repo.find_patient_by_external_id(
            tenant_id,
            store_id,
            "insurance",
            receipt.insurance_symbol,
            receipt.insurance_number,
        )
        if found is None:
            by_rececon = repo.find_patient_by_external_id(
                tenant_id, store_id, "rececon", receipt.rececon_patient_id, ""
            )
            if by_rececon is not None:
                repo.link_external_id(
                    tenant_id,
                    store_id,
                    "insurance",
                    receipt.insurance_symbol,
                    receipt.insurance_number,
                    by_rececon,
                    now,
                )
                self._sync_csv_patient_name(tenant_id, now, by_rececon, receipt)
                return by_rececon, False
            patient_id = CarePatientId(ids.new_id())
            repo.add_profile(
                tenant_id,
                patient_id,
                ClinicalProfile(
                    allergies=(),
                    adverse_reactions=(),
                    full_name=receipt.patient_name,
                    full_name_kana=receipt.patient_name_kana,
                    birth_date=receipt.birth_date,
                    sex=PatientSex(receipt.sex),
                    updated_at=now,
                    public_ref=self._new_patient_public_ref(tenant_id),
                ),
            )
            repo.link_external_id(
                tenant_id,
                store_id,
                "insurance",
                receipt.insurance_symbol,
                receipt.insurance_number,
                patient_id,
                now,
            )
            repo.link_external_id(
                tenant_id,
                store_id,
                "rececon",
                receipt.rececon_patient_id,
                "",
                patient_id,
                now,
            )
            return patient_id, True
        mapped = repo.find_patient_by_external_id(
            tenant_id, store_id, "rececon", receipt.rececon_patient_id, ""
        )
        if mapped is not None and mapped != found:
            raise ApplicationConflictError("同じレセコン患者番号が別の患者に紐付いています。")
        self._sync_csv_patient_name(tenant_id, now, found, receipt)
        if mapped is None:
            repo.link_external_id(
                tenant_id, store_id, "rececon", receipt.rececon_patient_id, "", found, now
            )
        return found, False

    def _sync_csv_patient_name(
        self,
        tenant_id: TenantId,
        now: AwareDatetime,
        patient_id: CarePatientId,
        receipt: NsipsCsvReceipt,
    ) -> None:
        """NSIPS氏名が変わっていれば患者頭書きを上書きする。"""
        repo = self._repo
        profile = repo.get_profile(tenant_id, patient_id)
        if profile is None:
            raise ApplicationConflictError("患者頭書きが見つかりません。")
        if profile.full_name != receipt.patient_name:
            repo.save_profile(
                tenant_id,
                patient_id,
                replace(profile, full_name=receipt.patient_name, updated_at=now),
            )

    def _resolve_event_type(
        self, tenant_id: TenantId, event_type_id: str
    ) -> tuple[str | None, str]:
        for key, name in COMMON_EVENT_TYPES.items():
            if key == event_type_id:
                return key, name
        for item in self._repo.list_custom_event_types(tenant_id):
            if item.active and item.id == event_type_id:
                return item.id, item.name.value
        return None, ""

    def _new_public_ref(self, tenant_id: TenantId) -> str:
        """公開参照キーを重複なく採番する。"""
        repo = self._repo
        while True:
            public_ref = f"cev_{secrets.token_hex(6)}"
            if repo.get_event_by_public_ref(tenant_id, public_ref) is None:
                return public_ref

    def _new_patient_public_ref(self, tenant_id: TenantId) -> str:
        """患者公開参照キーを重複なく採番する。"""
        repo = self._repo
        while True:
            public_ref = f"pat_{secrets.token_hex(6)}"
            if repo.get_profile_by_public_ref(tenant_id, public_ref) is None:
                return public_ref

    def _audit(
        self,
        tenant_id: TenantId,
        actor_user_id: UserId,
        ids: IdGenerator,
        now: AwareDatetime,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store: StoreId,
        patient_id: str | None,
        after: dict[str, object] | None = None,
    ) -> None:
        SqlAlchemyTenantAccessRepository(self._connection).add_comprehensive_audit_log(
            AuditLog(
                id=AuditLogId(ids.new_id()),
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                operation_type=AuditOperationType(operation),
                resource_type=resource_type,
                resource_id=resource_id,
                store_id=store,
                patient_id=patient_id,
                outcome=AuditOutcome.SUCCESS,
                after_summary=after,
                anomaly_flags=(AuditAnomalyType.OFF_HOURS_ACCESS,) if is_off_hours_jst(now) else (),
                occurred_at=now,
            )
        )
