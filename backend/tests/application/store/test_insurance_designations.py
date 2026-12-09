"""保険薬局指定のコード切替が証明書確認まで保存されないことを検証する。"""

from datetime import UTC, date, datetime
from types import TracebackType

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationValidationError
from app.application.store.contracts import CorporationStoreBrandItem
from app.application.store.insurance_designation_ports import (
    AuditedDesignation,
    StoreOperationalSnapshotData,
)
from app.application.store.insurance_designation_service import InsuranceDesignationService
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore
from app.domain.store.history import InsuranceDesignation, StoreBrandAssignment, StoreHistory
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import InsurancePharmacyCode, StoreName
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreChangeKind,
    StoreRegistered,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreUpdateEvent,
)

_NOW = datetime(2026, 2, 10, tzinfo=UTC)


class _Clock:
    def now(self) -> datetime:
        return _NOW


class _IdGenerator:
    def new_id(self) -> str:
        return "generated-id"


class _FakeStoreRepo:
    def __init__(self, stores: dict[StoreId, PharmacyStore]) -> None:
        self._stores = stores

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


class _FakeCorpLookup:
    def get_status(self, corporation_id: str) -> str | None:
        return "active"


class _FakeBrandCatalogRepo:
    def get(self, brand_id: str) -> CorporationStoreBrandItem | None:
        return None

    def add(self, brand: CorporationStoreBrandItem) -> None:
        raise NotImplementedError

    def link(self, assignment_id: str, brand_id: str) -> None:
        raise NotImplementedError

    def linked_brand_id(self, assignment_id: str) -> str | None:
        return None


class _FakeBrandAssignmentRepo:
    def add(self, assignment: StoreBrandAssignment) -> None:
        raise NotImplementedError

    def get(self, store_id: StoreId, assignment_id: str) -> StoreBrandAssignment | None:
        return None

    def list_by_store(self, store_id: StoreId) -> tuple[StoreBrandAssignment, ...]:
        return ()

    def save(self, assignment: StoreBrandAssignment) -> None:
        raise NotImplementedError


class _FakeInsuranceDesignationRepo:
    def __init__(self, initial: tuple[AuditedDesignation, ...] = ()) -> None:
        self.items: list[AuditedDesignation] = list(initial)
        self.appended: list[AuditedDesignation] = []

    def get(self, designation_id: str) -> AuditedDesignation | None:
        for item in self.items:
            if item[0].id == designation_id:
                return item
        return None

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedDesignation, ...]:
        return tuple(item for item in self.items if item[0].store_id == store_id)

    def append(self, item: InsuranceDesignation, audit: AuditMetadata) -> None:
        self.items.append((item, audit))
        self.appended.append((item, audit))


class _FakeInsuranceDesignationUoW:
    def __init__(
        self,
        stores: _FakeStoreRepo,
        designations: _FakeInsuranceDesignationRepo,
    ) -> None:
        self.stores = stores
        self.designations = designations
        self.corporation_lookup = _FakeCorpLookup()
        self.brand_catalog = _FakeBrandCatalogRepo()
        self.brands = _FakeBrandAssignmentRepo()
        self.committed = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        pass

    def set_audit(self, audit: AuditMetadata) -> None:
        pass

    def __enter__(self) -> _FakeInsuranceDesignationUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        pass


class _FakeInsuranceDesignationQueryGateway:
    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedDesignation, ...] | None:
        return ()

    def get_snapshot(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> StoreOperationalSnapshotData | None:
        return None


def test_failed_activation_leaves_all_designation_revisions_intact() -> None:
    store_id = StoreId("store-1")
    store = PharmacyStore(
        id=store_id,
        name=StoreName("テスト薬局"),
        corporation_id=CorporationId("corporation-1"),
        business_status=StoreBusinessStatus.OPEN,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=AwareDatetime(_NOW),
        updated_at=AwareDatetime(_NOW),
    )
    target = InsuranceDesignation(
        id="new",
        store_id=store_id,
        corporation_id=CorporationId("corporation-1"),
        code=InsurancePharmacyCode("01", "4", "0123456"),
        designated_on=date(2026, 1, 1),
        period=EffectiveDateRange(date(2026, 2, 1)),
        recorded_at=AwareDatetime(_NOW),
    )
    designations = _FakeInsuranceDesignationRepo(initial=((target, AuditMetadata()),))
    uow = _FakeInsuranceDesignationUoW(
        stores=_FakeStoreRepo({store_id: store}), designations=designations
    )
    service = InsuranceDesignationService(
        lambda: uow, _FakeInsuranceDesignationQueryGateway(), _Clock(), _IdGenerator()
    )

    with pytest.raises(ApplicationValidationError, match="電子証明書"):
        service.activate_insurance_designation(
            "store-1", "new", evidence=None, recorded_by="vendor-1"
        )

    assert designations.appended == []
    assert uow.committed is False
