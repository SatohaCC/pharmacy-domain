"""物理拠点（StoreLocation）と屋号（StoreBrandAssignment）のドメイン単体テスト。"""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    StoreBrandAssignment,
    StoreLocation,
    validate_store_brand_no_overlap,
    validate_store_location_no_overlap,
)
from app.domain.store.exceptions import (
    OverlappingStoreBrandPeriodError,
    OverlappingStoreLocationPeriodError,
)
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId, StoreLocationId
from app.domain.store.primitives import (
    Latitude,
    Longitude,
    StoreAddress,
    StoreBrandName,
    StoreBuildingSection,
)
from app.domain.store.value_objects import GeoCoordinates, StoreLocationCompliance

_T0 = AwareDatetime(datetime(2026, 1, 10, 9, 0, tzinfo=UTC))
_T1 = AwareDatetime(_T0.value + timedelta(minutes=1))


def test_store_location_primitives_reject_invalid_values() -> None:
    with pytest.raises(DomainValidationError):
        StoreAddress.parse("   ")
    with pytest.raises(DomainValidationError):
        StoreAddress("東京都\n千代田区")
    with pytest.raises(DomainValidationError):
        StoreBuildingSection("1F\x00区画")
    with pytest.raises(DomainValidationError):
        StoreBrandName("薬局" * 61)
    with pytest.raises(DomainValidationError):
        Latitude.parse(90.1)
    with pytest.raises(DomainValidationError):
        Longitude.parse(-180.1)
    with pytest.raises(DomainValidationError):
        Latitude.parse(float("nan"))
    with pytest.raises(DomainValidationError):
        Latitude.parse(True)  # type: ignore[arg-type]


def test_geo_coordinates_and_compliance_validate_pairs_and_booleans() -> None:
    assert GeoCoordinates.from_optional(None, None) is None
    with pytest.raises(DomainValidationError, match="両方"):
        GeoCoordinates.from_optional(35.68, None)
    with pytest.raises(DomainValidationError, match="両方"):
        GeoCoordinates.from_optional(None, 139.76)

    coords = GeoCoordinates.from_optional(35.6812, 139.7671)
    assert coords is not None
    assert coords.latitude.value == 35.6812
    assert coords.longitude.value == 139.7671

    with pytest.raises(DomainValidationError):
        StoreLocationCompliance(has_privacy_counter="yes")  # type: ignore[arg-type]


def test_store_location_close_at_update_and_no_overlap() -> None:
    loc1 = StoreLocation(
        id=StoreLocationId("loc-1"),
        store_id=StoreId("store-1"),
        address=StoreAddress("東京都千代田区1-1"),
        section=StoreBuildingSection("1F"),
        coordinates=GeoCoordinates.from_optional(35.68, 139.76),
        compliance=StoreLocationCompliance(has_privacy_counter=True),
        period=EffectiveDateRange(date(2026, 1, 1)),
        recorded_at=_T0,
    )
    with pytest.raises(DomainValidationError, match="記録日時"):
        loc1.close_at(date(2026, 4, 1), recorded_at=_T0)

    closed = loc1.close_at(date(2026, 4, 1), recorded_at=_T1)
    assert closed.period == EffectiveDateRange(date(2026, 1, 1), date(2026, 4, 1))

    # 境界隣接 [2026-01-01, 2026-04-01) と [2026-04-01, None) は重複しない。
    loc2 = StoreLocation(
        id=StoreLocationId("loc-2"),
        store_id=StoreId("store-1"),
        address=StoreAddress("東京都中央区2-2"),
        section=None,
        coordinates=None,
        compliance=StoreLocationCompliance(is_smoke_free_premises=True),
        period=EffectiveDateRange(date(2026, 4, 1)),
        recorded_at=_T1,
    )
    validate_store_location_no_overlap(loc2, (closed,))

    overlapping = StoreLocation(
        id=StoreLocationId("loc-3"),
        store_id=StoreId("store-1"),
        address=StoreAddress("東京都港区3-3"),
        section=None,
        coordinates=None,
        compliance=StoreLocationCompliance(),
        period=EffectiveDateRange(date(2026, 3, 15)),
        recorded_at=_T1,
    )
    with pytest.raises(OverlappingStoreLocationPeriodError):
        validate_store_location_no_overlap(overlapping, (closed,))


def test_store_brand_assignment_end_and_no_overlap() -> None:
    brand1 = StoreBrandAssignment(
        id=StoreBrandAssignmentId("brand-1"),
        store_id=StoreId("store-1"),
        brand_name=StoreBrandName("さくら薬局"),
        period=EffectiveDateRange(date(2026, 1, 1)),
        recorded_at=_T0,
    )
    ended = brand1.end(end_date=date(2026, 5, 1), recorded_at=_T1)
    assert ended.period == EffectiveDateRange(date(2026, 1, 1), date(2026, 5, 1))

    brand2 = StoreBrandAssignment(
        id=StoreBrandAssignmentId("brand-2"),
        store_id=StoreId("store-1"),
        brand_name=StoreBrandName("ひまわり薬局"),
        period=EffectiveDateRange(date(2026, 5, 1)),
        recorded_at=_T1,
    )
    validate_store_brand_no_overlap(brand2, (ended,))

    overlapping = StoreBrandAssignment(
        id=StoreBrandAssignmentId("brand-3"),
        store_id=StoreId("store-1"),
        brand_name=StoreBrandName("重複薬局"),
        period=EffectiveDateRange(date(2026, 4, 1)),
        recorded_at=_T1,
    )
    with pytest.raises(OverlappingStoreBrandPeriodError):
        validate_store_brand_no_overlap(overlapping, (ended,))
