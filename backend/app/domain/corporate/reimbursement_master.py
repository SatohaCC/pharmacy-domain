"""算定用マスタの配信と店舗別適用確認（CORP-E05）のドメインモデル。

算定用マスタ配信版（種別・対象地域・適用日・バージョン識別子）と店舗別適用記録
（適用予定・適用済み・配信失敗と失敗理由）の不変条件と状態遷移を所有する。
`02-reference` のマスタ本体スキーマとは切り離し、配信・適用追跡だけを責務境界とする。
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from enum import StrEnum

from app.domain.corporate.exceptions import InvalidStoreMasterApplicationTransitionError
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.identifiers import EntityId
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.store.identifiers import StoreId

__all__ = [
    "MasterFailureReason",
    "MasterRegion",
    "MasterVersion",
    "ReimbursementMasterKind",
    "ReimbursementMasterRollout",
    "ReimbursementMasterRolloutId",
    "StoreMasterApplication",
    "StoreMasterApplicationId",
    "StoreMasterApplicationStatus",
    "validate_rollout_not_duplicated",
]

_MAX_VERSION_LENGTH = 64
_MAX_REGION_LENGTH = 100
_MAX_FAILURE_REASON_LENGTH = 500
_MAX_SOURCE_REFERENCE_LENGTH = 500
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


def _validate_bounded_text(value: str, *, max_length: int, field_name: str, label: str) -> None:
    if _CONTROL_CHAR_PATTERN.search(value):
        raise DomainValidationError(
            f"{label}に制御文字は使用できません。",
            details={"field": field_name},
        )
    if len(value) > max_length:
        raise DomainValidationError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field_name, "max_length": max_length},
        )


@dataclass(frozen=True, slots=True)
class ReimbursementMasterRolloutId(EntityId):
    """算定用マスタ配信版を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class StoreMasterApplicationId(EntityId):
    """店舗別適用記録を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class MasterVersion(NonEmptyString):
    """算定用マスタ配信版のバージョン識別子（種別・地域ごとに一意）を表す Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_VERSION_LENGTH,
            field_name="version",
            label="バージョン識別子",
        )
        if any(ch.isspace() for ch in self.value):
            raise DomainValidationError(
                "バージョン識別子に空白は使用できません。",
                details={"field": "version"},
            )


@dataclass(frozen=True, slots=True)
class MasterRegion(NonEmptyString):
    """算定用マスタ配信の対象地域（都道府県名・地域コード等）を表す Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_REGION_LENGTH,
            field_name="region",
            label="対象地域",
        )


@dataclass(frozen=True, slots=True)
class MasterFailureReason(NonEmptyString):
    """店舗への配信・適用が失敗した理由を表す Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_FAILURE_REASON_LENGTH,
            field_name="failure_reason",
            label="失敗理由",
        )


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


@dataclass(frozen=True, slots=True)
class ReimbursementMasterRollout:
    """算定用マスタ配信版。種別・対象地域・適用日・バージョンで固定する配信単位。"""

    id: ReimbursementMasterRolloutId
    kind: ReimbursementMasterKind
    version: MasterVersion
    region: MasterRegion
    effective_date: date
    recorded_at: AwareDatetime
    source_reference: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ReimbursementMasterKind):
            raise DomainValidationError(
                "算定用マスタの種別を指定してください。", details={"field": "kind"}
            )
        if not isinstance(self.effective_date, date) or isinstance(self.effective_date, datetime):
            raise DomainValidationError(
                "適用日は日付で指定してください。", details={"field": "effective_date"}
            )
        if self.source_reference is not None:
            value = self.source_reference.strip()
            if not value:
                raise DomainValidationError(
                    "配信元資料は空白のみにできません。",
                    details={"field": "source_reference"},
                )
            _validate_bounded_text(
                value,
                max_length=_MAX_SOURCE_REFERENCE_LENGTH,
                field_name="source_reference",
                label="配信元資料",
            )
            object.__setattr__(self, "source_reference", value)

    def is_effective_on(self, as_of: date) -> bool:
        """対象日が適用日以降かを返す。適用日前は「適用予定」として保持する。"""
        return as_of >= self.effective_date

    def has_same_version_key_as(self, other: ReimbursementMasterRollout) -> bool:
        """種別・対象地域・バージョン識別子が同じ配信版かを返す。"""
        return (
            self.kind is other.kind
            and self.region.value == other.region.value
            and self.version.value == other.version.value
        )


def validate_rollout_not_duplicated(
    candidate: ReimbursementMasterRollout,
    existing: Iterable[ReimbursementMasterRollout],
) -> None:
    """種別・対象地域・バージョンが同じ配信版が既に存在する場合は拒否する。"""
    if any(candidate.has_same_version_key_as(item) for item in existing):
        raise DomainConflictError(
            "同じ種別・対象地域・バージョン識別子の算定用マスタ配信版が既に存在します。",
            code="DUPLICATE_REIMBURSEMENT_MASTER_ROLLOUT",
            details={
                "kind": candidate.kind.value,
                "region": candidate.region.value,
                "version": candidate.version.value,
            },
        )


