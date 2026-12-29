"""常勤換算の単位と端数処理。"""

from decimal import Decimal

import pytest

from app.domain.staff.value_objects import FteRoundingMode, FteRule


@pytest.mark.parametrize(
    ("rounding", "expected"),
    [("down", "0.62"), ("half_up", "0.63"), ("up", "0.63")],
)
def test_full_time_equivalent_rounding(rounding: FteRoundingMode, expected: str) -> None:
    rule = FteRule(Decimal("4"), 2, rounding)
    assert str(rule.calculate(9_000_000_000)) == expected


def test_full_time_equivalent_just_below_a_half_does_not_round_up() -> None:
    rule = FteRule(Decimal("4"), 2, "half_up")
    assert str(rule.calculate(8_999_999_999)) == "0.62"
    assert str(rule.calculate(0)) == "0.00"
