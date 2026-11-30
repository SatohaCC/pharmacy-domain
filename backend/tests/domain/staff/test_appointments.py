"""店舗の管理薬剤師就任の重複判定。"""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.appointments import DeclarationState, StaffAppointment
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId


def test_only_another_store_in_an_overlapping_period_conflicts() -> None:
    initial = StaffAppointment(
        "appointment",
        StaffId("staff"),
        StoreId("store-a"),
        EffectiveDateRange(date(2025, 1, 1), date(2025, 6, 1)),
        EffectiveDateRange(date(2025, 1, 1)),
        Decimal("32.5"),
        DeclarationState.UNREPORTED,
        AwareDatetime(datetime(2025, 1, 1, tzinfo=UTC)),
    )
    another = replace(initial, store_id=StoreId("store-b"))
    adjacent = replace(another, period=EffectiveDateRange(date(2025, 6, 1)))

    assert initial.conflicts_with(another)
    assert not initial.conflicts_with(adjacent)
    assert not initial.conflicts_with(replace(another, staff_id=StaffId("other")))
    assert not initial.conflicts_with(replace(initial, id="same-location"))
