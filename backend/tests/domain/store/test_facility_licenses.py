"""許可世代と麻薬小売業免許番号ガードのドメインテスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    FacilityLicense,
)
from app.domain.store.identifiers import FacilityLicenseId, StoreId
from app.domain.store.services import (
    narcotics_retail_number,
    validate_license_period,
)
from app.domain.store.value_objects import (
    FacilityLicenseKind,
)

_STORE = StoreId("store-1")
_START = date(2026, 1, 1)
_EXPIRY = date(2026, 12, 31)
_RECORDED = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))


def _license() -> FacilityLicense:
    return FacilityLicense(
        FacilityLicenseId("license-1"),
        _STORE,
        FacilityLicenseKind.NARCOTICS_RETAIL,
        "株式会社ひかり",
        "東京都知事",
        "許可123",
        EffectiveDateRange(_START),
        _EXPIRY,
        True,
        _RECORDED,
    )


def test_number_is_available_only_for_confirmed_license_within_effective_period() -> None:
    base = _license()

    assert narcotics_retail_number(_STORE, _START, ()) is None
    assert narcotics_retail_number(_STORE, _START, (replace(base, confirmed=False),)) is None
    assert narcotics_retail_number(StoreId("store-2"), _START, (base,)) is None
    assert narcotics_retail_number(_STORE, date(2025, 12, 31), (base,)) is None
    assert narcotics_retail_number(_STORE, _EXPIRY, (base,)) == base.number
    assert narcotics_retail_number(_STORE, date(2027, 1, 1), (base,)) is None
    with pytest.raises(DomainValidationError, match="有効期限が必要"):
        replace(base, expires_on=None)


def test_supersession_ends_old_period_and_disallows_overlapping_generations() -> None:
    old = _license()
    switch = date(2026, 7, 1)
    successor = replace(
        old,
        id=FacilityLicenseId("license-2"),
        period=EffectiveDateRange(switch),
        predecessor_id=old.id,
        number="許可456",
    )

    with pytest.raises(DomainConflictError, match="重複"):
        validate_license_period(successor, (old,))
    closed = old.supersede_with(successor)
    validate_license_period(successor, (closed,))

    assert closed.period.valid_to == switch
    assert narcotics_retail_number(_STORE, date(2026, 6, 30), (closed, successor)) == old.number
    assert narcotics_retail_number(_STORE, switch, (closed, successor)) == successor.number


def test_new_generation_closes_the_application_period_even_after_document_expiry() -> None:
    old = _license()
    switch = date(2027, 2, 1)
    successor = replace(
        old,
        id=FacilityLicenseId("license-2"),
        period=EffectiveDateRange(switch),
        expires_on=date(2027, 12, 31),
        predecessor_id=old.id,
    )

    closed = old.supersede_with(successor)

    assert closed.period.valid_to == switch
    assert closed.expires_on == _EXPIRY
    assert not closed.is_valid_on(date(2027, 1, 1))
