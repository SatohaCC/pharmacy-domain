"""法人コンテキストの Value Object。"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationEvidence,
    CorporationName,
    RepresentativeName,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange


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
    evidence: CorporationEvidence | None = None
    surviving_corporation_id: CorporationId | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class CorporationSnapshot:
    """指定日・指定記録時点または現在時点における法人の投影スナップショット。"""

    corporation_id: CorporationId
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
    kind: CorporationChangeKind
    evidence: CorporationEvidence | None = None
    surviving_corporation_id: CorporationId | None = None
    recorded_by: str | None = None


class CorporateRelationType(StrEnum):
    """法人間関係の種別。親子関係の方向は親から子。"""

    PARENT_CHILD = "parent_child"
    AFFILIATE = "affiliate"
    FC_VC = "fc_vc"


@dataclass(frozen=True, slots=True)
class CorporateRelationRevision:
    """関係の適用期間・根拠を、システム記録日時ごとに保持する。"""

    period: EffectiveDateRange
    evidence: CorporationEvidence
    recorded_at: AwareDatetime
    recorded_by: str | None = None
