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
    StoreOperatorAssignmentRevision,
    plan_operator_transfer,
    validate_operator_assignment,
)


def _ts(hour: int, minute: int = 0) -> AwareDatetime:
    return AwareDatetime(datetime(2026, 11, 29, hour, minute, tzinfo=UTC))


def _assignment(
    *,
    aid: str,
    corp_id: str,
    valid_from: date,
    valid_to: date | None = None,
    recorded_at: AwareDatetime | None = None,
    evidence: str | None = None,
) -> StoreOperatorAssignment:
    return StoreOperatorAssignment(
        id=StoreOperatorAssignmentId(aid),
        store_id=StoreId("store-1"),
        operator_corporation_id=OperatorCorporationId(corp_id),
        revisions=(
            StoreOperatorAssignmentRevision(
                period=EffectiveDateRange(valid_from, valid_to),
                evidence=StoreEvidence(evidence) if evidence is not None else None,
                recorded_at=recorded_at or _ts(9),
                recorded_by="vendor-1",
            ),
        ),
    )


def test_plan_operator_transfer_appends_revision_and_preserves_bitemporal_cutoff() -> None:
    current = _assignment(
        aid="op-1",
        corp_id="corp-a",
        valid_from=date(2026, 10, 1),
        recorded_at=_ts(9),
        evidence="開設",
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

    assert len(closed.revisions) == 2
    assert closed.period == EffectiveDateRange(date(2026, 10, 1), date(2026, 11, 1))
    assert created.period == EffectiveDateRange(date(2026, 11, 1), None)
    assert not closed.period.overlaps(created.period)
    assert closed.period.contains(date(2026, 10, 31))
    assert not closed.period.contains(date(2026, 11, 1))
    assert created.period.contains(date(2026, 11, 1))

    before_transfer_record = closed.revision_at(_ts(9, 30))
    assert before_transfer_record is not None
    assert before_transfer_record.period == EffectiveDateRange(date(2026, 10, 1), None)
    assert created.revision_at(_ts(9, 30)) is None


def test_plan_operator_transfer_rejects_same_corporation_and_non_later_date() -> None:
    current = _assignment(aid="op-1", corp_id="corp-a", valid_from=date(2026, 11, 1))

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
    existing = _assignment(
        aid="op-1",
        corp_id="corp-a",
        valid_from=date(2026, 10, 1),
        valid_to=date(2026, 11, 15),
    )
    overlapping = _assignment(
        aid="op-2",
        corp_id="corp-b",
        valid_from=date(2026, 11, 1),
        recorded_at=_ts(10),
    )

    with pytest.raises(OverlappingStoreOperatorError):
        validate_operator_assignment([existing], overlapping)
