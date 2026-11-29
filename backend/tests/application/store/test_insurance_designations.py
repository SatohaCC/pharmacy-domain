"""保険薬局指定のコード切替が証明書確認まで保存されないことを検証する。"""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, Mock

import pytest

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationValidationError
from app.application.store.insurance_designation_ports import (
    InsuranceDesignationQueryGateway,
    InsuranceDesignationUnitOfWork,
)
from app.application.store.insurance_designation_service import InsuranceDesignationService
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    InsuranceDesignation,
)
from app.domain.store.identifiers import InsuranceDesignationId, StoreId
from app.domain.store.primitives import (
    InsurancePharmacyCode,
)

_NOW = datetime(2026, 2, 10, tzinfo=UTC)


class _Clock:
    def now(self) -> datetime:
        return _NOW


def test_failed_activation_leaves_all_designation_revisions_intact() -> None:
    target = InsuranceDesignation(
        id=InsuranceDesignationId("new"),
        store_id=StoreId("store-1"),
        corporation_id=CorporationId("corporation-1"),
        code=InsurancePharmacyCode("01", "4", "0123456"),
        designated_on=date(2026, 1, 1),
        period=EffectiveDateRange(date(2026, 2, 1)),
        recorded_at=AwareDatetime(_NOW),
    )
    uow = MagicMock(spec=InsuranceDesignationUnitOfWork)
    uow.__enter__.return_value = uow
    uow.stores.get.return_value.created_at = AwareDatetime(_NOW)
    uow.designations.list_for_store.return_value = ((target, AuditMetadata()),)
    service = InsuranceDesignationService(
        lambda: uow, Mock(spec=InsuranceDesignationQueryGateway), _Clock(), Mock()
    )

    with pytest.raises(ApplicationValidationError, match="電子証明書"):
        service.activate_insurance_designation(
            "store-1", "new", evidence=None, recorded_by="vendor-1"
        )

    uow.designations.append.assert_not_called()
    uow.commit.assert_not_called()
