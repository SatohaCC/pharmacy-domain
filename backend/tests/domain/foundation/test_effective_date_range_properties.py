"""EffectiveDateRange の半開区間不変条件を検証するプロパティベーステスト。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.value_objects import EffectiveDateRange

_MIN_DATE = date(2000, 1, 1)
_MAX_DATE = date(2050, 12, 31)
_DATES = st.dates(min_value=_MIN_DATE, max_value=_MAX_DATE)


@st.composite
def _valid_ranges(draw: st.DrawFn) -> EffectiveDateRange:
    valid_from = draw(_DATES)
    has_end = draw(st.booleans())
    if not has_end:
        return EffectiveDateRange(valid_from=valid_from, valid_to=None)
    assume(valid_from < _MAX_DATE)
    valid_to = draw(st.dates(min_value=valid_from + timedelta(days=1), max_value=_MAX_DATE))
    return EffectiveDateRange(valid_from=valid_from, valid_to=valid_to)


@given(period=_valid_ranges())
def test_contains_obeys_half_open_boundaries(period: EffectiveDateRange) -> None:
    """[valid_from, valid_to) の半開区間境界が常に成り立つこと。"""
    assert period.contains(period.valid_from) is True
    assert period.contains(period.valid_from - timedelta(days=1)) is False
    if period.valid_to is not None:
        assert period.contains(period.valid_to) is False
        assert period.contains(period.valid_to - timedelta(days=1)) is True
        assert period.is_open_ended is False
    else:
        assert period.is_open_ended is True


@given(left=_valid_ranges(), right=_valid_ranges())
def test_overlaps_is_symmetric_and_matches_witness_date(
    left: EffectiveDateRange, right: EffectiveDateRange
) -> None:
    """overlaps は対称かつ反射的であり、共通基準日の存在と同値であること。"""
    assert left.overlaps(left) is True
    assert left.overlaps(right) == right.overlaps(left)

    witness = max(left.valid_from, right.valid_from)
    has_common_day = left.contains(witness) and right.contains(witness)
    assert left.overlaps(right) == has_common_day


@given(
    start=st.dates(min_value=_MIN_DATE, max_value=_MAX_DATE - timedelta(days=2)),
    first_span=st.integers(min_value=1, max_value=3650),
    second_span=st.integers(min_value=1, max_value=3650),
)
def test_adjacent_ranges_do_not_overlap(start: date, first_span: int, second_span: int) -> None:
    """境界が隣接する 2 つの半開区間 [d1, d2) と [d2, d3) は重複しないこと。"""
    boundary = start + timedelta(days=first_span)
    end = boundary + timedelta(days=second_span)
    first = EffectiveDateRange(valid_from=start, valid_to=boundary)
    second = EffectiveDateRange(valid_from=boundary, valid_to=end)

    assert first.overlaps(second) is False
    assert second.overlaps(first) is False


@given(period=_valid_ranges(), delta=st.integers(min_value=1, max_value=3650))
def test_close_at_shrinks_range_within_original_bounds(
    period: EffectiveDateRange, delta: int
) -> None:
    """close_at で終了した区間は元区間の部分集合であり、終了日以降を含まないこと。"""
    candidate_end = period.valid_from + timedelta(days=delta)
    if period.valid_to is not None and candidate_end > period.valid_to:
        with pytest.raises(DomainValidationError):
            period.close_at(candidate_end)
        return

    closed = period.close_at(candidate_end)
    assert closed.valid_from == period.valid_from
    assert closed.valid_to == candidate_end
    assert closed.contains(candidate_end) is False
    assert closed.contains(candidate_end - timedelta(days=1)) is True
    assert period.contains(candidate_end - timedelta(days=1)) is True


@given(first=_DATES, second=_DATES)
def test_parse_roundtrip_and_invalid_order_rejection(first: date, second: date) -> None:
    """ISO 文字列からの parse は生成と一致し、valid_from >= valid_to は拒否されること。"""
    if first >= second:
        with pytest.raises(DomainValidationError):
            EffectiveDateRange.parse(first.isoformat(), second.isoformat())
        return

    parsed = EffectiveDateRange.parse(first.isoformat(), second.isoformat())
    assert parsed == EffectiveDateRange(valid_from=first, valid_to=second)
