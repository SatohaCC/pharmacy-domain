"""店舗集約ルート（PharmacyStore / Primitive / ValueObject / 不変条件）の単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    PharmacyStore,
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreChangeKind,
    StoreCorporationChanged,
    StoreId,
    StoreRegistered,
    StoreRenamed,
    StoreSystemInputStatus,
)
from app.domain.store.primitives import StoreName
from app.domain.store.value_objects import StoreHistory

_CORP_A = CorporationId("corp-a")
_CORP_B = CorporationId("corp-b")


def _ts(hour: int, minute: int = 0) -> AwareDatetime:
    return AwareDatetime(datetime(2026, 11, 29, hour, minute, tzinfo=UTC))


def test_store_primitives_and_corporation_id_validate_invariants() -> None:
    assert StoreName.parse("  さくら薬局 本店  ") == StoreName("さくら薬局 本店")
    assert CorporationId.parse("  corp-1  ") == CorporationId("corp-1")

    with pytest.raises(DomainValidationError):
        StoreName.parse("   ")
    with pytest.raises(DomainValidationError):
        StoreName("薬局\n本店")
    with pytest.raises(DomainValidationError):
        StoreName("あ" * 121)
    with pytest.raises(DomainValidationError):
        CorporationId.parse("a" * 129)


def _store(
    status: StoreBusinessStatus,
    system_status: StoreSystemInputStatus = StoreSystemInputStatus.ENABLED,
) -> PharmacyStore:
    return PharmacyStore(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        corporation_id=_CORP_A,
        business_status=status,
        system_input_status=system_status,
        created_at=_ts(9),
        updated_at=_ts(9),
    )


@pytest.mark.parametrize(
    ("initial_status", "allowed"),
    [
        (StoreBusinessStatus.PREPARING, True),
        (StoreBusinessStatus.OPEN, True),
        (StoreBusinessStatus.CLOSED, True),
        (StoreBusinessStatus.PREPARATION_CANCELLED, False),
        (StoreBusinessStatus.SUSPENDED, False),
    ],
)
def test_store_register_allows_only_initial_statuses(
    initial_status: StoreBusinessStatus, allowed: bool
) -> None:
    store = _store(initial_status)
    if allowed:
        event = store.register(effective_from=date(2026, 11, 1))
        assert event.business_status == initial_status
        assert event.corporation_id == _CORP_A
        assert event.name == store.name
    else:
        with pytest.raises(InvalidStoreTransitionError):
            store.register(effective_from=date(2026, 11, 1))


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (StoreBusinessStatus.PREPARING, StoreBusinessStatus.OPEN),
        (StoreBusinessStatus.PREPARING, StoreBusinessStatus.PREPARATION_CANCELLED),
        (StoreBusinessStatus.OPEN, StoreBusinessStatus.SUSPENDED),
        (StoreBusinessStatus.SUSPENDED, StoreBusinessStatus.OPEN),
        (StoreBusinessStatus.OPEN, StoreBusinessStatus.CLOSED),
        (StoreBusinessStatus.SUSPENDED, StoreBusinessStatus.CLOSED),
        (StoreBusinessStatus.CLOSED, StoreBusinessStatus.OPEN),
        (StoreBusinessStatus.CLOSED, StoreBusinessStatus.PREPARING),
    ],
)
def test_store_business_status_allows_all_eight_valid_transitions(
    from_status: StoreBusinessStatus, to_status: StoreBusinessStatus
) -> None:
    store = _store(from_status)

    event = store.change_business_status(
        to_status,
        effective_date=date(2026, 11, 3),
        recorded_at=_ts(10),
        latest_status_date=date(2026, 11, 1),
    )

    assert event.business_status == to_status
    assert event.effective_date == date(2026, 11, 3)


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (StoreBusinessStatus.PREPARING, StoreBusinessStatus.SUSPENDED),
        (StoreBusinessStatus.PREPARING, StoreBusinessStatus.CLOSED),
        (StoreBusinessStatus.OPEN, StoreBusinessStatus.PREPARING),
        (StoreBusinessStatus.CLOSED, StoreBusinessStatus.PREPARATION_CANCELLED),
    ],
)
def test_store_business_status_rejects_invalid_transitions(
    from_status: StoreBusinessStatus, to_status: StoreBusinessStatus
) -> None:
    store = _store(from_status)

    with pytest.raises(InvalidStoreTransitionError):
        store.change_business_status(
            to_status,
            effective_date=date(2026, 11, 2),
            recorded_at=_ts(10),
            latest_status_date=date(2026, 11, 1),
        )


def test_store_system_input_status_is_independent_of_business_status() -> None:
    store = _store(StoreBusinessStatus.CLOSED, StoreSystemInputStatus.READ_ONLY)

    event = store.change_system_input_status(
        StoreSystemInputStatus.ENABLED,
        effective_date=date(2026, 11, 2),
        recorded_at=_ts(10),
    )

    assert event.system_input_status == StoreSystemInputStatus.ENABLED
    assert store.business_status == StoreBusinessStatus.CLOSED
    with pytest.raises(InvalidStoreTransitionError):
        store.change_system_input_status(
            StoreSystemInputStatus.READ_ONLY,
            effective_date=date(2026, 11, 3),
            recorded_at=_ts(11),
        )


def test_store_history_tracks_bitemporal_snapshots_corporation_transfer_and_renames() -> None:
    initial = _store(StoreBusinessStatus.PREPARING)
    registered = initial.register(effective_from=date(2026, 1, 1))
    opened = initial.change_business_status(
        StoreBusinessStatus.OPEN,
        effective_date=date(2026, 3, 1),
        recorded_at=_ts(10),
        latest_status_date=registered.effective_date,
    )
    renamed = initial.rename(
        StoreName("二月改称名"),
        effective_date=date(2026, 2, 1),
        recorded_at=_ts(11),
    )
    transferred = initial.transfer_corporation(
        _CORP_B,
        effective_date=date(2026, 4, 1),
        recorded_at=_ts(12),
        latest_transfer_date=registered.effective_date,
    )
    store = StoreHistory(id=initial.id, events=(registered, opened, renamed, transferred))

    jan_15 = store.snapshot_at(date(2026, 1, 15))
    feb_15 = store.snapshot_at(date(2026, 2, 15))
    mar_15 = store.snapshot_at(date(2026, 3, 15))
    apr_15 = store.snapshot_at(date(2026, 4, 15))
    mar_15_before_feb_rename = store.snapshot_at(date(2026, 3, 15), recorded_as_of=_ts(10, 30))
    apr_15_before_transfer = store.snapshot_at(date(2026, 4, 15), recorded_as_of=_ts(11, 30))

    assert jan_15 is not None and jan_15.name == initial.name
    assert feb_15 is not None
    assert feb_15.name == StoreName("二月改称名")
    assert feb_15.business_status == StoreBusinessStatus.PREPARING
    assert feb_15.corporation_id == _CORP_A
    assert feb_15.kind == StoreChangeKind.NAME_CHANGE
    assert mar_15 is not None
    assert mar_15.name == StoreName("二月改称名")
    assert mar_15.business_status == StoreBusinessStatus.OPEN
    assert mar_15.corporation_id == _CORP_A
    assert apr_15 is not None
    assert apr_15.corporation_id == _CORP_B
    assert apr_15.kind == StoreChangeKind.CORPORATION_CHANGE
    assert mar_15_before_feb_rename is not None
    assert mar_15_before_feb_rename.name == initial.name
    assert apr_15_before_transfer is not None
    assert apr_15_before_transfer.corporation_id == _CORP_A
    assert len(store.history_snapshots()) == 4

    all_periods = store.corporation_periods()
    assert len(all_periods) == 2
    assert all_periods[0].corporation_id == _CORP_A
    assert all_periods[0].period == EffectiveDateRange(date(2026, 1, 1), date(2026, 4, 1))
    assert all_periods[1].corporation_id == _CORP_B
    assert all_periods[1].period == EffectiveDateRange(date(2026, 4, 1), None)

    before_transfer_periods = store.corporation_periods(
        as_of=date(2026, 4, 15), recorded_as_of=_ts(11, 30)
    )
    assert len(before_transfer_periods) == 1
    assert before_transfer_periods[0].corporation_id == _CORP_A
    assert before_transfer_periods[0].period == EffectiveDateRange(date(2026, 1, 1), None)


def test_store_history_enforces_event_sequence_invariants() -> None:
    with pytest.raises(DomainValidationError):
        StoreHistory(id=StoreId("store-1"), events=())

    with pytest.raises(DomainValidationError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                StoreRenamed(
                    name=StoreName("不正先頭"), effective_date=date(2026, 1, 1), recorded_at=_ts(9)
                ),
            ),
        )

    reg = StoreRegistered(
        name=StoreName("初期名"),
        corporation_id=_CORP_A,
        business_status=StoreBusinessStatus.OPEN,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_date=date(2026, 2, 1),
        recorded_at=_ts(9),
    )
    with pytest.raises(DomainValidationError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreRenamed(
                    name=StoreName("時刻逆転"),
                    effective_date=date(2026, 2, 2),
                    recorded_at=_ts(9),
                ),
            ),
        )

    with pytest.raises(InvalidStoreUpdateError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreRenamed(
                    name=StoreName("登録前"),
                    effective_date=date(2026, 1, 31),
                    recorded_at=_ts(10),
                ),
            ),
        )

    with pytest.raises(DomainValidationError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreRegistered(
                    name=StoreName("重複登録"),
                    corporation_id=_CORP_A,
                    business_status=StoreBusinessStatus.OPEN,
                    system_input_status=StoreSystemInputStatus.ENABLED,
                    effective_date=date(2026, 2, 2),
                    recorded_at=_ts(10),
                ),
            ),
        )

    with pytest.raises(InvalidStoreTransitionError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreBusinessStatusChanged(
                    business_status=StoreBusinessStatus.SUSPENDED,
                    effective_date=date(2026, 2, 10),
                    recorded_at=_ts(10),
                ),
                StoreBusinessStatusChanged(
                    business_status=StoreBusinessStatus.OPEN,
                    effective_date=date(2026, 2, 5),
                    recorded_at=_ts(11),
                ),
            ),
        )

    # 同一法人への切替および切替日逆行を拒否する。
    with pytest.raises(InvalidStoreUpdateError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreCorporationChanged(
                    corporation_id=_CORP_A,
                    effective_date=date(2026, 2, 10),
                    recorded_at=_ts(10),
                ),
            ),
        )

    with pytest.raises(InvalidStoreUpdateError):
        StoreHistory(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreCorporationChanged(
                    corporation_id=_CORP_B,
                    effective_date=date(2026, 2, 1),
                    recorded_at=_ts(10),
                ),
            ),
        )


@pytest.mark.parametrize("status", [StoreBusinessStatus.PREPARING, StoreBusinessStatus.SUSPENDED])
def test_store_history_rejects_invalid_business_status_transitions(
    status: StoreBusinessStatus,
) -> None:
    reg = StoreRegistered(
        name=StoreName("初期名"),
        corporation_id=_CORP_A,
        business_status=StoreBusinessStatus.PREPARING,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_date=date(2026, 2, 1),
        recorded_at=_ts(9),
    )
    change = StoreBusinessStatusChanged(status, date(2026, 2, 2), _ts(10))

    with pytest.raises(InvalidStoreTransitionError):
        StoreHistory(id=StoreId("store-1"), events=(reg, change))
