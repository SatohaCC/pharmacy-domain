"""保険薬局コードと証明書ガードのドメインテスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    InsuranceDesignation,
)
from app.domain.store.identifiers import InsuranceDesignationId, StoreId
from app.domain.store.primitives import (
    InsurancePharmacyCode,
)

_RECORDED = AwareDatetime(datetime(2026, 2, 2, tzinfo=UTC))


@pytest.mark.parametrize(
    ("prefecture", "fee_schedule", "institution"),
    [("1", "4", "0123456"), ("01", "44", "0123456"), ("01", "4", "０123456")],
)
def test_pharmacy_code_rejects_invalid_digit_groups(
    prefecture: str, fee_schedule: str, institution: str
) -> None:
    with pytest.raises(DomainValidationError, match="桁数"):
        InsurancePharmacyCode(prefecture, fee_schedule, institution)


def test_designation_requires_recorded_certificate_before_activation() -> None:
    designation = InsuranceDesignation(
        id=InsuranceDesignationId("id-1"),
        store_id=StoreId("store-1"),
        corporation_id=CorporationId("corporation-1"),
        code=InsurancePharmacyCode("01", "4", "0123456"),
        designated_on=date(2026, 1, 1),
        period=EffectiveDateRange(date(2026, 2, 1)),
        recorded_at=_RECORDED,
    )

    with pytest.raises(DomainValidationError, match="電子証明書"):
        designation.activate(_RECORDED)

    assert designation.code.value == "0140123456"
    assert not designation.is_applicable_on(date(2026, 2, 1))

    with pytest.raises(DomainValidationError, match="承継元"):
        replace(designation, predecessor_id=designation.id)
