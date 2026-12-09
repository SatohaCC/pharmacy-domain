"""店舗運用情報の時刻・監査・保存に関するユースケースのテスト。"""

from datetime import UTC, date, datetime, timedelta
from types import TracebackType

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationNotFoundError, ApplicationValidationError
from app.application.store.contracts import StoreContactData
from app.application.store.operation_commands import StoreOperationCommandService
from app.application.store.operation_ports import AuditedStoreOperation
from app.application.store.operation_queries import StoreOperationQueryService
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PharmacyStore
from app.domain.store.history import StoreHistory, StoreOperationRevision
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreName
from app.domain.store.value_objects import (
    OpeningInterval,
    StoreBusinessStatus,
    StoreChangeKind,
    StoreContact,
    StoreRegistered,
    StoreSchedule,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreUpdateEvent,
    WeeklyOpeningHours,
)

_NOW = datetime(2026, 5, 31, 17, tzinfo=UTC)
_MONDAY = date(2026, 6, 1)


class _Clock:
    def now(self) -> datetime:
        return _NOW


def _make_store(store_id: StoreId) -> PharmacyStore:
    return PharmacyStore(
        id=store_id,
        name=StoreName("テスト薬局"),
        corporation_id=CorporationId("corp-1"),
        business_status=StoreBusinessStatus.OPEN,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=AwareDatetime(_NOW),
        updated_at=AwareDatetime(_NOW),
    )


class _FakeStoreRepo:
    def __init__(self, *, store: PharmacyStore | None, active_from: date | None = None) -> None:
        self._store = store
        self._active_from = active_from

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        raise NotImplementedError

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        if self._store is None or self._store.id != store_id:
            return None
        return self._store

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        store = self.get(store_id)
        if store is None:
            return None
        if self._active_from is not None and as_of < self._active_from:
            return None
        return store

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        raise NotImplementedError

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        raise NotImplementedError

    def history(self, store_id: StoreId) -> StoreHistory:
        raise NotImplementedError


class _FakeStoreOperationRepo:
    def __init__(self, initial: list[tuple[StoreId, AuditedStoreOperation]] | None = None) -> None:
        self.records: list[tuple[StoreId, AuditedStoreOperation]] = list(initial or [])

    def latest_recorded_at(self, store_id: StoreId) -> AwareDatetime | None:
        times = [op[0].recorded_at for sid, op in self.records if sid == store_id]
        return max(times, key=lambda item: item.value) if times else None

    def add(self, store_id: StoreId, operation: AuditedStoreOperation) -> None:
        self.records.append((store_id, operation))


class _FakeStoreOperationUoW:
    def __init__(self, stores: _FakeStoreRepo, operations: _FakeStoreOperationRepo) -> None:
        self.stores = stores
        self.operations = operations
        self.committed = False

    def commit(self) -> None:
        self.committed = True

    def __enter__(self) -> _FakeStoreOperationUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        pass


class _FakeStoreOperationQueryGateway:
    def __init__(self, records: dict[StoreId, tuple[AuditedStoreOperation, ...]]) -> None:
        self._records = records

    def get_effective(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedStoreOperation, ...] | None:
        items = self._records.get(store_id)
        if items is None:
            return None
        filtered = [
            item
            for item in items
            if item[0].valid_from <= as_of
            and (recorded_as_of is None or item[0].recorded_at.value <= recorded_as_of.value)
        ]
        if not filtered:
            return ()
        # 同一データ種別は最新の valid_from / recorded_at を有効改訂として返す
        latest = max(filtered, key=lambda item: (item[0].valid_from, item[0].recorded_at.value))
        return (latest,)


def test_record_defaults_to_local_date_and_appends_after_previous_revision() -> None:
    store_id = StoreId("store-1")
    previous_revision = (
        StoreOperationRevision(
            date(2026, 5, 1),
            AwareDatetime(_NOW + timedelta(seconds=1)),
            StoreContact(phone="03-0000-0000"),
        ),
        AuditMetadata(recorded_by="vendor-0"),
    )
    operations = _FakeStoreOperationRepo(initial=[(store_id, previous_revision)])
    uow = _FakeStoreOperationUoW(
        stores=_FakeStoreRepo(store=_make_store(store_id), active_from=_MONDAY),
        operations=operations,
    )
    service = StoreOperationCommandService(lambda: uow, _Clock())
    expected_time = _NOW + timedelta(seconds=1, microseconds=1)

    result = service.record_operation(
        "store-1",
        StoreContactData(phone=" 03-1234-5678 "),
        valid_from=None,
        evidence=" 掲示物と照合 ",
        recorded_by="vendor-1",
    )

    assert result.valid_from == _MONDAY
    assert result.recorded_at == expected_time
    assert uow.committed is True
    assert operations.records[-1] == (
        store_id,
        (
            StoreOperationRevision(
                _MONDAY, AwareDatetime(expected_time), StoreContact(phone="03-1234-5678")
            ),
            AuditMetadata(evidence="掲示物と照合", recorded_by="vendor-1"),
        ),
    )


@pytest.mark.parametrize(
    ("store_exists", "error"),
    [(True, ApplicationValidationError), (False, ApplicationNotFoundError)],
)
def test_record_refuses_unregistered_effective_date_without_writing(
    store_exists: bool, error: type[Exception]
) -> None:
    store_id = StoreId("store-1")
    operations = _FakeStoreOperationRepo()
    uow = _FakeStoreOperationUoW(
        stores=_FakeStoreRepo(
            store=_make_store(store_id) if store_exists else None,
            active_from=date(2026, 1, 1),
        ),
        operations=operations,
    )
    service = StoreOperationCommandService(lambda: uow, _Clock())

    with pytest.raises(error):
        service.record_operation(
            "store-1",
            StoreContactData(),
            valid_from=date(2025, 1, 1),
            evidence=None,
            recorded_by="vendor-1",
        )

    assert operations.records == []
    assert uow.committed is False


def test_classification_queries_by_japan_date_and_preserves_recorded_cutoff() -> None:
    store_id = StoreId("store-1")
    open_schedule = StoreSchedule(
        weekly=(WeeklyOpeningHours(1, (OpeningInterval("02:00", "03:00"),)),)
    )
    later_closed_schedule = StoreSchedule(weekly=())
    recorded_as_of = _NOW + timedelta(seconds=2)
    gateway = _FakeStoreOperationQueryGateway(
        {
            store_id: (
                # 日本日付 _MONDAY から有効かつ recorded_as_of 以前の改訂
                (
                    StoreOperationRevision(_MONDAY, AwareDatetime(_NOW), open_schedule),
                    AuditMetadata(),
                ),
                # recorded_as_of より後の改訂（カットオフで除外されるべき）
                (
                    StoreOperationRevision(
                        _MONDAY,
                        AwareDatetime(_NOW + timedelta(seconds=5)),
                        later_closed_schedule,
                    ),
                    AuditMetadata(),
                ),
            )
        }
    )
    service = StoreOperationQueryService(gateway, _Clock())

    result = service.classify_hours_at("store-1", at=_NOW, recorded_as_of=recorded_as_of)

    assert result is not None
    assert result.on == _MONDAY
    assert result.status == "within_business_hours"
