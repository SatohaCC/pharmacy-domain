"""法定保存出力スコープの不変条件（空スコープ・範囲外・保管期限）を検証する。"""

from datetime import UTC, date, datetime
from typing import cast

import pytest

from app.domain.corporate.identifiers import CorporationId, RetentionExportId
from app.domain.corporate.primitives import CustodianName
from app.domain.corporate.value_objects import (
    RetentionExportStatus,
    RetentionRecordType,
    RetentionScope,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.store.identifiers import StoreId

_STORE_1 = StoreId("store-1")
_STORE_2 = StoreId("store-2")
_RETENTION_UNTIL = date(2031, 3, 31)


def _scope(
    *,
    store_ids: frozenset[StoreId] | None = None,
    record_types: frozenset[RetentionRecordType] | None = None,
    retention_until: date | None = None,
    custodian_name: CustodianName | None = None,
) -> RetentionScope:
    return RetentionScope(
        corporation_id=CorporationId("corp-1"),
        store_ids=store_ids if store_ids is not None else frozenset({_STORE_1, _STORE_2}),
        record_types=(
            record_types
            if record_types is not None
            else frozenset(
                {RetentionRecordType.MEDICATION_HISTORY, RetentionRecordType.PRESCRIPTION}
            )
        ),
        retention_until=retention_until if retention_until is not None else _RETENTION_UNTIL,
        custodian_name=(
            custodian_name if custodian_name is not None else CustodianName("保管担当者")
        ),
    )


def test_enum_values_match_the_retention_flow_vocabulary() -> None:
    # Arrange / Act / Assert: 状態は承認→出力→引渡し→受領→復元確認の順で固定する
    assert [status.value for status in RetentionExportStatus] == [
        "preparing",
        "approved",
        "exported",
        "handed_over",
        "received",
        "restored",
    ]
    assert [record_type.value for record_type in RetentionRecordType] == [
        "medication_history",
        "dispensing_record",
        "prescription",
    ]


def test_valid_scope_contains_in_scope_stores() -> None:
    # Arrange
    scope = _scope()

    # Act
    contains_store_1 = scope.contains_store(_STORE_1)
    contains_unknown = scope.contains_store(StoreId("store-9"))

    # Assert
    assert contains_store_1 is True
    assert contains_unknown is False
    assert scope.corporation_id == CorporationId("corp-1")
    assert scope.store_ids == frozenset({_STORE_1, _STORE_2})
    assert scope.retention_until == _RETENTION_UNTIL
    assert scope.custodian_name == CustodianName("保管担当者")


def test_ensure_contains_store_rejects_an_out_of_scope_store() -> None:
    # Arrange
    scope = _scope()

    # Act / Assert
    with pytest.raises(DomainValidationError, match="承認範囲外"):
        scope.ensure_contains_store(StoreId("store-9"))


def test_construction_rejects_empty_store_ids() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="対象店舗"):
        _scope(store_ids=frozenset())


def test_construction_rejects_empty_record_types() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="対象記録種別"):
        _scope(record_types=frozenset())


@pytest.mark.parametrize(
    "retention_until",
    [
        cast(date, "2031-03-31"),
        cast(date, datetime(2031, 3, 31, 9, 0, tzinfo=UTC)),
    ],
)
def test_construction_rejects_an_invalid_retention_until(retention_until: date) -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="保管期限"):
        _scope(retention_until=retention_until)


def test_construction_rejects_a_missing_retention_until() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="保管期限"):
        RetentionScope(
            corporation_id=CorporationId("corp-1"),
            store_ids=frozenset({_STORE_1}),
            record_types=frozenset({RetentionRecordType.DISPENSING_RECORD}),
            retention_until=cast(date, None),
            custodian_name=CustodianName("保管担当者"),
        )


def test_construction_rejects_a_blank_custodian_name() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError):
        CustodianName("   ")


def test_construction_rejects_a_plain_string_custodian_name() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="保管担当者名"):
        RetentionScope(
            corporation_id=CorporationId("corp-1"),
            store_ids=frozenset({_STORE_1}),
            record_types=frozenset({RetentionRecordType.DISPENSING_RECORD}),
            retention_until=_RETENTION_UNTIL,
            custodian_name=cast(CustodianName, "保管担当者"),
        )


def test_retention_export_id_rejects_an_overlong_value() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="128 文字以内"):
        RetentionExportId("x" * 129)
