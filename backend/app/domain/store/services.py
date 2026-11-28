"""店舗コンテキストのドメインサービス。"""

from collections.abc import Sequence
from datetime import date

from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import StoreOperatorAssignment
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    OverlappingStoreOperatorError,
)
from app.domain.store.identifiers import (
    OperatorCorporationId,
    StoreOperatorAssignmentId,
)
from app.domain.store.primitives import StoreEvidence
from app.domain.store.value_objects import StoreOperatorAssignmentRevision


def validate_operator_assignment(
    existing: Sequence[StoreOperatorAssignment],
    candidate: StoreOperatorAssignment,
    *,
    ignore_id: StoreOperatorAssignmentId | None = None,
) -> None:
    """同一店舗内で開設者関係の有効期間が重複していないことを検証する。"""
    for assignment in existing:
        if assignment.store_id != candidate.store_id:
            continue
        if ignore_id is not None and assignment.id == ignore_id:
            continue
        if assignment.period.overlaps(candidate.period):
            raise OverlappingStoreOperatorError(
                "同一店舗の開設者関係の有効期間が重複しています。",
                details={
                    "store_id": candidate.store_id.value,
                    "existing_id": assignment.id.value,
                },
            )


def plan_operator_transfer(
    *,
    existing: Sequence[StoreOperatorAssignment],
    current: StoreOperatorAssignment,
    new_assignment_id: StoreOperatorAssignmentId,
    new_operator_corporation_id: OperatorCorporationId,
    effective_date: date,
    evidence: StoreEvidence | None,
    recorded_at: AwareDatetime,
    recorded_by: str | None = None,
) -> tuple[StoreOperatorAssignment, StoreOperatorAssignment]:
    """切替日 D で現在の開設者関係へ終了改訂を追記し、新割当 [D, None) を生成する。"""
    if new_operator_corporation_id == current.operator_corporation_id:
        raise InvalidStoreUpdateError(
            "現在と同じ開設者法人へは切り替えできません。",
            details={"operator_corporation_id": new_operator_corporation_id.value},
        )
    if effective_date <= current.period.valid_from:
        raise InvalidStoreUpdateError(
            "開設者切替日は現在の開設者開始日より後の日付を指定してください。",
            details={"field": "effective_date"},
        )
    closed_current = current.close_at(
        effective_date,
        recorded_at=recorded_at,
        recorded_by=recorded_by,
        evidence=evidence,
    )
    new_assignment = StoreOperatorAssignment(
        id=new_assignment_id,
        store_id=current.store_id,
        operator_corporation_id=new_operator_corporation_id,
        revisions=(
            StoreOperatorAssignmentRevision(
                period=EffectiveDateRange(effective_date, None),
                evidence=evidence,
                recorded_at=recorded_at,
                recorded_by=recorded_by,
            ),
        ),
    )
    remaining = [closed_current if item.id == current.id else item for item in existing]
    validate_operator_assignment(remaining, new_assignment)
    return closed_current, new_assignment
