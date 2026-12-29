"""配属・所属契約の取消と終了の状態遷移。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import StaffRelation
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffRelationLabel
from app.domain.store.identifiers import StoreId

_RECORDED_AT = AwareDatetime(datetime(2025, 1, 1, tzinfo=UTC))
_LATER = AwareDatetime(datetime(2025, 2, 1, tzinfo=UTC))


def _assignment() -> StaffRelation:
    return StaffRelation(
        "relation-1",
        StaffId("staff-1"),
        StaffRelationLabel("regular"),
        EffectiveDateRange(date(2025, 2, 1), date(2025, 5, 1)),
        _RECORDED_AT,
        StoreId("store-1"),
    )


def test_cancel_preserves_period_and_content() -> None:
    """取消は有効期間と内容を保ち、元の版は変更しない。"""
    # Arrange
    initial = _assignment()

    # Act
    cancelled = initial.cancel(_LATER)

    # Assert
    assert cancelled.cancelled is True
    assert cancelled.period == initial.period
    assert cancelled.category == initial.category
    assert cancelled.store_id == initial.store_id
    assert cancelled.recorded_at == _LATER
    assert initial.cancelled is False


def test_cancelled_relation_rejects_end_and_recancellation() -> None:
    """取消済みは終了も再取消も競合として拒否する。"""
    # Arrange
    cancelled = _assignment().cancel(_LATER)

    # Act / Assert
    with pytest.raises(DomainConflictError):
        cancelled.end(date(2025, 3, 1), _LATER)
    with pytest.raises(DomainConflictError):
        cancelled.cancel(_LATER)


def test_active_relation_can_still_end() -> None:
    """有効な配属は従来どおり終了できる。"""
    # Arrange
    initial = _assignment()

    # Act
    ended = initial.end(date(2025, 3, 1), _LATER)

    # Assert
    assert ended.cancelled is False
    assert ended.period.valid_to == date(2025, 3, 1)
    assert ended.recorded_at == _LATER
