"""店舗ドメイン（PharmacyStore / Primitive / ValueObject / StoreHistory）の単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    PharmacyStore,
    StoreBusinessStatus,
    StoreChangeKind,
    StoreEvidence,
    StoreHistory,
    StoreId,
    StoreName,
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
def test_store_creation_allows_only_initial_statuses(
    initial_status: StoreBusinessStatus, allowed: bool
) -> None:
    if allowed:
        store = PharmacyStore.create(
            id=StoreId("store-1"),
            name=StoreName("さくら薬局"),
            business_status=initial_status,
            system_input_status=StoreSystemInputStatus.ENABLED,
            created_at=_ts(9),
        )
        assert store.business_status == initial_status
    else:
        with pytest.raises(InvalidStoreTransitionError):
            PharmacyStore.create(
                id=StoreId("store-1"),
                name=StoreName("さくら薬局"),
                business_status=initial_status,
                system_input_status=StoreSystemInputStatus.ENABLED,
                created_at=_ts(9),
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
    store = PharmacyStore.create(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=initial,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=_ts(9),
    )
    if from_status == StoreBusinessStatus.SUSPENDED:
        store = store.change_business_status(StoreBusinessStatus.SUSPENDED, updated_at=_ts(9, 10))

    updated = store.change_business_status(to_status, updated_at=_ts(10))

    assert updated.business_status == to_status
    assert updated.system_input_status == StoreSystemInputStatus.ENABLED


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
    store = PharmacyStore.create(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=from_status,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=_ts(9),
    )

    with pytest.raises(InvalidStoreTransitionError):
        store.change_business_status(to_status, updated_at=_ts(10))


def test_preparation_cancelled_is_terminal_and_blocks_rename() -> None:
    store = PharmacyStore.create(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=StoreBusinessStatus.PREPARING,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=_ts(9),
    ).change_business_status(StoreBusinessStatus.PREPARATION_CANCELLED, updated_at=_ts(10))

    assert store.business_status.is_terminal is True
    with pytest.raises(InvalidStoreTransitionError):
        store.change_business_status(StoreBusinessStatus.PREPARING, updated_at=_ts(11))
    with pytest.raises(InvalidStoreUpdateError):
        store.rename(StoreName("新名称"), updated_at=_ts(11))


def test_system_input_status_changes_independently_of_business_status() -> None:
    store = PharmacyStore.create(
        id=StoreId("store-1"),
        name=StoreName("さくら薬局"),
        business_status=StoreBusinessStatus.CLOSED,
        system_input_status=StoreSystemInputStatus.READ_ONLY,
        created_at=_ts(9),
    )

    enabled = store.change_system_input_status(StoreSystemInputStatus.ENABLED, updated_at=_ts(10))

    assert enabled.business_status == StoreBusinessStatus.CLOSED
    assert enabled.system_input_status == StoreSystemInputStatus.ENABLED
    with pytest.raises(InvalidStoreTransitionError):
        enabled.change_system_input_status(StoreSystemInputStatus.ENABLED, updated_at=_ts(11))


def test_store_history_tracks_bitemporal_snapshots() -> None:
    store = PharmacyStore.create(
        id=StoreId("store-1"),
        name=StoreName("旧店舗名"),
        business_status=StoreBusinessStatus.PREPARING,
        system_input_status=StoreSystemInputStatus.ENABLED,
        created_at=_ts(9),
    )
    history = StoreHistory(()).record_registration(
        store,
        effective_from=date(2026, 11, 1),
        evidence=StoreEvidence("新規開設"),
        recorded_by="vendor-1",
    )

    renamed = store.rename(StoreName("新店舗名"), updated_at=_ts(10))
    history = history.record_rename(
        renamed,
        effective_date=date(2026, 11, 15),
        evidence=StoreEvidence("名称変更"),
        recorded_by="vendor-1",
    )

    before_change = history.at(date(2026, 11, 10))
    after_change = history.at(date(2026, 11, 15))
    as_of_earlier_record = history.at(date(2026, 11, 20), recorded_as_of=_ts(9, 30))

    assert before_change is not None and before_change.store.name.value == "旧店舗名"
    assert after_change is not None and after_change.store.name.value == "新店舗名"
    assert after_change.kind == StoreChangeKind.NAME_CHANGE
    assert as_of_earlier_record is not None
    assert as_of_earlier_record.store.name.value == "旧店舗名"
