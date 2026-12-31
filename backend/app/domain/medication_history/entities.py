"""薬歴のドメインエンティティ。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from types import MappingProxyType
from typing import Literal

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history import identifiers as _med_ids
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
    ClinicalProfileSnapshot,
    DailyProgressStatus,
    LabMeasuredValue,
    MedicationDraft,
    MedicationEntry,
    NsipsChangePolicy,
    NsipsDifferenceConfirmation,
    NsipsImportStatus,
    NsipsOperation,
    ResolvedCareSettings,
    RevisionKind,
    _validate_base_version,
)
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class CustomEventType:
    """法人内のイベント種別。利用停止後も既存イベントが参照する。"""

    id: str
    name: EventTypeName
    active: bool


@dataclass(frozen=True, slots=True)
class CareEvent:
    """イベントと薬歴記載の確定を一緒に管理する。"""

    id: _med_ids.CareEventId
    tenant_id: TenantId
    patient_id: _med_ids.CarePatientId
    store_id: StoreId
    event_type_id: str
    event_type_name: str
    occurred_at: AwareDatetime
    created_at: AwareDatetime
    created_by: UserId
    settings: ResolvedCareSettings
    version: int = 1
    draft: MedicationDraft | None = field(default=None, repr=False)
    confirmed_by: UserId | None = None
    confirmed_at: AwareDatetime | None = None
    nsips_receipt_version: int | None = None
    reopen_pending: bool = False
    nsips_change_visible: bool = False
    scheduled_at: AwareDatetime | None = None
    is_scheduled_only: bool = False
    dispensed_medications: tuple[MedicationEntry, ...] = field(default=(), repr=False)
    clinical_profile_snapshot: ClinicalProfileSnapshot | None = field(default=None, repr=False)
    public_ref: str = ""
    source_content_hash: str | None = None

    def __post_init__(self) -> None:
        if self.is_scheduled_only and self.scheduled_at is None:
            raise DomainValidationError("未実施予定イベントには予定日時が必須です。")
        if self.is_scheduled_only and (self.draft is not None or self.confirmed_at is not None):
            raise DomainValidationError("未実施予定イベントは下書き・確定状態を持てません。")
        if self.confirmed_at is None and self.clinical_profile_snapshot is not None:
            raise DomainValidationError(
                "未確定イベントは指導当時の頭書きスナップショットを持てません。"
            )

    @property
    def is_unexecuted_schedule(self) -> bool:
        """予定単独で登録された未実施の予定イベントかどうかを返す。"""
        return self.is_scheduled_only

    @property
    def reference_at(self) -> AwareDatetime:
        """日別一覧における基準時刻（受付・相談は発生時刻、未実施予定は予定時刻）を返す。"""
        if self.is_scheduled_only and self.scheduled_at is not None:
            return self.scheduled_at
        return self.occurred_at

    @property
    def progress_status(self) -> DailyProgressStatus:
        """日別一覧で表示する記載進捗を返す。"""
        if self.confirmed_at is not None:
            return (
                DailyProgressStatus.REOPEN_PENDING
                if self.reopen_pending
                else DailyProgressStatus.CONFIRMED
            )
        if self.draft is not None:
            return DailyProgressStatus.DRAFT
        return DailyProgressStatus.UNSTARTED

    def is_future_scheduled(self, now: AwareDatetime) -> bool:
        """現在時点より未来の未実施予定イベントかどうかを返す。"""
        return (
            self.is_scheduled_only
            and self.scheduled_at is not None
            and self.scheduled_at.value > now.value
        )

    def _reject_if_future(self, now: AwareDatetime, action: str) -> None:
        if self.is_future_scheduled(now) or self.occurred_at.value > now.value:
            raise DomainValidationError(
                f"未来日時の予定・実績イベントは{action}できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )

    def _require_pending_version(self, version: int) -> None:
        if self.version != version or self.confirmed_at is not None:
            raise DomainConflictError("薬歴の版が更新済み、または確定済みです。")

    @property
    def is_completed(self) -> bool:
        """完了として扱うかどうかを返す。差分確認待ちの再オープンは未完了扱いとする。"""
        return self.confirmed_at is not None and not self.reopen_pending

    def record_draft(
        self,
        draft: MedicationDraft,
        version: int,
        *,
        now: AwareDatetime | None = None,
        occurred_at: AwareDatetime | None = None,
    ) -> CareEvent:
        self._require_pending_version(version)
        if now is not None:
            self._reject_if_future(now, "下書き登録")
        if self.is_scheduled_only:
            # 予定単独イベントの実施時は scheduled_at を保持し occurred_at に実施日時を保存する。
            actual_at = (
                occurred_at
                if occurred_at is not None
                else (now if now is not None else self.occurred_at)
            )
            if now is not None and actual_at.value > now.value:
                raise DomainValidationError(
                    "未来日時の実施日時は指定できません。",
                    code="FUTURE_DATETIME_NOT_ALLOWED",
                )
            return replace(
                self,
                draft=draft,
                occurred_at=actual_at,
                is_scheduled_only=False,
                version=self.version + 1,
            )
        if occurred_at is not None:
            raise DomainValidationError("実績イベントの発生日時は下書き保存で変更できません。")
        return replace(self, draft=draft, version=self.version + 1)

    def confirm(
        self,
        actor_id: UserId,
        at: AwareDatetime,
        version: int,
        acknowledge_missing: bool,
        *,
        clinical_profile_snapshot: ClinicalProfileSnapshot | None = None,
    ) -> CareEvent:
        self._require_pending_version(version)
        self._reject_if_future(at, "確定")
        if self.draft is None:
            raise DomainConflictError("下書きが作成されていません。")
        if not acknowledge_missing and any(
            not self.draft.entries.get(item, "").strip() for item in self.settings.checklist
        ):
            raise DomainConflictError(
                "不足している記載チェック項目を確認してください。",
                code="CARE_CHECK_ITEMS_MISSING",
            )
        return replace(
            self,
            confirmed_by=actor_id,
            confirmed_at=at,
            version=self.version + 1,
            clinical_profile_snapshot=clinical_profile_snapshot,
        )

    def apply_nsips_change(
        self,
        receipt_version: int,
        version: int,
        occurred_at: AwareDatetime | None = None,
    ) -> CareEvent:
        """NSIPS 再受信を反映し、完了後の変更時は設定方針に従い状態を遷移させる。

        未確定イベントでは受信版の記録のみ行い、発生日時が指定された場合は
        受信した受付日時に更新する。確定済みイベントでは、
        ``REOPEN`` 方針なら差分確認待ち（未完了扱い）へ戻し、
        ``KEEP_COMPLETED`` 方針なら完了を維持したまま変更表示を残す。
        薬剤師の記載・確定情報は上書きしない。版のずれは競合として拒否する。
        """
        if not isinstance(receipt_version, bool) and isinstance(receipt_version, int):
            valid_receipt = receipt_version >= 1
        else:
            valid_receipt = False
        if not valid_receipt:
            raise DomainValidationError("NSIPS 受信版は1以上で指定してください。")
        if self.version != version:
            raise DomainConflictError("薬歴の版が更新済みです。再読込してから反映してください。")
        if self.nsips_receipt_version is not None and receipt_version <= self.nsips_receipt_version:
            raise DomainConflictError("NSIPS 受信版は最新の受信版より新しい版を指定してください。")
        effective_occurred_at = occurred_at if occurred_at is not None else self.occurred_at
        if self.confirmed_at is None:
            return replace(
                self,
                occurred_at=effective_occurred_at,
                nsips_receipt_version=receipt_version,
                version=self.version + 1,
            )
        if self.settings.nsips_change_policy == NsipsChangePolicy.KEEP_COMPLETED:
            return replace(
                self,
                occurred_at=effective_occurred_at,
                nsips_receipt_version=receipt_version,
                nsips_change_visible=True,
                version=self.version + 1,
            )
        return replace(
            self,
            occurred_at=effective_occurred_at,
            nsips_receipt_version=receipt_version,
            reopen_pending=True,
            version=self.version + 1,
        )

    def apply_csv_overwrite(
        self,
        *,
        occurred_at: AwareDatetime,
        dispensed_medications: tuple[MedicationEntry, ...],
        source_content_hash: str,
        nsips_receipt_version: int,
    ) -> CareEvent:
        """CSV再送による上書きを反映した新しいイベントを返す。

        未確定イベントでは内容を置き換える。確定済みイベントでは再完了フローに
        従い差分確認待ち（未完了扱い）へ戻す。受信版を通番で進め、再完了の照合に使う。
        版の競合は永続化時の版ガードで拒否する。
        """
        return replace(
            self,
            occurred_at=occurred_at,
            dispensed_medications=dispensed_medications,
            source_content_hash=source_content_hash,
            nsips_receipt_version=nsips_receipt_version,
            reopen_pending=True if self.confirmed_at is not None else self.reopen_pending,
            version=self.version + 1,
        )

    def reconfirm_nsips_difference(
        self, confirmation: NsipsDifferenceConfirmation, version: int
    ) -> CareEvent:
        """差分確認による再完了を反映し、未完了扱いを解消する新しいイベントを返す。

        記載修正が不要な場合に、確認対象受信版の差分確認だけで再完了する。
        記載内容自体は変更しない。対象外の状態・版のずれは拒否する。
        """
        if self.confirmed_at is None or not self.reopen_pending:
            raise DomainConflictError(
                "差分確認による再完了は未完了へ戻された確定済みイベントでのみ行えます。",
                code="NSIPS_RECOMPLETE_NOT_PENDING",
            )
        if confirmation.event_id != self.id or confirmation.tenant_id != self.tenant_id:
            raise DomainConflictError(
                "差分確認の対象イベントが一致しません。",
                code="NSIPS_RECOMPLETE_EVENT_MISMATCH",
            )
        if (
            confirmation.receipt_version.value != self.nsips_receipt_version
            or self.nsips_receipt_version is None
        ):
            raise DomainConflictError(
                "確認対象の NSIPS 受信版が更新されています。",
                code="NSIPS_RECOMPLETE_VERSION_MISMATCH",
            )
        if version != self.version:
            raise DomainConflictError("薬歴の版が更新済みです。再読込してから再完了してください。")
        if confirmation.base_event_version != self.version:
            raise DomainConflictError(
                "差分確認の基準版が薬歴の版と一致しません。",
                code="NSIPS_RECOMPLETE_CONFLICT",
            )
        return replace(self, reopen_pending=False, version=self.version + 1)


_MAX_ENTRIES = 80


_MAX_ENTRY_LENGTH = 8000


def _freeze_entries(
    entries: Mapping[CheckItem, str],
) -> Mapping[CheckItem, str]:
    if len(entries) > _MAX_ENTRIES or any(
        len(value) > _MAX_ENTRY_LENGTH for value in entries.values()
    ):
        raise DomainValidationError("記載は80項目以内、各項目は8000文字以内で入力してください。")
    return MappingProxyType(dict(entries))


@dataclass(frozen=True, slots=True)
class MedicationRevision:
    """確定済み薬歴への追記・訂正一回分の追記型履歴レコード。

    原記載（``before_entries``）を変更せず、追記・訂正後の内容（``entries``）
    を新しい履歴として保持する。確定は実施薬剤師本人が行い、確定後は
    物理上書きできない（データクラスは不変で、内容は読み取り専用写し）。
    """

    id: MedicationRevisionId
    event_id: CareEventId
    tenant_id: TenantId
    patient_id: CarePatientId
    store_id: StoreId
    author_id: UserId
    kind: RevisionKind
    reason: RevisionReason
    before_entries: Mapping[CheckItem, str]
    entries: Mapping[CheckItem, str]
    recorded_at: AwareDatetime
    base_event_version: int
    confirmed_by: UserId | None = None
    confirmed_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        _validate_base_version(self.base_event_version)
        object.__setattr__(self, "before_entries", _freeze_entries(self.before_entries))
        object.__setattr__(self, "entries", _freeze_entries(self.entries))
        if (self.confirmed_by is None) != (self.confirmed_at is None):
            raise DomainValidationError("確定者と確定日時はそろって指定してください。")
        if self.confirmed_by is not None and self.confirmed_by != self.author_id:
            raise DomainValidationError("追記・訂正の確定は実施薬剤師本人が行ってください。")

    @property
    def is_confirmed(self) -> bool:
        """確定済みかどうかを返す。"""
        return self.confirmed_at is not None

    def confirm(
        self,
        confirmer_id: UserId,
        *,
        actor_store_id: StoreId,
        is_insurance_pharmacist: bool,
        at: AwareDatetime,
        expected_version: int,
    ) -> MedicationRevision:
        """追記・訂正を本人の確定として成立させる新しい履歴を返す。

        記録元店舗の操作権限と有効な保険薬剤師登録の実照会は呼び出し側が
        行い、結果（``actor_store_id`` が記録元店舗と一致すること、
        ``is_insurance_pharmacist``）をここで検証する。確定済みの履歴の
        再確定は、版がずれた確認は競合として拒否する。
        """
        if self.is_confirmed:
            raise DomainConflictError(
                "確定済みの追記・訂正は物理上書きできません。",
                code="MEDICATION_REVISION_ALREADY_CONFIRMED",
            )
        if expected_version != self.base_event_version:
            raise DomainConflictError(
                "薬歴の版が更新済みです。再読込してから確定してください。",
                code="MEDICATION_REVISION_VERSION_CONFLICT",
            )
        if actor_store_id != self.store_id:
            raise DomainAuthorizationError(
                "追記・訂正は記録元店舗でのみ確定できます。",
                code="MEDICATION_REVISION_OTHER_STORE",
            )
        if not is_insurance_pharmacist:
            raise DomainAuthorizationError(
                "追記・訂正の確定には有効な保険薬剤師登録が必要です。",
                code="MEDICATION_REVISION_NOT_INSURED_PHARMACIST",
            )
        if confirmer_id != self.author_id:
            raise DomainAuthorizationError(
                "追記・訂正は実施した薬剤師本人が確定してください。",
                code="MEDICATION_REVISION_NOT_AUTHOR",
            )
        return replace(self, confirmed_by=confirmer_id, confirmed_at=at)


@dataclass(frozen=True, slots=True)
class CareEventLink:
    """同一テナント・同一患者の範囲で張るイベント間関連一回分。

    関連元・関連先は単一の ``tenant_id`` と ``patient_id`` を共有するため、
    別テナントや別患者のイベント同士の関連はこの型では表現できない。
    関連を張っても相手記録の所属店舗や追記・訂正権限は変わらない。
    """

    id: CareEventLinkId
    tenant_id: TenantId
    patient_id: CarePatientId
    source_event_id: CareEventId
    target_event_id: CareEventId
    relation_type: CareEventRelationType
    registered_by: UserId
    registered_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.source_event_id == self.target_event_id:
            raise DomainValidationError(
                "イベント自身とは関連づけできません。",
                code="CARE_EVENT_LINK_SELF",
            )


@dataclass(frozen=True, slots=True)
class FollowUpHandover:
    """フォローアップの店舗間引継ぎ一回分の参照情報。

    引継ぎ先店舗は元店舗とは別の店舗であり、引継ぎ先で作成した新しい
    イベント（``receiving_event_id``）を実施記録として残す。元の記録は
    変更せず、引継ぎによって元店舗の薬歴への追記・訂正権限は付与されない。
    """

    record_id: FollowUpRecordId
    tenant_id: TenantId
    patient_id: CarePatientId
    source_event_id: CareEventId
    source_store_id: StoreId
    receiving_store_id: StoreId
    receiving_event_id: str
    implemented_by: UserId
    implemented_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.receiving_store_id == self.source_store_id:
            raise DomainValidationError(
                "店舗間引継ぎでは引継ぎ先店舗が元店舗と異なる必要があります。",
                code="FOLLOW_UP_HANDOVER_SAME_STORE",
            )
        if not self.receiving_event_id or not self.receiving_event_id.isprintable():
            raise DomainValidationError(
                "引継ぎ先の実施記録イベントを指定してください。",
                code="FOLLOW_UP_HANDOVER_EVENT_REQUIRED",
            )

    @property
    def grants_source_revision_rights(self) -> bool:
        """引継ぎが元薬歴への追記・訂正権限を与えるかどうか（常に偽）。"""
        return False


@dataclass(frozen=True, slots=True)
class LabResult:
    """患者の検査値1回分を表す追記専用エンティティ（物理上書き禁止）。"""

    id: LabResultId
    series_id: LabResultSeriesId
    revision: int
    supersedes_id: LabResultId | None
    tenant_id: TenantId
    patient_id: CarePatientId
    store_id: StoreId
    item_name: LabItemName
    lab_item_name: str | None
    measured_value: LabMeasuredValue
    unit: LabResultUnit
    measured_on: date
    source: LabResultSource
    correction_reason: RevisionReason | None
    origin_created_at: AwareDatetime
    recorded_by: UserId
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.revision < 1:
            raise DomainValidationError("検査値の改訂番号は1以上で指定してください。")
        if self.revision == 1:
            if self.supersedes_id is not None or self.correction_reason is not None:
                raise DomainValidationError("初回登録の検査値に訂正情報は指定できません。")
            if self.series_id.value != self.id.value:
                raise DomainValidationError(
                    "初回登録の検査値シリーズIDは自身のIDと一致する必要があります。"
                )
        elif self.supersedes_id is None or self.correction_reason is None:
            raise DomainValidationError("訂正行の検査値には置換元IDと訂正理由が必須です。")

    def validate_not_future(self, today_jst: date) -> None:
        """検査日が JST 当日以前であることを検証する。"""
        if self.measured_on > today_jst:
            raise DomainValidationError(
                "未来日の検査値は登録できません。",
                code="FUTURE_DATE_NOT_ALLOWED",
            )

    def correct(
        self,
        *,
        new_id: LabResultId,
        actor_store_id: StoreId,
        expected_revision: int,
        item_name: LabItemName,
        lab_item_name: str | None,
        measured_value: LabMeasuredValue,
        unit: LabResultUnit,
        measured_on: date,
        source: LabResultSource,
        reason: RevisionReason,
        recorded_by: UserId,
        recorded_at: AwareDatetime,
        today_jst: date,
    ) -> LabResult:
        """追記型の訂正レコードを生成する（元の行は変更しない）。"""
        if actor_store_id != self.store_id:
            raise DomainAuthorizationError(
                "検査値を訂正できるのは記録元店舗のみです。",
                code="LAB_RESULT_STORE_MISMATCH",
            )
        if expected_revision != self.revision:
            raise DomainConflictError(
                "検査値が更新されています。再読み込みしてください。",
                code="LAB_RESULT_REVISION_CONFLICT",
            )
        if measured_on > today_jst:
            raise DomainValidationError(
                "未来日の検査値は登録できません。",
                code="FUTURE_DATE_NOT_ALLOWED",
            )
        return LabResult(
            id=new_id,
            series_id=self.series_id,
            revision=self.revision + 1,
            supersedes_id=self.id,
            tenant_id=self.tenant_id,
            patient_id=self.patient_id,
            store_id=self.store_id,
            item_name=item_name,
            lab_item_name=lab_item_name,
            measured_value=measured_value,
            unit=unit,
            measured_on=measured_on,
            source=source,
            correction_reason=reason,
            origin_created_at=self.origin_created_at,
            recorded_by=recorded_by,
            recorded_at=recorded_at,
        )


@dataclass(frozen=True, slots=True)
class PrescriptionAudit:
    """受付に対する処方監査（相互作用・重複・禁忌の確認結果）を表す追記専用エンティティ。"""

    id: PrescriptionAuditId
    tenant_id: TenantId
    patient_id: CarePatientId
    event_id: CareEventId
    store_id: StoreId
    audited_at: AwareDatetime
    interaction_status: AuditCheckStatus
    duplication_status: AuditCheckStatus
    contraindication_status: AuditCheckStatus
    confirmation_summary: PrescriptionAuditNote
    recorded_by: UserId
    recorded_at: AwareDatetime

    def validate_not_future(self, now: AwareDatetime) -> None:
        """監査日時が現在日時以前であることを検証する（等価な場合は受理する）。"""
        if self.audited_at.value > now.value:
            raise DomainValidationError(
                "未来日時の処方監査は登録できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )


@dataclass(frozen=True, slots=True)
class PrescriptionInquiry:
    """処方監査に連動する疑義照会と回答を表す追記専用エンティティ。"""

    id: PrescriptionInquiryId
    audit_id: PrescriptionAuditId
    tenant_id: TenantId
    patient_id: CarePatientId
    store_id: StoreId
    inquired_at: AwareDatetime
    inquiry_content: PrescriptionInquiryContent
    response_content: PrescriptionInquiryResponse | None
    prescription_changed: bool
    recorded_by: UserId
    recorded_at: AwareDatetime

    def validate_not_future(self, now: AwareDatetime) -> None:
        """照会日時が現在日時以前であることを検証する（等価な場合は受理する）。"""
        if self.inquired_at.value > now.value:
            raise DomainValidationError(
                "未来日時の疑義照会は登録できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )

    def validate_for_audit(self, audit: PrescriptionAudit, actor_store_id: StoreId) -> None:
        """連動先の処方監査および記録元店舗との整合を検証する。"""
        if actor_store_id != audit.store_id:
            raise DomainAuthorizationError(
                "疑義照会を連動できるのは処方監査の記録元店舗のみです。",
                code="PRESCRIPTION_INQUIRY_STORE_MISMATCH",
            )
        if (
            self.audit_id != audit.id
            or self.tenant_id != audit.tenant_id
            or self.patient_id != audit.patient_id
            or self.store_id != audit.store_id
        ):
            raise DomainValidationError(
                "疑義照会の連動先である処方監査と内容が一致しません。",
                code="PRESCRIPTION_INQUIRY_AUDIT_MISMATCH",
            )


@dataclass(frozen=True, slots=True)
class RemainingMedicationStatus:
    """受付に対する残薬確認（確認有無・残薬有無・残薬数・理由・次回確認計画）を表す追記専用エンティティ。"""

    id: RemainingMedicationStatusId
    tenant_id: TenantId
    patient_id: CarePatientId
    event_id: CareEventId
    store_id: StoreId
    confirmed: bool
    has_remaining: bool | None
    remaining_quantity: RemainingMedicationQuantity | None
    reason: RemainingMedicationReason | None
    next_confirmation_plan: NextConfirmationPlan | None
    recorded_by: UserId
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        """確認有無・残薬有無・残薬数・理由・次回確認計画の組み合わせ不変条件を検証する。"""
        if self.confirmed:
            if self.has_remaining is None:
                raise DomainValidationError("確認済みの場合は残薬有無を指定してください。")
            if self.has_remaining:
                if self.remaining_quantity is None:
                    raise DomainValidationError("残薬がある場合は残薬数を指定してください。")
                if self.reason is None:
                    raise DomainValidationError("残薬がある場合は理由を指定してください。")
            elif self.remaining_quantity is not None:
                raise DomainValidationError("残薬がない場合は残薬数を指定できません。")
        else:
            if self.has_remaining is not None:
                raise DomainValidationError("未確認の場合は残薬有無を指定できません。")
            if self.remaining_quantity is not None:
                raise DomainValidationError("未確認の場合は残薬数を指定できません。")
            if self.reason is None:
                raise DomainValidationError("未確認の場合は理由を指定してください。")
            if self.next_confirmation_plan is None:
                raise DomainValidationError("未確認の場合は次回確認計画を指定してください。")

    def validate_not_future_reception(
        self,
        reception_at: AwareDatetime,
        now: AwareDatetime,
        *,
        is_scheduled_only: bool = False,
    ) -> None:
        """対象受付が未実施予定または未来日時でないことを検証する（等価な現在日時は受理する）。"""
        if is_scheduled_only or reception_at.value > now.value:
            raise DomainValidationError(
                "未来日時の受付または未実施予定には残薬確認を登録できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )


@dataclass(frozen=True, slots=True)
class NsipsImportFile:
    """NSIPS 受信ファイル 1 件の取込台帳集約。"""

    id: NsipsImportFileId
    tenant_id: TenantId
    store_id: StoreId
    file_name: NsipsFileName
    file_id: NsipsFileId
    operation: NsipsOperation
    status: NsipsImportStatus
    received_at: AwareDatetime
    raw_payload: str = field(repr=False)
    recorded_by: UserId
    target_event_id: CareEventId | None = None
    target_event_ids: tuple[CareEventId, ...] = ()
    processed_at: AwareDatetime | None = None
    failure_reason: NsipsFailureReason | None = None
    retention_until: AwareDatetime | None = None
    payload_format: Literal["json", "csv"] | None = None
    patient_id: CarePatientId | None = None
    failure_code: str | None = None
    failure_kind: Literal["validation", "conflict", "not_found"] | None = None
    failure_row_errors: tuple[tuple[int, str, str], ...] = ()
    failure_column_count: int | None = None
    result_receipts: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.payload_format not in (None, "json", "csv"):
            raise DomainValidationError("NSIPS取込の形式はjsonまたはcsvで指定してください。")
        if self.failure_kind not in (None, "validation", "conflict", "not_found"):
            raise DomainValidationError("NSIPS取込の失敗種別が正しくありません。")

    @classmethod
    def receive(
        cls,
        *,
        id: NsipsImportFileId,
        tenant_id: TenantId,
        store_id: StoreId,
        file_name: NsipsFileName,
        file_id: NsipsFileId,
        operation: NsipsOperation,
        received_at: AwareDatetime,
        raw_payload: str,
        recorded_by: UserId,
        retention_until: AwareDatetime | None = None,
        payload_format: Literal["json", "csv"] | None = None,
        patient_id: CarePatientId | None = None,
    ) -> NsipsImportFile:
        """受信直後（RECEIVED）の台帳レコードを生成する。"""
        return cls(
            id=id,
            tenant_id=tenant_id,
            store_id=store_id,
            file_name=file_name,
            file_id=file_id,
            operation=operation,
            status=NsipsImportStatus.RECEIVED,
            received_at=received_at,
            raw_payload=raw_payload,
            recorded_by=recorded_by,
            retention_until=retention_until,
            payload_format=payload_format,
            patient_id=patient_id,
        )

    def mark_applied(
        self,
        *,
        processed_at: AwareDatetime,
        target_event_id: CareEventId | None,
        target_event_ids: tuple[CareEventId, ...] = (),
        result_receipts: tuple[tuple[str, str], ...] = (),
    ) -> NsipsImportFile:
        """台帳を適用済み（APPLIED）へ遷移させる（受信・失敗からのみ）。

        初回応答の受付番号とイベントの対応を保持し、再送応答の組み立てと
        後続の更新・削除での受付特定に使う。失敗時の記録はすべて取り除く。
        """
        if self.status is NsipsImportStatus.APPLIED:
            raise DomainConflictError("適用済みのNSIPS取込台帳は再適用できません。")
        resolved_ids = target_event_ids or (
            (target_event_id,) if target_event_id is not None else ()
        )
        resolved_target = target_event_id or (resolved_ids[0] if resolved_ids else None)
        return replace(
            self,
            status=NsipsImportStatus.APPLIED,
            processed_at=processed_at,
            target_event_id=resolved_target,
            target_event_ids=resolved_ids,
            failure_reason=None,
            failure_code=None,
            failure_kind=None,
            failure_row_errors=(),
            failure_column_count=None,
            result_receipts=result_receipts,
        )

    def mark_failed(
        self,
        *,
        failure_reason: NsipsFailureReason,
        processed_at: AwareDatetime,
        failure_code: str | None = None,
        failure_kind: Literal["validation", "conflict", "not_found"] | None = None,
        failure_row_errors: tuple[tuple[int, str, str], ...] = (),
        failure_column_count: int | None = None,
    ) -> NsipsImportFile:
        """台帳を失敗（FAILED）へ遷移させる（適用済みからは遷移しない）。

        失敗コードと安全な詳細を保持し、再送時に再処理せず同じ失敗を返す。
        """
        if self.status is NsipsImportStatus.APPLIED:
            raise DomainConflictError("適用済みのNSIPS取込台帳は失敗へできません。")
        return replace(
            self,
            status=NsipsImportStatus.FAILED,
            processed_at=processed_at,
            failure_reason=failure_reason,
            failure_code=failure_code,
            failure_kind=failure_kind,
            failure_row_errors=failure_row_errors,
            failure_column_count=failure_column_count,
        )
