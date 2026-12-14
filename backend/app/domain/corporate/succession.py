"""事業譲渡・吸収合併・法人成りに伴うデータ承継のドメインモデル。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum
from types import MappingProxyType

from app.domain.auth.identifiers import UserId
from app.domain.corporate.exceptions import (
    DuplicateSuccessionCopyError,
    InvalidSuccessionTransitionError,
    RetroactiveModificationError,
)
from app.domain.corporate.identifiers import CorporationId, DataSuccessionId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.store.identifiers import StoreId

__all__ = [
    "ConsentPolicy",
    "DataSuccession",
    "DuplicateSuccessionCopyError",
    "InvalidSuccessionTransitionError",
    "RetroactiveModificationError",
    "StoreIdContinuity",
    "SuccessionIdempotencyKey",
    "SuccessionKind",
    "SuccessionRecordType",
    "SuccessionScope",
    "SuccessionStatus",
    "guard_no_retroactive_modification",
]

_MAX_IDEMPOTENCY_KEY_LENGTH = 128


@dataclass(frozen=True, slots=True)
class SuccessionIdempotencyKey(NonEmptyString):
    """データ承継の実行を冪等にするキーを表す Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_IDEMPOTENCY_KEY_LENGTH:
            raise DomainValidationError(
                f"冪等キーは {_MAX_IDEMPOTENCY_KEY_LENGTH} 文字以内で指定してください。",
                details={"field": "idempotency_key"},
            )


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
        """承認済み範囲に対象店舗が含まれるかどうかを返す。"""
        return store_id in self.store_ids


def guard_no_retroactive_modification(
    record_date: date,
    migration_date: date,
    confirmed: bool,
) -> None:
    """譲渡前の確定済み実績の遡及修正を拒否する。

    移行日当日（``record_date == migration_date``）の記録は譲渡後の記録として扱うため、
    確定済みであっても変更を許可する。未確定の記録は確定内容ではないため許可する。
    """
    if confirmed and record_date < migration_date:
        raise RetroactiveModificationError(
            details={
                "record_date": record_date.isoformat(),
                "migration_date": migration_date.isoformat(),
            }
        )


