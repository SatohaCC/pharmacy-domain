"""店舗集約ルート（PharmacyStore / Primitive / ValueObject / 不変条件）の単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    PharmacyStore,
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreChangeKind,
    StoreEvidence,
    StoreId,
    StoreName,
    StoreRegistered,
    StoreRenamed,
    StoreSystemInputStatus,
)


def _ts(hour: int, minute: int = 0) -> AwareDatetime:
    return AwareDatetime(datetime(2026, 11, 29, hour, minute, tzinfo=UTC))


def test_store_primitives_validate_whitespace_control_chars_and_length() -> None:
    name = StoreName.parse("  さくら薬局 本店  ")
    assert name.value == "さくら薬局 本店"

    with pytest.raises(DomainValidationError):
        StoreName.parse("   ")
    with pytest.raises(DomainValidationError):
        StoreName("薬局\n本店")
    with pytest.raises(DomainValidationError):
        StoreName("あ" * 121)
    with pytest.raises(DomainValidationError):
        StoreEvidence("あ" * 501)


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
    if allowed:
        store = PharmacyStore.register(
            id=StoreId("store-1"),
            name=StoreName("さくら薬局"),
            business_status=initial_status,
            system_input_status=StoreSystemInputStatus.ENABLED,
            effective_from=date(2026, 11, 1),
            recorded_at=_ts(9),
        )
        assert store.current_snapshot(date(2026, 11, 1)).business_status == initial_status
    else:
        with pytest.raises(InvalidStoreTransitionError):
            PharmacyStore.register(
                id=StoreId("store-1"),
                name=StoreName("さくら薬局"),
                business_status=initial_status,
                system_input_status=StoreSystemInputStatus.ENABLED,
                effective_from=date(2026, 11, 1),
                recorded_at=_ts(9),
            )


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
    initial = (
        StoreBusinessStatus.OPEN if from_status == StoreBusinessStatus.SUSPENDED else from_status
    )
    store = PharmacyStore.register(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=initial,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_from=date(2026, 11, 1),
        recorded_at=_ts(9),
    )
    if from_status == StoreBusinessStatus.SUSPENDED:
        store = store.change_business_status(
            StoreBusinessStatus.SUSPENDED,
            effective_date=date(2026, 11, 2),
            recorded_at=_ts(9, 10),
        )

    updated = store.change_business_status(
        to_status, effective_date=date(2026, 11, 3), recorded_at=_ts(10)
    )
    snap = updated.current_snapshot(date(2026, 11, 3))

    assert snap.business_status == to_status
    assert snap.system_input_status == StoreSystemInputStatus.ENABLED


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
    store = PharmacyStore.register(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=from_status,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_from=date(2026, 11, 1),
        recorded_at=_ts(9),
    )

    with pytest.raises(InvalidStoreTransitionError):
        store.change_business_status(
            to_status, effective_date=date(2026, 11, 2), recorded_at=_ts(10)
        )


def test_preparation_cancelled_is_terminal_and_blocks_rename() -> None:
    store = PharmacyStore.register(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=StoreBusinessStatus.PREPARING,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_from=date(2026, 11, 1),
        recorded_at=_ts(9),
    ).change_business_status(
        StoreBusinessStatus.PREPARATION_CANCELLED,
        effective_date=date(2026, 11, 2),
        recorded_at=_ts(10),
    )

    with pytest.raises(InvalidStoreTransitionError):
        store.change_business_status(
            StoreBusinessStatus.PREPARING,
            effective_date=date(2026, 11, 3),
            recorded_at=_ts(11),
        )
    with pytest.raises(InvalidStoreUpdateError):
        store.rename(
            StoreName("新名称"),
            effective_date=date(2026, 11, 3),
            recorded_at=_ts(11),
        )


def test_system_input_status_changes_independently_of_business_status() -> None:
    store = PharmacyStore.register(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=StoreBusinessStatus.CLOSED,
        system_input_status=StoreSystemInputStatus.READ_ONLY,
        effective_from=date(2026, 11, 1),
        recorded_at=_ts(9),
    )

    enabled = store.change_system_input_status(
        StoreSystemInputStatus.ENABLED,
        effective_date=date(2026, 11, 2),
        recorded_at=_ts(10),
    )
    snap = enabled.current_snapshot(date(2026, 11, 2))

    assert snap.business_status == StoreBusinessStatus.CLOSED
    assert snap.system_input_status == StoreSystemInputStatus.ENABLED
    with pytest.raises(InvalidStoreTransitionError):
        enabled.change_system_input_status(
            StoreSystemInputStatus.ENABLED,
            effective_date=date(2026, 11, 3),
            recorded_at=_ts(11),
        )


def test_store_aggregate_tracks_bitemporal_snapshots_and_backdated_renames() -> None:
    store = (
        PharmacyStore.register(
            id=StoreId("store-1"),
            name=StoreName("初期名"),
            business_status=StoreBusinessStatus.PREPARING,
            system_input_status=StoreSystemInputStatus.ENABLED,
            effective_from=date(2026, 1, 1),
            recorded_at=_ts(9),
            evidence=StoreEvidence("新規開設"),
            recorded_by="vendor-1",
        )
        .change_business_status(
            StoreBusinessStatus.OPEN,
            effective_date=date(2026, 3, 1),
            recorded_at=_ts(10),
        )
        .rename(
            StoreName("二月改称名"),
            effective_date=date(2026, 2, 1),
            recorded_at=_ts(11),
            evidence=StoreEvidence("名称変更"),
        )
    )

    jan_15 = store.snapshot_at(date(2026, 1, 15))
    feb_15 = store.snapshot_at(date(2026, 2, 15))
    mar_15 = store.snapshot_at(date(2026, 3, 15))
    mar_15_before_feb_rename = store.snapshot_at(date(2026, 3, 15), recorded_as_of=_ts(10, 30))

    assert jan_15 is not None and jan_15.name.value == "初期名"
    assert feb_15 is not None
    assert feb_15.name.value == "二月改称名"
    assert feb_15.business_status == StoreBusinessStatus.PREPARING
    assert feb_15.kind == StoreChangeKind.NAME_CHANGE
    assert mar_15 is not None
    assert mar_15.name.value == "二月改称名"
    assert mar_15.business_status == StoreBusinessStatus.OPEN
    assert mar_15_before_feb_rename is not None
    assert mar_15_before_feb_rename.name.value == "初期名"
    assert len(store.history_snapshots()) == 3


def test_store_aggregate_post_init_enforces_event_sequence_invariants() -> None:
    with pytest.raises(DomainValidationError):
        PharmacyStore(id=StoreId("store-1"), events=())

    with pytest.raises(DomainValidationError):
        PharmacyStore(
            id=StoreId("store-1"),
            events=(
                StoreRenamed(
                    name=StoreName("不正先頭"), effective_date=date(2026, 1, 1), recorded_at=_ts(9)
                ),
            ),
        )

    reg = StoreRegistered(
        name=StoreName("初期名"),
        business_status=StoreBusinessStatus.OPEN,
        system_input_status=StoreSystemInputStatus.ENABLED,
        effective_date=date(2026, 2, 1),
        recorded_at=_ts(9),
    )
    with pytest.raises(DomainValidationError):
        PharmacyStore(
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
        PharmacyStore(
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
        PharmacyStore(
            id=StoreId("store-1"),
            events=(
                reg,
                StoreRegistered(
                    name=StoreName("重複登録"),
                    business_status=StoreBusinessStatus.OPEN,
                    system_input_status=StoreSystemInputStatus.ENABLED,
                    effective_date=date(2026, 2, 2),
                    recorded_at=_ts(10),
                ),
            ),
        )

    with pytest.raises(InvalidStoreTransitionError):
        PharmacyStore(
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
