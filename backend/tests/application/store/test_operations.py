"""店舗運用情報の時刻・監査・保存に関するユースケースのテスト。"""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock, Mock

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationNotFoundError, ApplicationValidationError
from app.application.store.contracts import StoreContactData
from app.application.store.operation_commands import StoreOperationCommandService
from app.application.store.operation_ports import (
    StoreOperationQueryGateway,
    StoreOperationUnitOfWork,
)
from app.application.store.operation_queries import StoreOperationQueryService
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.history import (
    StoreOperationRevision,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    OpeningInterval,
    StoreContact,
    StoreSchedule,
    WeeklyOpeningHours,
)

_NOW = datetime(2026, 5, 31, 17, tzinfo=UTC)
_MONDAY = date(2026, 6, 1)


class _Clock:
    def now(self) -> datetime:
        return _NOW


def test_record_defaults_to_local_date_and_appends_after_previous_revision() -> None:
    uow = MagicMock(spec=StoreOperationUnitOfWork)
    uow.__enter__.return_value = uow
    uow.operations.latest_recorded_at.return_value = AwareDatetime(_NOW + timedelta(seconds=1))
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
    uow.stores.get_at.assert_called_once_with(StoreId("store-1"), _MONDAY)
    uow.operations.add.assert_called_once_with(
        StoreId("store-1"),
        (
            StoreOperationRevision(
                _MONDAY, AwareDatetime(expected_time), StoreContact(phone="03-1234-5678")
            ),
            AuditMetadata(evidence="掲示物と照合", recorded_by="vendor-1"),
        ),
    )
    uow.commit.assert_called_once()


@pytest.mark.parametrize(
    ("store_exists", "error"),
    [(True, ApplicationValidationError), (False, ApplicationNotFoundError)],
)
def test_record_refuses_unregistered_effective_date_without_writing(
    store_exists: bool, error: type[Exception]
) -> None:
    uow = MagicMock(spec=StoreOperationUnitOfWork)
    uow.__enter__.return_value = uow
    uow.stores.get_at.return_value = None
    uow.stores.get.return_value = Mock() if store_exists else None
    service = StoreOperationCommandService(lambda: uow, _Clock())

    with pytest.raises(error):
        service.record_operation(
            "store-1",
            StoreContactData(),
            valid_from=date(2025, 1, 1),
            evidence=None,
            recorded_by="vendor-1",
        )

    uow.operations.add.assert_not_called()
    uow.commit.assert_not_called()


def test_classification_queries_by_japan_date_and_preserves_recorded_cutoff() -> None:
    gateway = Mock(spec=StoreOperationQueryGateway)
    schedule = StoreSchedule(weekly=(WeeklyOpeningHours(1, (OpeningInterval("02:00", "03:00"),)),))
    gateway.get_effective.return_value = (
        (StoreOperationRevision(_MONDAY, AwareDatetime(_NOW), schedule), AuditMetadata()),
    )
    service = StoreOperationQueryService(gateway, _Clock())
    recorded_as_of = _NOW + timedelta(seconds=2)

    result = service.classify_hours_at("store-1", at=_NOW, recorded_as_of=recorded_as_of)

    gateway.get_effective.assert_called_once_with(
        StoreId("store-1"), as_of=_MONDAY, recorded_as_of=AwareDatetime(recorded_as_of)
    )
    assert result is not None
    assert result.on == _MONDAY
    assert result.status == "within_business_hours"
