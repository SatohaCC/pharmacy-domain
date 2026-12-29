"""確定後追記・訂正、NSIPS 差分確認再完了、イベント間関連、引継ぎの VO。

原記載を物理上書きせず追記型履歴として残す方針
（medication-history.md「追記型履歴による真正性担保」）と、記録元店舗での
操作制限・本人確定・保険薬剤師資格の要件を、単体で検証できるガードとして
実装する。認可に必要な資格・権限の実照会はアプリケーション層が担い、
本モジュールは判定済みの事実（店舗一致、保険薬剤師であること）を受け取る。
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC
from enum import StrEnum
from types import MappingProxyType

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime, IntPrimitive, NonEmptyString
from app.domain.medication_history.identifiers import (
    CareEventId,
    CareEventLinkId,
    CarePatientId,
    FollowUpRecordId,
    MedicationRevisionId,
)
from app.domain.medication_history.model import CareEvent, CheckItem
from app.domain.store.identifiers import StoreId

# MedicationDraft（model.py）と同じ上限を追記・訂正内容にも適用する。
_MAX_ENTRIES = 80
_MAX_ENTRY_LENGTH = 8000


class RevisionKind(StrEnum):
    """確定済み薬歴への追記・訂正の別。"""

    ADDENDUM = "addendum"
    CORRECTION = "correction"


class RevisionReason(NonEmptyString):
    """追記・訂正を行う理由。訂正の経緯を追跡するために必須とする。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 500 or not self.value.isprintable():
            raise DomainValidationError(
                "追記・訂正の理由は500文字以内の表示可能な文字で指定してください。"
            )


class NsipsReceiptVersion(IntPrimitive):
    """NSIPS 受信履歴の版。同一受付内での受信順序を表す1以上の整数。"""

    def validate(self) -> None:
        super().validate()
        if self.value < 1:
            raise DomainValidationError("NSIPS 受信版は1以上で指定してください。")


def _validate_base_version(base_event_version: int) -> None:
    if isinstance(base_event_version, bool) or not isinstance(base_event_version, int):
        raise DomainValidationError("薬歴の版は整数で指定してください。")
    if base_event_version < 1:
        raise DomainValidationError("薬歴の版は1以上で指定してください。")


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
class NsipsDifferenceConfirmation:
    """完了後 NSIPS 変更で未完了へ戻したイベントの差分確認再完了レコード。

    記載修正が不要な場合に、確認対象受信版（``receipt_version``）の差分確認
    だけで再完了するための確認者・確認日時・対象版の記録。確定薬歴の記載
    内容そのものは変更しない。
    """

    event_id: CareEventId
    tenant_id: TenantId
    store_id: StoreId
    receipt_version: NsipsReceiptVersion
    confirmed_by: UserId
    confirmed_at: AwareDatetime
    base_event_version: int

    def __post_init__(self) -> None:
        _validate_base_version(self.base_event_version)

    def require_applicable(
        self,
        *,
        actor_store_id: StoreId,
        receipt_version: NsipsReceiptVersion,
        expected_version: int,
    ) -> None:
        """この確認を再完了に適用できる前提条件を検証する。

        記録元店舗以外の操作は認可違反、確認対象版のずれと版競合は競合
        として拒否する。
        """
        if actor_store_id != self.store_id:
            raise DomainAuthorizationError(
                "差分確認による再完了は記録元店舗でのみ行えます。",
                code="NSIPS_RECOMPLETE_OTHER_STORE",
            )
        if receipt_version != self.receipt_version:
            raise DomainConflictError(
                "確認対象の NSIPS 受信版が更新されています。",
                code="NSIPS_RECOMPLETE_VERSION_MISMATCH",
            )
        if expected_version != self.base_event_version:
            raise DomainConflictError(
                "薬歴の版が更新済みです。再読込してから再完了してください。",
                code="NSIPS_RECOMPLETE_CONFLICT",
            )


class CareEventRelationType(StrEnum):
    """イベント間関連の種別。"""

    RELATED = "related"
    FOLLOW_UP_SOURCE = "follow_up_source"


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


def resolve_effective_entries(
    event: CareEvent, revisions: Sequence[MedicationRevision]
) -> Mapping[str, str]:
    """原記載へ確定済みの追記・訂正を時系列適用し、有効本文（訂正前旧値除外）を返す。"""
    entries: dict[str, str] = (
        {item.value: value for item, value in event.draft.entries.items()}
        if event.draft is not None
        else {}
    )
    confirmed = sorted(
        (rev for rev in revisions if rev.confirmed_at is not None),
        key=lambda rev: (rev.recorded_at.value.astimezone(UTC), rev.id.value),
    )
    for rev in confirmed:
        if rev.kind == RevisionKind.CORRECTION:
            for item, value in rev.entries.items():
                entries[item.value] = value
        else:
            for item, value in rev.entries.items():
                prev = entries.get(item.value, "")
                entries[item.value] = f"{prev}\n{value}" if prev else value
    return entries