def _ensure_recorded_not_before(previous: AwareDatetime, current: AwareDatetime) -> None:
    if current.value.astimezone(UTC) < previous.value.astimezone(UTC):
        raise DomainValidationError(
            "記録日時は直前の記録より前にできません。",
            details={"field": "recorded_at"},
        )


@dataclass(frozen=True, slots=True)
class StoreMasterApplication:
    """配信版と店舗の組ごとの店舗別適用記録。

    適用予定（pending）から適用済み（applied）または配信失敗（failed）へ進み、
    配信失敗だけを再配信（pending）へ戻せる。失敗時は失敗理由が必須で、
    適用済みは失敗理由を持たない。
    """

    id: StoreMasterApplicationId
    rollout_id: ReimbursementMasterRolloutId
    store_id: StoreId
    corporation_id: CorporationId
    status: StoreMasterApplicationStatus
    recorded_at: AwareDatetime
    failure_reason: MasterFailureReason | None = None
    applied_at: AwareDatetime | None = None

    @classmethod
    def create_pending(
        cls,
        *,
        id: StoreMasterApplicationId,
        rollout_id: ReimbursementMasterRolloutId,
        store_id: StoreId,
        corporation_id: CorporationId,
        recorded_at: AwareDatetime,
    ) -> StoreMasterApplication:
        """適用予定の店舗別適用記録を作成する。"""
        return cls(
            id=id,
            rollout_id=rollout_id,
            store_id=store_id,
            corporation_id=corporation_id,
            status=StoreMasterApplicationStatus.PENDING,
            recorded_at=recorded_at,
        )

    def __post_init__(self) -> None:
        if self.status is StoreMasterApplicationStatus.FAILED:
            if self.failure_reason is None:
                raise DomainValidationError(
                    "配信失敗には失敗理由が必要です。",
                    details={"field": "failure_reason"},
                )
            if self.applied_at is not None:
                raise DomainValidationError(
                    "配信失敗の適用記録に適用日時は設定できません。",
                    details={"field": "applied_at"},
                )
        elif self.status is StoreMasterApplicationStatus.APPLIED:
            if self.applied_at is None:
                raise DomainValidationError(
                    "適用済みには適用日時が必要です。",
                    details={"field": "applied_at"},
                )
            if self.applied_at.value.astimezone(UTC) > self.recorded_at.value.astimezone(UTC):
                raise DomainValidationError(
                    "適用日時は記録日時より未来にできません。",
                    details={"field": "applied_at"},
                )
            if self.failure_reason is not None:
                raise DomainValidationError(
                    "適用済みの適用記録に失敗理由は設定できません。",
                    details={"field": "failure_reason"},
                )
        elif self.status is StoreMasterApplicationStatus.PENDING:
            if self.failure_reason is not None or self.applied_at is not None:
                raise DomainValidationError(
                    "適用予定の適用記録に失敗理由・適用日時は設定できません。",
                    details={"field": "status"},
                )
        else:
            raise DomainValidationError(
                "未知の店舗別適用状態です。", details={"status": str(self.status)}
            )

    def mark_applied(
        self, *, applied_at: AwareDatetime, recorded_at: AwareDatetime
    ) -> StoreMasterApplication:
        """適用予定の記録を適用済みへ進める。配信失敗からの直接適用は再配信を経る。"""
        if self.status is not StoreMasterApplicationStatus.PENDING:
            raise InvalidStoreMasterApplicationTransitionError(
                "適用済みにできるのは適用予定の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.APPLIED,
            applied_at=applied_at,
            failure_reason=None,
            recorded_at=recorded_at,
        )

    def mark_failed(
        self, *, failure_reason: MasterFailureReason, recorded_at: AwareDatetime
    ) -> StoreMasterApplication:
        """適用予定の記録を配信失敗へ進める。失敗理由は必須である。"""
        if self.status is not StoreMasterApplicationStatus.PENDING:
            raise InvalidStoreMasterApplicationTransitionError(
                "配信失敗にできるのは適用予定の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.FAILED,
            failure_reason=failure_reason,
            applied_at=None,
            recorded_at=recorded_at,
        )

    def retry(self, *, recorded_at: AwareDatetime) -> StoreMasterApplication:
        """配信失敗の記録だけを再配信として適用予定へ戻す。失敗理由は消える。"""
        if self.status is not StoreMasterApplicationStatus.FAILED:
            raise InvalidStoreMasterApplicationTransitionError(
                "再配信できるのは配信失敗の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.PENDING,
            failure_reason=None,
            applied_at=None,
            recorded_at=recorded_at,
        )