@dataclass(frozen=True, slots=True)
class DataSuccession:
    """承継元法人から承継先法人へのデータ承継を記録する集約。

    状態は ``draft`` から ``approved``、``executed`` の順にのみ遷移する。
    実行済みの承継に対して同じ冪等キーで再実行した場合は同一結果を返し、
    異なるキーでの再実行は拒否する。
    """

    id: DataSuccessionId
    kind: SuccessionKind
    source_corporation_id: CorporationId
    target_corporation_id: CorporationId
    migration_date: date
    store_id_continuity: StoreIdContinuity
    scope: SuccessionScope
    status: SuccessionStatus
    idempotency_key: SuccessionIdempotencyKey | None = None
    approved_by: UserId | None = None
    approved_at: AwareDatetime | None = None
    executed_at: AwareDatetime | None = None
    id_mapping: Mapping[StoreId, StoreId] = field(default_factory=lambda: MappingProxyType({}))

    @classmethod
    def initiate(
        cls,
        *,
        id: DataSuccessionId,
        kind: SuccessionKind,
        source_corporation_id: CorporationId,
        target_corporation_id: CorporationId,
        migration_date: date,
        store_id_continuity: StoreIdContinuity,
        scope: SuccessionScope,
    ) -> DataSuccession:
        """承継の下書きを作成する。承認範囲と法人相違を事前に検証する。"""
        if source_corporation_id == target_corporation_id:
            raise DomainValidationError(
                "承継元法人と承継先法人は異なる法人を指定してください。",
                details={"field": "target_corporation_id"},
            )
        if scope.is_empty:
            raise DomainValidationError(
                "承継範囲には対象店舗と対象記録種別を 1 つ以上指定してください。",
                details={"field": "scope"},
            )
        return cls(
            id=id,
            kind=kind,
            source_corporation_id=source_corporation_id,
            target_corporation_id=target_corporation_id,
            migration_date=migration_date,
            store_id_continuity=store_id_continuity,
            scope=scope,
            status=SuccessionStatus.DRAFT,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "id_mapping", MappingProxyType(dict(self.id_mapping)))
        self._validate_status_fields()

    def _validate_status_fields(self) -> None:
        if self.status == SuccessionStatus.DRAFT:
            if (
                self.idempotency_key is not None
                or self.approved_by is not None
                or self.approved_at is not None
                or self.executed_at is not None
            ):
                raise DomainValidationError(
                    "未承認の承継に承認・実行情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == SuccessionStatus.APPROVED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.idempotency_key is not None
                or self.executed_at is not None
            ):
                raise DomainValidationError(
                    "承認済みの承継には承認情報が必要で、実行情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == SuccessionStatus.EXECUTED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.idempotency_key is None
                or self.executed_at is None
            ):
                raise DomainValidationError(
                    "実行済みの承継には承認情報・実行情報・冪等キーがすべて必要です。",
                    details={"status": self.status.value},
                )
        else:
            raise DomainValidationError(
                "未知の承継状態です。",
                details={"status": str(self.status)},
            )

    def _ensure_scope_approvable(self) -> None:
        if self.source_corporation_id == self.target_corporation_id:
            raise DomainValidationError(
                "承継元法人と承継先法人は異なる法人を指定してください。",
                details={"field": "target_corporation_id"},
            )
        if self.scope.is_empty:
            raise DomainValidationError(
                "承継範囲には対象店舗と対象記録種別を 1 つ以上指定してください。",
                details={"field": "scope"},
            )

    def approve(
        self,
        *,
        approved_by: UserId,
        approved_at: AwareDatetime,
    ) -> DataSuccession:
        """未承認の下書き状態の承継を、承認範囲を検証して承認済みにする。"""
        if self.status != SuccessionStatus.DRAFT:
            raise InvalidSuccessionTransitionError(
                "承認できるのは未承認の下書き状態の承継のみです。",
                details={"current_status": self.status.value},
            )
        self._ensure_scope_approvable()
        return replace(
            self,
            status=SuccessionStatus.APPROVED,
            approved_by=approved_by,
            approved_at=approved_at,
        )

    def execute(
        self,
        *,
        idempotency_key: SuccessionIdempotencyKey,
        executed_at: AwareDatetime,
    ) -> DataSuccession:
        """承認済みの承継を実行済みにする。同じ冪等キーの再実行は同一結果を返す。"""
        if self.status == SuccessionStatus.EXECUTED:
            if self.idempotency_key == idempotency_key:
                return self
            raise InvalidSuccessionTransitionError(
                "実行済みの承継は同じ冪等キーでのみ再実行できます。",
                details={"current_status": self.status.value},
            )
        if self.status != SuccessionStatus.APPROVED:
            raise InvalidSuccessionTransitionError(
                "実行できるのは承認済み状態の承継のみです。",
                details={"current_status": self.status.value},
            )
        self._ensure_scope_approvable()
        if self.approved_at is not None and executed_at < self.approved_at:
            raise DomainValidationError(
                "実行日時は承認日時以降の日時である必要があります。",
                details={"field": "executed_at"},
            )
        return replace(
            self,
            status=SuccessionStatus.EXECUTED,
            idempotency_key=idempotency_key,
            executed_at=executed_at,
        )

    def record_store_copy(
        self,
        source_store_id: StoreId,
        target_store_id: StoreId,
    ) -> DataSuccession:
        """店舗単位のコピー結果を記録する。範囲外と重複を拒否する。"""
        if self.status != SuccessionStatus.EXECUTED:
            raise InvalidSuccessionTransitionError(
                "実行済みの承継にのみコピー結果を記録できます。",
                details={"current_status": self.status.value},
            )
        if not self.scope.contains_store(source_store_id):
            raise DuplicateSuccessionCopyError(
                "承認範囲外の店舗はコピーできません。",
                details={"store_id": source_store_id.value},
            )
        if source_store_id in self.id_mapping:
            raise DuplicateSuccessionCopyError(
                "同一店舗の重複コピーは実行できません。",
                details={"store_id": source_store_id.value},
            )
        if target_store_id in self.id_mapping.values():
            raise DuplicateSuccessionCopyError(
                "同一店舗への重複コピーは実行できません。",
                details={"store_id": target_store_id.value},
            )
        if (
            self.store_id_continuity == StoreIdContinuity.CONTINUE_EXISTING
            and source_store_id != target_store_id
        ):
            raise DuplicateSuccessionCopyError(
                "店舗ID継続時は同一IDでのみコピーできます。",
                details={"store_id": source_store_id.value},
            )
        if (
            self.store_id_continuity == StoreIdContinuity.ISSUE_NEW
            and source_store_id == target_store_id
        ):
            raise DuplicateSuccessionCopyError(
                "店舗ID新規発行時は異なるIDを指定してください。",
                details={"store_id": source_store_id.value},
            )
        next_mapping = dict(self.id_mapping)
        next_mapping[source_store_id] = target_store_id
        return replace(self, id_mapping=MappingProxyType(next_mapping))

    @property
    def pending_store_ids(self) -> frozenset[StoreId]:
        """未コピーの承認対象店舗を返す。部分失敗の再開対象を示す。"""
        return frozenset(
            store_id for store_id in self.scope.store_ids if store_id not in self.id_mapping
        )
