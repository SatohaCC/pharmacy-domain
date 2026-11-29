"""物理拠点・屋号管理のアプリケーション単体テスト（Fake UoW）。"""

from datetime import UTC, date, datetime, timedelta
from types import TracebackType
from unittest.mock import Mock

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.store.brand_commands import StoreBrandCommandService
from app.application.store.contracts import (
    EndStoreBrandInput,
    RegisterStoreBrandInput,
    RegisterStoreLocationInput,
    RelocateStoreLocationInput,
    SwitchStoreBrandInput,
    UpdateStoreLocationInput,
)
from app.application.store.location_commands import StoreLocationCommandService
from app.application.store.ports import CorporationStoreBrandRepository
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PharmacyStore, StoreBrandAssignment, StoreLocation
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId, StoreLocationId
from app.domain.store.primitives import StoreName
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreChangeKind,
    StoreRegistered,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreUpdateEvent,
)


class _FixedClock:
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class _SequentialIdGen:
    def __init__(self, prefix: str = "id") -> None:
        self._prefix = prefix
        self._seq = 0

    def new_id(self) -> str:
        self._seq += 1
        return f"{self._prefix}-{self._seq}"


class _FakeStoreRepo:
    def __init__(self, stores: dict[str, tuple[PharmacyStore, date]]) -> None:
        self._stores = stores

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        raise NotImplementedError

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        pair = self._stores.get(store_id.value)
        return pair[0] if pair is not None else None

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        pair = self._stores.get(store_id.value)
        if pair is None or as_of < pair[1]:
            return None
        return pair[0]

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        raise NotImplementedError

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        raise NotImplementedError


class _FakeLocationRepo:
    def __init__(self, items: dict[str, StoreLocation]) -> None:
        self._items = items

    def add(self, location: StoreLocation) -> None:
        self._items[location.id.value] = location

    def get(self, store_id: StoreId, location_id: StoreLocationId) -> StoreLocation | None:
        loc = self._items.get(location_id.value)
        if loc is None or loc.store_id != store_id:
            return None
        return loc

    def list_by_store(self, store_id: StoreId) -> tuple[StoreLocation, ...]:
        return tuple(loc for loc in self._items.values() if loc.store_id == store_id)

    def save(self, location: StoreLocation) -> None:
        self._items[location.id.value] = location


class _FakeBrandRepo:
    def __init__(self, items: dict[str, StoreBrandAssignment]) -> None:
        self._items = items

    def add(self, assignment: StoreBrandAssignment) -> None:
        self._items[assignment.id.value] = assignment

    def get(
        self, store_id: StoreId, assignment_id: StoreBrandAssignmentId
    ) -> StoreBrandAssignment | None:
        item = self._items.get(assignment_id.value)
        if item is None or item.store_id != store_id:
            return None
        return item

    def list_by_store(self, store_id: StoreId) -> tuple[StoreBrandAssignment, ...]:
        return tuple(item for item in self._items.values() if item.store_id == store_id)

    def save(self, assignment: StoreBrandAssignment) -> None:
        self._items[assignment.id.value] = assignment


class _FakeCorporationLookup:
    def get_status(self, corporation_id: str) -> str | None:
        return "active"


class _FakeStoreUow:
    def __init__(
        self,
        stores: dict[str, tuple[PharmacyStore, date]],
        locations: dict[str, StoreLocation],
        brands: dict[str, StoreBrandAssignment],
    ) -> None:
        self.stores = _FakeStoreRepo(stores)
        self.locations = _FakeLocationRepo(locations)
        self.brands = _FakeBrandRepo(brands)
        self.brand_catalog = Mock(spec=CorporationStoreBrandRepository)
        self.corporation_lookup = _FakeCorporationLookup()
        self.committed = False
        self.audit: AuditMetadata | None = None

    def __enter__(self) -> _FakeStoreUow:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        return None

    def set_audit(self, audit: AuditMetadata) -> None:
        self.audit = audit


def _make_store(
    store_id: str = "store-1", start: date = date(2026, 1, 1)
) -> tuple[PharmacyStore, date]:
    now = AwareDatetime(datetime(2026, 1, 1, 9, 0, tzinfo=UTC))
    return (
        PharmacyStore(
            id=StoreId(store_id),
            name=StoreName("テスト薬局"),
            corporation_id=CorporationId("corp-1"),
            business_status=StoreBusinessStatus.OPEN,
            system_input_status=StoreSystemInputStatus.ENABLED,
            created_at=now,
            updated_at=now,
        ),
        start,
    )


