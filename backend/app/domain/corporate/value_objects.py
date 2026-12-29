"""法人コンテキストの Value Object。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationKey,
    CorporationName,
    CustodianName,
    RepresentativeName,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.identifiers import StoreId


class CorporationCategory(StrEnum):
    """法人の区分。個人開設者も同一モデルで管理する。"""

    CORPORATION = "corporation"
    INDIVIDUAL = "individual"


@dataclass(frozen=True, slots=True)
class CorporationStatusRule:
    """法人の存続状態ごとに適用される遷移・更新・利用制限のルール。"""

    is_terminal: bool
    suspends_usage: bool
    allows_profile_update: bool
    allows_usage_activation: bool


class CorporationStatus(StrEnum):
    """法人の存続状態。合併消滅や解散でもレコードは削除せず保持する。"""

    _rule: CorporationStatusRule

    def __new__(cls, value: str, rule: CorporationStatusRule | None = None) -> Self:
        if not isinstance(rule, CorporationStatusRule):
            raise TypeError("CorporationStatus の定義には CorporationStatusRule が必須です。")
        obj = str.__new__(cls, value)
        obj._value_ = value
        obj._rule = rule
        return obj

    ACTIVE = (
        "active",
        CorporationStatusRule(
            is_terminal=False,
            suspends_usage=False,
            allows_profile_update=True,
            allows_usage_activation=True,
        ),
    )
    DISSOLVED = (
        "dissolved",
        CorporationStatusRule(
            is_terminal=True,
            suspends_usage=True,
            allows_profile_update=False,
            allows_usage_activation=False,
        ),
    )
    MERGED_OUT = (
        "merged_out",
        CorporationStatusRule(
            is_terminal=True,
            suspends_usage=True,
            allows_profile_update=False,
            allows_usage_activation=False,
        ),
    )

    @property
    def is_terminal(self) -> bool:
        """存続状態が終端状態かどうかを返す。"""
        return self._rule.is_terminal

    @property
    def suspends_usage(self) -> bool:
        """この存続状態への遷移時にシステム利用を停止するかどうかを返す。"""
        return self._rule.suspends_usage

    @property
    def allows_profile_update(self) -> bool:
        """通常の基本情報更新を許可するかどうかを返す。"""
        return self._rule.allows_profile_update

    @property
    def allows_usage_activation(self) -> bool:
        """システム利用の開始・再開を許可するかどうかを返す。"""
        return self._rule.allows_usage_activation


class CorporationUsageStatus(StrEnum):
    """法人のシステム利用状態。関係図上の参照専用（未利用）とシステム利用中を区別する。"""

    NOT_STARTED = "not_started"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class CorporationChangeKind(StrEnum):
    """法人履歴に残す業務操作。"""

    _is_status_change: bool

    def __new__(cls, value: str, is_status_change: bool | None = None) -> Self:
        if not isinstance(is_status_change, bool):
            raise TypeError("CorporationChangeKind の定義には is_status_change の指定が必須です。")
        obj = str.__new__(cls, value)
        obj._value_ = value
        obj._is_status_change = is_status_change
        return obj

    LEGACY = ("legacy", False)
    REGISTRATION = ("registration", False)
    PROFILE = ("profile", False)
    CORRECTION = ("correction", False)
    USAGE_STATUS = ("usage_status", False)
    DISSOLUTION = ("dissolution", True)
    MERGER = ("merger", True)

    @property
    def is_status_change(self) -> bool:
        """存続状態の変更を表す操作種別かどうかを返す。"""
        return self._is_status_change


_STATUS_CHANGE_KINDS: dict[CorporationStatus, CorporationChangeKind | None] = {
    CorporationStatus.ACTIVE: None,
    CorporationStatus.DISSOLVED: CorporationChangeKind.DISSOLUTION,
    CorporationStatus.MERGED_OUT: CorporationChangeKind.MERGER,
}


def _validate_status_change_kinds(
    mapping: Mapping[CorporationStatus, CorporationChangeKind | None],
) -> None:
    missing = set(CorporationStatus) - set(mapping)
    if missing:
        names = ", ".join(sorted(status.value for status in missing))
        raise ValueError(f"CorporationStatus に対応する履歴種別が未定義です: {names}")
    for status, kind in mapping.items():
        if kind is not None and not kind.is_status_change:
            raise ValueError(
                f"状態遷移先 {status.value} に状態変更ではない履歴種別 "
                f"{kind.value} は指定できません。"
            )


_validate_status_change_kinds(_STATUS_CHANGE_KINDS)


def status_change_kind_for(status: CorporationStatus) -> CorporationChangeKind | None:
    """存続状態に対応する履歴操作種別を返す。未定義状態は ValueError。"""
    if status not in _STATUS_CHANGE_KINDS:
        raise ValueError(f"未定義の存続状態です: {status}")
    return _STATUS_CHANGE_KINDS[status]


@dataclass(frozen=True, slots=True)
class CorporationRevision:
    """法人の登録・移行・基本情報変更・訂正・状態遷移の追記レコード。"""

    name: CorporationName
    corporate_number: CorporateNumber | None
    address: CorporateAddress
    status: CorporationStatus
    usage_status: CorporationUsageStatus
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    kind: CorporationChangeKind
    representative_name: RepresentativeName | None = None
    surviving_corporation_id: CorporationId | None = None


@dataclass(frozen=True, slots=True)
class CorporationSnapshot:
    """指定日・指定記録時点または現在時点における法人の投影スナップショット。"""

    corporation_id: CorporationId
    corporation_key: CorporationKey
    category: CorporationCategory
    name: CorporationName
    representative_name: RepresentativeName | None
    corporate_number: CorporateNumber | None
    address: CorporateAddress
    status: CorporationStatus
    usage_status: CorporationUsageStatus
    period: EffectiveDateRange
    created_at: AwareDatetime
    updated_at: AwareDatetime
    recorded_at: AwareDatetime
    source_recorded_at: AwareDatetime
    kind: CorporationChangeKind
    surviving_corporation_id: CorporationId | None = None


class CorporateRelationType(StrEnum):
    """法人間関係の種別。親子関係の方向は親から子。"""

    PARENT_CHILD = "parent_child"
    AFFILIATE = "affiliate"
    FC_VC = "fc_vc"


@dataclass(frozen=True, slots=True)
class CorporateRelationRevision:
    """関係の適用期間を、システム記録日時ごとに保持する。"""

    period: EffectiveDateRange
    recorded_at: AwareDatetime


# 以下は `reimbursement_master.py` からの逐語移設である。
class ReimbursementMasterKind(StrEnum):
    """算定用マスタの種別。薬価・調剤報酬・地方公費等を区別する。"""

    DRUG_PRICE = "drug_price"
    DISPENSING_FEE = "dispensing_fee"
    LOCAL_PUBLIC = "local_public"
    OTHER = "other"


class StoreMasterApplicationStatus(StrEnum):
    """店舗別適用記録の状態。適用予定・適用済み・配信失敗を表す。"""

    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"


# 以下は `succession.py` からの逐語移設である。
class SuccessionKind(StrEnum):
    """データ承継の発生要因。"""

    BUSINESS_TRANSFER = "business_transfer"
    ABSORPTION_MERGER = "absorption_merger"
    INCORPORATION = "incorporation"


class StoreIdContinuity(StrEnum):
    """承継時に店舗 ID を継続するか新規に発行するか。"""

    CONTINUE_EXISTING = "continue_existing"
    ISSUE_NEW = "issue_new"


class SuccessionStatus(StrEnum):
    """データ承継の処理状態。"""

    DRAFT = "draft"
    APPROVED = "approved"
    EXECUTED = "executed"


class SuccessionRecordType(StrEnum):
    """承継範囲に含める記録種別。譲渡前の調剤・請求実績を保護する対象を含む。"""

    DISPENSING = "dispensing"
    BILLING = "billing"


class ConsentPolicy(StrEnum):
    """患者情報の承継を正当化する同意・共同利用方針。"""

    PATIENT_CONSENT = "patient_consent"
    JOINT_USE = "joint_use"


@dataclass(frozen=True, slots=True)
class SuccessionScope:
    """承認対象となる店舗・記録種別と同意・共同利用方針の範囲。"""

    store_ids: frozenset[StoreId]
    record_types: frozenset[SuccessionRecordType]
    consent_policy: ConsentPolicy

    @property
    def is_empty(self) -> bool:
        """店舗または記録種別のいずれかが空で承継範囲が成立しないかどうかを返す。"""
        return not self.store_ids or not self.record_types

    def contains_store(self, store_id: StoreId) -> bool:
        """承認済み範囲に対象店舗が含まれているかどうかを返す。"""
        return store_id in self.store_ids


# 以下は `retention_export.py` からの逐語移設である。
class RetentionExportStatus(StrEnum):
    """法定保存出力の処理状態。承認から復元確認まで順に進む。"""

    PREPARING = "preparing"
    APPROVED = "approved"
    EXPORTED = "exported"
    HANDED_OVER = "handed_over"
    RECEIVED = "received"
    RESTORED = "restored"


class RetentionRecordType(StrEnum):
    """法定保存の対象記録種別。新しい保存対象はこの列挙へ追加する（拡張ポイント）。"""

    MEDICATION_HISTORY = "medication_history"
    DISPENSING_RECORD = "dispensing_record"
    PRESCRIPTION = "prescription"


@dataclass(frozen=True, slots=True)
class RetentionScope:
    """承認対象となる法人・店舗・記録種別と保管期限・保管担当者の範囲。

    空の店舗集合または空の記録種別集合ではスコープが成立しないため生成時に拒否する。
    保管期限は日付型でなければならない。基準日との前後関係（期限切れ等）の判断は、
    基準日を受け取る利用側の責務とし、本 VO では保持しない。
    """

    corporation_id: CorporationId
    store_ids: frozenset[StoreId]
    record_types: frozenset[RetentionRecordType]
    retention_until: date
    custodian_name: CustodianName

    def __post_init__(self) -> None:
        if not isinstance(self.store_ids, frozenset):
            raise DomainValidationError(
                "対象店舗は不変集合で指定してください。",
                details={"field": "store_ids"},
            )
        if not self.store_ids:
            raise DomainValidationError(
                "法定保存の対象店舗を 1 つ以上指定してください。",
                details={"field": "store_ids"},
            )
        if not isinstance(self.record_types, frozenset):
            raise DomainValidationError(
                "対象記録種別は不変集合で指定してください。",
                details={"field": "record_types"},
            )
        if not self.record_types:
            raise DomainValidationError(
                "法定保存の対象記録種別を 1 つ以上指定してください。",
                details={"field": "record_types"},
            )
        if not isinstance(self.retention_until, date) or isinstance(self.retention_until, datetime):
            raise DomainValidationError(
                "保管期限は日付で指定してください。",
                details={"field": "retention_until"},
            )
        if not isinstance(self.custodian_name, CustodianName):
            raise DomainValidationError(
                "保管担当者名を指定してください。",
                details={"field": "custodian_name"},
            )

    def contains_store(self, store_id: StoreId) -> bool:
        """承認対象範囲に対象店舗が含まれているかどうかを返す。"""
        return store_id in self.store_ids

    def ensure_contains_store(self, store_id: StoreId) -> None:
        """承認対象範囲外の店舗を指定した場合に拒否する。"""
        if not self.contains_store(store_id):
            raise DomainValidationError(
                "承認範囲外の店舗は法定保存の出力対象にできません。",
                details={"store_id": store_id.value},
            )


@dataclass(frozen=True, slots=True)
class RetentionExportManifest:
    """記録種別ごとに出力手段を対応付ける拡張可能なマニフェスト。

    既知の記録種別には既定の出力手段を割り当て、将来追加される記録種別は
    :meth:`with_builder` で出力手段を登録してから出力する。登録のない
    記録種別の出力を試みた場合は拒否する。
    """

    builders: Mapping[RetentionRecordType, str] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "builders", MappingProxyType(dict(self.builders)))
        for record_type, builder in self.builders.items():
            if not isinstance(record_type, RetentionRecordType):
                raise DomainValidationError(
                    "マニフェストの記録種別が不正です。",
                    details={"field": "manifest_builders"},
                )
            if not isinstance(builder, str) or not builder.strip():
                raise DomainValidationError(
                    "マニフェストの出力手段名を指定してください。",
                    details={"field": "manifest_builders"},
                )

    def with_builder(
        self, record_type: RetentionRecordType, builder: str
    ) -> RetentionExportManifest:
        """未実装領域の記録種別に出力手段を登録したマニフェストを返す。"""
        if not builder.strip():
            raise DomainValidationError(
                "マニフェストの出力手段名を指定してください。",
                details={"field": "manifest_builders"},
            )
        next_builders = dict(self.builders)
        next_builders[record_type] = builder
        return replace(self, builders=MappingProxyType(next_builders))

    def resolve(self, record_type: RetentionRecordType) -> str:
        """記録種別の出力手段を返す。未登録の場合は出力を拒否する。"""
        try:
            return self.builders[record_type]
        except KeyError as exc:
            raise DomainValidationError(
                "未実装の記録種別はマニフェストへの出力手段の登録が必要です。",
                details={"record_type": record_type.value},
            ) from exc


def default_manifest_builders() -> RetentionExportManifest:
    """既知の記録種別に対応する既定のマニフェストを返す（`retention_export.py` から逐語移設）。"""
    manifest = RetentionExportManifest(builders={})
    manifest = manifest.with_builder(
        RetentionRecordType.MEDICATION_HISTORY, "default_medication_history_exporter"
    )
    manifest = manifest.with_builder(
        RetentionRecordType.DISPENSING_RECORD, "default_dispensing_record_exporter"
    )
    return manifest.with_builder(RetentionRecordType.PRESCRIPTION, "default_prescription_exporter")


@dataclass(frozen=True, slots=True)
class CorporateRelationValidationRule:
    """法人間関係の種別ごとに適用する不変条件ルール。"""

    reject_reverse_duplicate: bool
    single_parent_per_target: bool
    forbid_cycles: bool
