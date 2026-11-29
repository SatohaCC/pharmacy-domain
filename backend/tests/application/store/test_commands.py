"""店舗アプリケーションサービス（StoreCommandService）の単体テスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime
from types import TracebackType
from unittest.mock import Mock

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import (
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.store.commands import StoreCommandService
from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    RegisterStoreInput,
    RenameStoreInput,
    TransferStoreCorporationInput,
)
from app.application.store.ports import CorporationStoreBrandRepository
from app.domain.store import PharmacyStore, StoreId
from app.domain.store.history import StoreHistory
from app.domain.store.repositories import StoreBrandAssignmentRepository
from app.domain.store.value_objects import (
    StoreChangeEvent,
    StoreChangeKind,
    StoreRegistered,
    StoreSnapshot,
    StoreUpdateEvent,
)


class _FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 11, 29, 1, 0, tzinfo=UTC)


class _FakeIdGenerator:
    def __init__(self) -> None:
        self._seq = 0

    def new_id(self) -> str:
        self._seq += 1
        return f"id-{self._seq}"


class _FakeCorpLookup:
    def __init__(self, statuses: dict[str, str]) -> None:
        self._statuses = statuses

    def get_status(self, corporation_id: str) -> str | None:
        return self._statuses.get(corporation_id)


class _FakeStoreRepo:
    def __init__(self) -> None:
        self.events: dict[StoreId, tuple[StoreChangeEvent, ...]] = {}
        self.stores: dict[StoreId, PharmacyStore] = {}

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        self.events[store_id] = (event,)
        snapshot = self.history(store_id).snapshot_at(event.effective_date)
        assert snapshot is not None
        self.stores[store_id] = self._to_store(snapshot)
        return snapshot

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        return self.stores.get(store_id)

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        snapshot = self.history(store_id).snapshot_at(as_of)
        return self._to_store(snapshot) if snapshot else None

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        return max(
            event.effective_date
            for event in self.events[store_id]
            if event.kind in (StoreChangeKind.REGISTRATION, kind)
        )

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        self.events[store_id] = (*self.events[store_id], event)
        snapshot = self.history(store_id).snapshot_at(as_of_today)
        assert snapshot is not None
        snapshot = replace(snapshot, updated_at=event.recorded_at)
        self.stores[store_id] = self._to_store(snapshot)
        return snapshot

    def history(self, store_id: StoreId) -> StoreHistory:
        return StoreHistory(id=store_id, events=self.events[store_id])

    @staticmethod
    def _to_store(snapshot: StoreSnapshot) -> PharmacyStore:
        return PharmacyStore(
            id=snapshot.store_id,
            name=snapshot.name,
            corporation_id=snapshot.corporation_id,
            business_status=snapshot.business_status,
            system_input_status=snapshot.system_input_status,
            created_at=snapshot.created_at,
            updated_at=snapshot.updated_at,
        )


class _FakeUoW:
    def __init__(
        self,
        stores: _FakeStoreRepo,
        corp_lookup: _FakeCorpLookup,
    ) -> None:
        self.stores = stores
        self.corporation_lookup = corp_lookup
        self.brand_catalog = Mock(spec=CorporationStoreBrandRepository)
        self.brands = Mock(spec=StoreBrandAssignmentRepository)
        self.committed = False

    def __enter__(self) -> _FakeUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        pass

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        pass

    def set_audit(self, audit: AuditMetadata) -> None:
        _ = audit


def _build_service(
    corp_statuses: dict[str, str],
) -> tuple[StoreCommandService, _FakeStoreRepo]:
    stores = _FakeStoreRepo()
    lookup = _FakeCorpLookup(corp_statuses)
    service = StoreCommandService(
        uow_factory=lambda: _FakeUoW(stores, lookup),
        clock=_FakeClock(),
        id_generator=_FakeIdGenerator(),
    )
    return service, stores


def test_register_store_checks_corp_status_by_initial_business_status() -> None:
    service, _ = _build_service({"corp-active": "active", "corp-dissolved": "dissolved"})

    with pytest.raises(ApplicationNotFoundError):
        service.register_store(RegisterStoreInput(name="未登録法人店舗", corporation_id="missing"))

    with pytest.raises(ApplicationValidationError):
        service.register_store(
            RegisterStoreInput(
                name="解散法人の新規店舗",
                corporation_id="corp-dissolved",
                business_status="preparing",
            )
        )

    imported = service.register_store(
        RegisterStoreInput(
            name="過去取込閉店店舗",
            corporation_id="corp-dissolved",
            business_status="closed",
            system_input_status="read_only",
            effective_from=date(2025, 4, 1),
        )
    )
    assert imported.business_status == "closed"
    assert imported.corporation_id == "corp-dissolved"


def test_transfer_corporation_requires_active_target_corporation() -> None:
    service, stores = _build_service(
        {"corp-a": "active", "corp-b": "active", "corp-merged": "merged_out"}
    )
    created = service.register_store(
        RegisterStoreInput(
            name="さくら薬局",
            corporation_id="corp-a",
            business_status="open",
            effective_from=date(2026, 10, 1),
        )
    )

    with pytest.raises(ApplicationValidationError):
        service.transfer_corporation(
            created.id,
            TransferStoreCorporationInput(
                corporation_id="corp-merged",
                effective_date=date(2026, 11, 1),
            ),
        )

    transferred = service.transfer_corporation(
        created.id,
        TransferStoreCorporationInput(
            corporation_id="corp-b",
            effective_date=date(2026, 11, 1),
            evidence="事業譲渡",
            recorded_by="vendor-1",
        ),
    )
    assert transferred.corporation_id == "corp-b"
    periods = stores.history(StoreId(created.id)).corporation_periods()
    assert len(periods) == 2
    assert periods[0].period.valid_to == date(2026, 11, 1)
    assert periods[1].corporation_id.value == "corp-b"


def test_backdated_rename_does_not_overwrite_latest_name_or_allow_before_registration() -> None:
    service, stores = _build_service({"corp-a": "active"})
    created = service.register_store(
        RegisterStoreInput(
            name="初期名",
            corporation_id="corp-a",
            business_status="preparing",
            effective_from=date(2026, 1, 1),
        )
    )
    service.change_business_status(
        created.id,
        ChangeStoreBusinessStatusInput(business_status="open", effective_date=date(2026, 3, 1)),
    )
    service.rename_store(
        created.id,
        RenameStoreInput(name="三月改称名", effective_date=date(2026, 3, 10)),
    )

    with pytest.raises(ApplicationValidationError):
        service.rename_store(
            created.id,
            RenameStoreInput(name="登録前変更", effective_date=date(2025, 12, 31)),
        )

    with pytest.raises(ApplicationValidationError):
        service.change_business_status(
            created.id,
            ChangeStoreBusinessStatusInput(
                business_status="suspended", effective_date=date(2026, 2, 1)
            ),
        )

    current_after_backdated = service.rename_store(
        created.id,
        RenameStoreInput(name="二月改称名", effective_date=date(2026, 2, 1)),
    )
    assert current_after_backdated.name == "三月改称名"
    assert current_after_backdated.business_status == "open"
    feb_15 = stores.history(StoreId(created.id)).snapshot_at(date(2026, 2, 15))
    assert feb_15 is not None
    assert feb_15.name.value == "二月改称名"
    assert feb_15.business_status.value == "preparing"
