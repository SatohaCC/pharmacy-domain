"""法人コンテキストの Value Object。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Self

from app.domain.corporate.exceptions import InvalidCorporationTransitionError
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

if TYPE_CHECKING:
    from app.domain.corporate.entities import Corporation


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
class CorporationHistory:
    """履歴照会用に法人の改訂を記録順で保持する。"""

    corporation: Corporation
    revisions: tuple[CorporationRevision, ...]

    def __post_init__(self) -> None:
        if not self.revisions:
            raise DomainValidationError("法人には少なくとも1件の履歴記録が必要です。")
        first = self.revisions[0]
        if first.kind not in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY):
            raise DomainValidationError("法人履歴の先頭は登録または移行記録である必要があります。")
        if any(
            rev.kind in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY)
            for rev in self.revisions[1:]
        ):
            raise DomainValidationError("登録または移行記録は先頭以外の位置に含められません。")
        if first.recorded_at < self.corporation.created_at:
            raise DomainValidationError(
                "記録日時は作成日時以降の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        if self.corporation.updated_at < self.revisions[-1].recorded_at:
            raise DomainValidationError(
                "更新日時は最新履歴の記録日時以降である必要があります。",
                details={"field": "updated_at"},
            )
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.revisions, self.revisions[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        status_changes = [rev for rev in self.revisions if rev.kind.is_status_change]
        if len(status_changes) > 1:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": status_changes[0].status.value,
                    "target_status": status_changes[1].status.value,
                },
            )
        if first.status.is_terminal and status_changes:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": first.status.value,
                    "target_status": status_changes[0].status.value,
                },
            )
        for rev in self.revisions:
            self.corporation.validate_revision(rev)
        if (
            not self.status.allows_usage_activation
            and self.corporation.usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": self.corporation.usage_status.value,
                },
            )

    @property
    def status(self) -> CorporationStatus:
        """現在の存続状態を返す。"""
        status_change = next(
            (rev for rev in reversed(self.revisions) if rev.kind.is_status_change),
            None,
        )
        return status_change.status if status_change is not None else self.revisions[0].status

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> CorporationSnapshot | None:
        """指定された効力日・記録時点の法人状態を返す。"""
        return project_corporation_at(self.corporation, self.revisions, as_of, recorded_as_of)

    def history_snapshots(self) -> tuple[CorporationSnapshot, ...]:
        """記録順に各改訂を返す。"""
        return tuple(snapshot_for_revision(self.corporation, record) for record in self.revisions)


def project_current_corporation(
    corporation: Corporation, revisions: tuple[CorporationRevision, ...], today: date
) -> CorporationSnapshot:
    """現在の基本情報と存続・利用状態を合わせて返す。"""
    base = project_corporation_at(corporation, revisions, today)
    if base is None:
        base = snapshot_for_revision(corporation, revisions[-1])
    return replace(
        base,
        status=corporation.status,
        usage_status=corporation.usage_status,
        updated_at=corporation.updated_at,
    )


def snapshot_for_revision(
    corporation: Corporation,
    rev: CorporationRevision,
    *,
    period: EffectiveDateRange | None = None,
) -> CorporationSnapshot:
    """一件の改訂を履歴表示に変換する。"""
    return CorporationSnapshot(
        corporation_id=corporation.id,
        corporation_key=corporation.corporation_key,
        category=corporation.category,
        name=rev.name,
        representative_name=rev.representative_name,
        corporate_number=rev.corporate_number,
        address=rev.address,
        status=rev.status,
        usage_status=rev.usage_status,
        period=period or rev.period,
        created_at=corporation.created_at,
        updated_at=rev.recorded_at,
        recorded_at=rev.recorded_at,
        source_recorded_at=rev.recorded_at,
        kind=rev.kind,
        surviving_corporation_id=rev.surviving_corporation_id,
    )


def project_corporation_at(
    corporation: Corporation,
    revisions: tuple[CorporationRevision, ...],
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> CorporationSnapshot | None:
    """業務上の指定日と記録の締切日時で状態を復元する。"""
    cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
    recorded = (
        tuple(r for r in revisions if r.recorded_at.value.astimezone(UTC) <= cutoff)
        if cutoff is not None
        else revisions
    )
    status_change = next(
        (r for r in reversed(recorded) if r.kind.is_status_change),
        None,
    )
    profiles = tuple(r for r in recorded if not r.kind.is_status_change)
    for index in range(len(profiles) - 1, -1, -1):
        selected = profiles[index]
        if selected.period.contains(as_of):
            return _project(corporation, selected, profiles[index + 1 :], status_change, as_of)
    return None


def _project(
    corporation: Corporation,
    selected: CorporationRevision,
    later_profiles: tuple[CorporationRevision, ...],
    status_change: CorporationRevision | None,
    day: date,
) -> CorporationSnapshot:
    start = selected.period.valid_from
    end = selected.period.valid_to
    for record in later_profiles:
        other = record.period
        if other.valid_from > day:
            end = other.valid_from if end is None else min(end, other.valid_from)
        elif other.valid_to is not None and other.valid_to <= day:
            start = max(start, other.valid_to)

    if status_change is not None:
        transition = status_change.period.valid_from
        if transition <= day:
            merged_time = max(selected.recorded_at, status_change.recorded_at)
            return CorporationSnapshot(
                corporation_id=corporation.id,
                corporation_key=corporation.corporation_key,
                category=corporation.category,
                name=selected.name,
                representative_name=selected.representative_name,
                corporate_number=selected.corporate_number,
                address=selected.address,
                status=status_change.status,
                usage_status=status_change.usage_status,
                period=EffectiveDateRange(max(start, transition), end),
                created_at=corporation.created_at,
                updated_at=merged_time,
                recorded_at=merged_time,
                source_recorded_at=status_change.recorded_at,
                kind=status_change.kind,
                surviving_corporation_id=status_change.surviving_corporation_id,
            )
        end = transition if end is None else min(end, transition)

    return snapshot_for_revision(corporation, selected, period=EffectiveDateRange(start, end))


@dataclass(frozen=True, slots=True)
class CorporateRelationValidationRule:
    """法人間関係の種別ごとに適用する不変条件ルール。"""

    reject_reverse_duplicate: bool
    single_parent_per_target: bool
    forbid_cycles: bool
