"""店舗行政許可サービスの書き込み境界と免許判定のテスト。"""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, Mock

import pytest

from app.application.foundation.errors import ApplicationNotFoundError
from app.application.store.contracts import RegisterFacilityLicenseInput
from app.application.store.facility_license_ports import (
    FacilityLicenseQueryGateway,
    FacilityLicenseUnitOfWork,
)
from app.application.store.facility_license_service import FacilityLicenseService

_DAY = date(2026, 1, 1)


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


def test_registration_rejects_missing_store_without_appending_license() -> None:
    uow = MagicMock(spec=FacilityLicenseUnitOfWork)
    uow.__enter__.return_value = uow
    uow.stores.get.return_value = None
    service = FacilityLicenseService(
        lambda: uow, Mock(spec=FacilityLicenseQueryGateway), _Clock(), Mock()
    )
    data = RegisterFacilityLicenseInput(
        "store_sales", "名義人", "許可権者", "123", _DAY, None, None, False, None, None, "vendor-1"
    )

    with pytest.raises(ApplicationNotFoundError):
        service.register_facility_license("store-1", data)

    uow.licenses.append.assert_not_called()
    uow.commit.assert_not_called()


def test_no_registered_license_fails_closed() -> None:
    gateway = Mock(spec=FacilityLicenseQueryGateway)
    gateway.list_for_store.return_value = ()
    service = FacilityLicenseService(Mock(), gateway, _Clock(), Mock())

    result = service.check_narcotics_retail_license("store-1", as_of=_DAY, recorded_as_of=None)

    assert not result.allowed
    assert result.license_number is None
