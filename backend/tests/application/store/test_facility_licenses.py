"""店舗行政許可サービスの書き込み境界と免許判定のテスト。"""

from datetime import UTC, date, datetime
from types import TracebackType

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationNotFoundError
from app.application.store.contracts import RegisterFacilityLicenseInput
from app.application.store.facility_license_ports import AuditedFacilityLicense
from app.application.store.facility_license_service import FacilityLicenseService
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PharmacyStore
from app.domain.store.history import FacilityLicense, StoreHistory
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    StoreChangeKind,
    StoreRegistered,
    StoreSnapshot,
    StoreUpdateEvent,
)

_DAY = date(2026, 1, 1)


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


class _IdGenerator:
    def __init__(self) -> None:
        self._seq = 0

    def new_id(self) -> str:
        self._seq += 1
        return f"license-{self._seq}"


class _FakeStoreRepo:
    def __init__(self, stores: dict[StoreId, PharmacyStore] | None = None) -> None:
        self._stores = dict(stores or {})

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        raise NotImplementedError

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        return self._stores.get(store_id)

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        return self._stores.get(store_id)

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        raise NotImplementedError

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        raise NotImplementedError

    def history(self, store_id: StoreId) -> StoreHistory:
        raise NotImplementedError


class _FakeFacilityLicenseRepo:
    def __init__(self) -> None:
        self.appended: list[AuditedFacilityLicense] = []

    def list_current(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedFacilityLicense, ...]:
        return tuple(item for item in self.appended if item[0].store_id == store_id)

    def append(self, license: FacilityLicense, audit: AuditMetadata) -> None:
        self.appended.append((license, audit))


class _FakeFacilityLicenseUoW:
    def __init__(self, stores: _FakeStoreRepo, licenses: _FakeFacilityLicenseRepo) -> None:
        self.stores = stores
        self.licenses = licenses
        self.committed = False

    def commit(self) -> None:
        self.committed = True

    def __enter__(self) -> _FakeFacilityLicenseUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        pass


class _FakeFacilityLicenseQueryGateway:
    def __init__(
        self, records: dict[StoreId, tuple[AuditedFacilityLicense, ...]] | None = None
    ) -> None:
        self._records = dict(records or {})

    def list_for_store(
        self,
        store_id: StoreId,
        *,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedFacilityLicense, ...] | None:
        return self._records.get(store_id, ())


def test_registration_rejects_missing_store_without_appending_license() -> None:
    licenses = _FakeFacilityLicenseRepo()
    uow = _FakeFacilityLicenseUoW(stores=_FakeStoreRepo(), licenses=licenses)
    service = FacilityLicenseService(
        lambda: uow, _FakeFacilityLicenseQueryGateway(), _Clock(), _IdGenerator()
    )
    data = RegisterFacilityLicenseInput(
        "store_sales", "名義人", "許可権者", "123", _DAY, None, None, False, None, None, "vendor-1"
    )

    with pytest.raises(ApplicationNotFoundError):
        service.register_facility_license("store-1", data)

    assert licenses.appended == []
    assert uow.committed is False


def test_no_registered_license_fails_closed() -> None:
    uow = _FakeFacilityLicenseUoW(stores=_FakeStoreRepo(), licenses=_FakeFacilityLicenseRepo())
    gateway = _FakeFacilityLicenseQueryGateway({StoreId("store-1"): ()})
    service = FacilityLicenseService(lambda: uow, gateway, _Clock(), _IdGenerator())

    result = service.check_narcotics_retail_license("store-1", as_of=_DAY, recorded_as_of=None)

    assert not result.allowed
    assert result.license_number is None
