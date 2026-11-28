"""店舗と開設者法人の関係履歴（StoreOperatorAssignment）の単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store import (
    InvalidStoreUpdateError,
    OperatorCorporationId,
    OverlappingStoreOperatorError,
    StoreEvidence,
    StoreId,
    StoreOperatorAssignment,
    StoreOperatorAssignmentId,
    plan_operator_transfer,
    validate_operator_assignment,
)


def _ts(hour: int) -> AwareDatetime:
    return AwareDatetime(datetime(2026, 11, 29, hour, 0, tzinfo=UTC))


def test_plan_operator_transfer_connects_half_open_intervals_without_gap() -> None:
    current = StoreOperatorAssignment(
        id=StoreOperatorAssignmentId("op-1"),
        store_id=StoreId("store-1"),
        operator_corporation_id=OperatorCorporationId("corp-a"),
        period=EffectiveDateRange(date(2026, 10, 1), None),
        evidence=StoreEvidence("開設"),
        recorded_at=_ts(9),
        recorded_by="vendor-1",
    )

    closed, created = plan_operator_transfer(
        existing=[current],
        current=current,
        new_assignment_id=StoreOperatorAssignmentId("op-2"),
        new_operator_corporation_id=OperatorCorporationId("corp-b"),
        effective_date=date(2026, 11, 1),
        evidence=StoreEvidence("事業譲渡"),
        recorded_at=_ts(10),
        recorded_by="vendor-1",
    )

    assert closed.period == EffectiveDateRange(date(2026, 10, 1), date(2026, 11, 1))
    assert created.period == EffectiveDateRange(date(2026, 11, 1), None)
    assert not closed.period.overlaps(created.period)
    assert closed.period.contains(date(2026, 10, 31))
    assert not closed.period.contains(date(2026, 11, 1))
    assert created.period.contains(date(2026, 11, 1))


def test_plan_operator_transfer_rejects_same_corporation_and_non_later_date() -> None:
    current = StoreOperatorAssignment(
        id=StoreOperatorAssignmentId("op-1"),
        store_id=StoreId("store-1"),
        operator_corporation_id=OperatorCorporationId("corp-a"),
        period=EffectiveDateRange(date(2026, 11, 1), None),
        evidence=None,
        recorded_at=_ts(9),
    )

    with pytest.raises(InvalidStoreUpdateError):
        plan_operator_transfer(
            existing=[current],
            current=current,
            new_assignment_id=StoreOperatorAssignmentId("op-2"),
            new_operator_corporation_id=OperatorCorporationId("corp-a"),
            effective_date=date(2026, 11, 15),
            evidence=None,
            recorded_at=_ts(10),
        )

    with pytest.raises(InvalidStoreUpdateError):
        plan_operator_transfer(
            existing=[current],
            current=current,
            new_assignment_id=StoreOperatorAssignmentId("op-2"),
            new_operator_corporation_id=OperatorCorporationId("corp-b"),
            effective_date=date(2026, 11, 1),
            evidence=None,
            recorded_at=_ts(10),
        )


def test_validate_operator_assignment_rejects_overlapping_periods_for_same_store() -> None:
    existing = StoreOperatorAssignment(
        id=StoreOperatorAssignmentId("op-1"),
        store_id=StoreId("store-1"),
        operator_corporation_id=OperatorCorporationId("corp-a"),
        period=EffectiveDateRange(date(2026, 10, 1), date(2026, 11, 15)),
        evidence=None,
        recorded_at=_ts(9),
    )
    overlapping = StoreOperatorAssignment(
        id=StoreOperatorAssignmentId("op-2"),
        store_id=StoreId("store-1"),
        operator_corporation_id=OperatorCorporationId("corp-b"),
        period=EffectiveDateRange(date(2026, 11, 1), None),
        evidence=None,
        recorded_at=_ts(10),
    )

    with pytest.raises(OverlappingStoreOperatorError):
        validate_operator_assignment([existing], overlapping)