def test_location_register_relocate_and_update_with_fixed_clock() -> None:
    now = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)
    stores = {"store-1": _make_store()}
    locations: dict[str, StoreLocation] = {}
    brands: dict[str, StoreBrandAssignment] = {}
    uow_factory = lambda: _FakeStoreUow(stores, locations, brands)  # noqa: E731
    service = StoreLocationCommandService(
        uow_factory=uow_factory,
        clock=_FixedClock(now),
        id_generator=_SequentialIdGen("loc"),
    )

    with pytest.raises(ApplicationNotFoundError):
        service.register_location("missing-store", RegisterStoreLocationInput(address="東京都"))

    first = service.register_location(
        "store-1",
        RegisterStoreLocationInput(
            address="東京都千代田区1-1",
            section="1F",
            latitude=35.68,
            longitude=139.76,
            has_privacy_counter=True,
            valid_from=date(2026, 2, 1),
            evidence="新規開設",
            recorded_by="user-1",
        ),
    )
    assert first.id
    assert first.valid_from == date(2026, 2, 1)
    assert first.valid_to is None

    # 同一期間への重複登録は 409 Conflict
    with pytest.raises(ApplicationConflictError):
        service.register_location(
            "store-1",
            RegisterStoreLocationInput(address="別住所", valid_from=date(2026, 3, 1)),
        )

    # 固定時計でも +1μs で更新でき、section 解除と片側座標拒否が動作する
    with pytest.raises(ApplicationValidationError):
        service.update_location(
            "store-1",
            first.id,
            UpdateStoreLocationInput(provided_fields=frozenset()),
        )
    with pytest.raises(ApplicationValidationError, match="両方"):
        service.update_location(
            "store-1",
            first.id,
            UpdateStoreLocationInput(
                latitude=None,
                provided_fields=frozenset({"latitude"}),
            ),
        )
    updated = service.update_location(
        "store-1",
        first.id,
        UpdateStoreLocationInput(
            section=None,
            is_smoke_free_premises=True,
            provided_fields=frozenset({"section", "is_smoke_free_premises"}),
            evidence="現地確認",
            recorded_by="user-2",
        ),
    )
    assert updated.section is None
    assert updated.is_smoke_free_premises is True
    assert updated.recorded_at == now + timedelta(microseconds=1)

    # 切替日 2026-05-01 で移転
    relocated = service.relocate_location(
        "store-1",
        RelocateStoreLocationInput(
            address="東京都渋谷区2-2",
            effective_date=date(2026, 5, 1),
            is_independent_from_medical_institution=True,
            evidence="移転",
            recorded_by="user-3",
        ),
    )
    assert relocated.id != first.id
    assert relocated.valid_from == date(2026, 5, 1)
    assert locations[first.id].period.valid_to == date(2026, 5, 1)


def test_brand_register_switch_and_end_validation() -> None:
    now = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)
    stores = {"store-1": _make_store()}
    locations: dict[str, StoreLocation] = {}
    brands: dict[str, StoreBrandAssignment] = {}
    uow_factory = lambda: _FakeStoreUow(stores, locations, brands)  # noqa: E731
    service = StoreBrandCommandService(
        uow_factory=uow_factory,
        clock=_FixedClock(now),
        id_generator=_SequentialIdGen("brand"),
    )

    with pytest.raises(ApplicationValidationError, match="切替元"):
        service.switch_brand(
            "store-1",
            SwitchStoreBrandInput(brand_name="新屋号", effective_date=date(2026, 3, 1)),
        )

    first = service.register_brand(
        "store-1",
        RegisterStoreBrandInput(
            brand_name="さくら薬局",
            valid_from=date(2026, 2, 1),
            evidence="初期登録",
            recorded_by="user-1",
        ),
    )
    assert first.id == "brand-1"

    with pytest.raises(ApplicationValidationError, match="同じ屋号"):
        service.switch_brand(
            "store-1",
            SwitchStoreBrandInput(brand_name="さくら薬局", effective_date=date(2026, 4, 1)),
        )

    switched = service.switch_brand(
        "store-1",
        SwitchStoreBrandInput(
            brand_name="あおば薬局",
            effective_date=date(2026, 4, 1),
            evidence="屋号変更",
            recorded_by="user-2",
        ),
    )
    assert switched.id == "brand-2"
    assert brands["brand-1"].period.valid_to == date(2026, 4, 1)

    ended = service.end_brand(
        "store-1",
        "brand-2",
        EndStoreBrandInput(valid_to=date(2026, 5, 15), evidence="屋号終了", recorded_by="user-3"),
    )
    assert ended.valid_to == date(2026, 5, 15)
    assert ended.recorded_at == now + timedelta(microseconds=2)
