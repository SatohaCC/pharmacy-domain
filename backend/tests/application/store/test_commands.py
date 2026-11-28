"""店舗アプリケーションサービス（StoreCommandService）の単体テスト。"""

from datetime import UTC, date, datetime
from types import TracebackType

import pytest

from app.application.foundation.errors import (
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.store.commands import StoreCommandService
from app.application.store.contracts import (
    RegisterStoreInput,
    TransferStoreOperatorInput,
)
from app.domain.store import (
    PharmacyStore,
    StoreHistory,
    StoreHistoryRecord,
    StoreId,
    StoreOperatorAssignment,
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
        self.stores: dict[str, PharmacyStore] = {}
        self.histories: dict[str, list[StoreHistoryRecord]] = {}

    def add(self, store: PharmacyStore, initial_record: StoreHistoryRecord) -> None:
        self.stores[store.id.value] = store
        self.histories[store.id.value] = [initial_record]

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        return self.stores.get(store_id.value)

    def get_history(self, store_id: StoreId) -> StoreHistory | None:
        records = self.histories.get(store_id.value)
        return StoreHistory(tuple(records)) if records is not None else None

    def save(self, store: PharmacyStore, new_record: StoreHistoryRecord) -> None:
        self.stores[store.id.value] = store
        self.histories[store.id.value].append(new_record)

    def replace_history(self, store_id: StoreId, history: StoreHistory) -> None:
        self.histories[store_id.value] = list(history.records)


class _FakeOperatorRepo:
    def __init__(self) -> None:
        self.items: dict[str, StoreOperatorAssignment] = {}

    def add(self, assignment: StoreOperatorAssignment) -> None:
        self.items[assignment.id.value] = assignment

    def update(self, assignment: StoreOperatorAssignment) -> None:
        self.items[assignment.id.value] = assignment

    def list_by_store(self, store_id: StoreId) -> tuple[StoreOperatorAssignment, ...]:
        return tuple(
            sorted(
                (i for i in self.items.values() if i.store_id == store_id),
                key=lambda x: (x.period.valid_from, x.recorded_at),
            )
        )

    def find_active_on(self, store_id: StoreId, as_of: date) -> StoreOperatorAssignment | None:
        matching = [i for i in self.list_by_store(store_id) if i.period.contains(as_of)]
        return matching[-1] if matching else None


class _FakeUoW:
    def __init__(
        self,
        stores: _FakeStoreRepo,
        operators: _FakeOperatorRepo,
        corp_lookup: _FakeCorpLookup,
    ) -> None:
        self.stores = stores
        self.operators = operators
        self.corporation_lookup = corp_lookup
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


def _build_service(
    corp_statuses: dict[str, str],
) -> tuple[StoreCommandService, _FakeOperatorRepo]:
    stores = _FakeStoreRepo()
    operators = _FakeOperatorRepo()
    lookup = _FakeCorpLookup(corp_statuses)
    service = StoreCommandService(
        uow_factory=lambda: _FakeUoW(stores, operators, lookup),
        clock=_FakeClock(),
        id_generator=_FakeIdGenerator(),
    )
    return service, operators


def test_register_store_checks_corp_status_by_initial_business_status() -> None:
    service, _ = _build_service({"corp-active": "active", "corp-dissolved": "dissolved"})

    with pytest.raises(ApplicationNotFoundError):
        service.register_store(
            RegisterStoreInput(name="未登録法人店舗", operator_corporation_id="missing")
        )

    with pytest.raises(ApplicationValidationError):
        service.register_store(
            RegisterStoreInput(
                name="解散法人の新規店舗",
                operator_corporation_id="corp-dissolved",
                business_status="preparing",
            )
        )

    imported = service.register_store(
        RegisterStoreInput(
            name="過去取込閉店店舗",
            operator_corporation_id="corp-dissolved",
            business_status="closed",
            system_input_status="read_only",
            effective_from=date(2025, 4, 1),
        )
    )
    assert imported.business_status == "closed"
    assert imported.current_operator_corporation_id == "corp-dissolved"


def test_transfer_operator_requires_active_target_corporation() -> None:
    service, operators = _build_service(
        {"corp-a": "active", "corp-b": "active", "corp-merged": "merged_out"}
    )
    created = service.register_store(
        RegisterStoreInput(
            name="さくら薬局",
            operator_corporation_id="corp-a",
            business_status="open",
            effective_from=date(2026, 10, 1),
        )
    )

    with pytest.raises(ApplicationValidationError):
        service.transfer_operator(
            created.id,
            TransferStoreOperatorInput(
                operator_corporation_id="corp-merged",
                effective_date=date(2026, 11, 1),
            ),
        )

    transferred = service.transfer_operator(
        created.id,
        TransferStoreOperatorInput(
            operator_corporation_id="corp-b",
            effective_date=date(2026, 11, 1),
            evidence="事業譲渡",
            recorded_by="vendor-1",
        ),
    )
    assert transferred.operator_corporation_id == "corp-b"
    assert transferred.valid_from == date(2026, 11, 1)
    all_assignments = operators.list_by_store(StoreId(created.id))
    assert len(all_assignments) == 2
    assert all_assignments[0].period.valid_to == date(2026, 11, 1)
