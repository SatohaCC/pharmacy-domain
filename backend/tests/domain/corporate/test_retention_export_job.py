"""法定保存出力集約の単調状態遷移・冪等出力・受領と復元確認を検証する。

対応ユースケース:
- docs/pharmacy/01-organization/use-cases/01-corporation/export-records-for-retention.md
"""

from datetime import UTC, date, datetime

import pytest

from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import RetentionExportJob
from app.domain.corporate.exceptions import InvalidRetentionExportTransitionError
from app.domain.corporate.identifiers import CorporationId, RetentionExportId
from app.domain.corporate.primitives import (
    CustodianName,
    RetentionExportIdempotencyKey,
)
from app.domain.corporate.services import ensure_retention_not_destroyed
from app.domain.corporate.value_objects import (
    RetentionExportManifest,
    RetentionExportStatus,
    RetentionRecordType,
    RetentionScope,
    default_manifest_builders,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_RETENTION_UNTIL = date(2031, 3, 31)
_APPROVED_BY = UserId("approver-1")
_APPROVED_AT = AwareDatetime(datetime(2031, 1, 10, 9, 0, tzinfo=UTC))
_EXPORTED_AT = AwareDatetime(datetime(2031, 1, 11, 9, 0, tzinfo=UTC))
_HANDED_OVER_AT = AwareDatetime(datetime(2031, 1, 12, 9, 0, tzinfo=UTC))
_RECEIVED_AT = AwareDatetime(datetime(2031, 1, 13, 9, 0, tzinfo=UTC))
_VERIFIED_AT = AwareDatetime(datetime(2031, 1, 14, 9, 0, tzinfo=UTC))
_IDEMPOTENCY_KEY = RetentionExportIdempotencyKey("retention-export-1")
_COUNTS = {RetentionRecordType.MEDICATION_HISTORY: 12, RetentionRecordType.PRESCRIPTION: 7}


def _scope(
    *,
    corporation_id: str = "corp-1",
    store_ids: frozenset[StoreId] | None = None,
    record_types: frozenset[RetentionRecordType] | None = None,
) -> RetentionScope:
    return RetentionScope(
        corporation_id=CorporationId(corporation_id),
        store_ids=store_ids if store_ids is not None else frozenset({StoreId("store-1")}),
        record_types=(
            record_types
            if record_types is not None
            else frozenset(
                {RetentionRecordType.MEDICATION_HISTORY, RetentionRecordType.PRESCRIPTION}
            )
        ),
        retention_until=_RETENTION_UNTIL,
        custodian_name=CustodianName("保管担当者"),
    )


def _preparing() -> RetentionExportJob:
    return RetentionExportJob.initiate(
        id=RetentionExportId("retention-1"),
        corporation_id=CorporationId("corp-1"),
        scope=_scope(),
        storage_contract_confirmed=True,
    )


def _approved() -> RetentionExportJob:
    return _preparing().approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)


def _exported() -> RetentionExportJob:
    return _approved().export(
        idempotency_key=_IDEMPOTENCY_KEY,
        exported_at=_EXPORTED_AT,
        record_counts=dict(_COUNTS),
    )


def _handed_over() -> RetentionExportJob:
    return _exported().hand_over(handed_over_at=_HANDED_OVER_AT)


def _received() -> RetentionExportJob:
    return _handed_over().receive(received_by=UserId("custodian-1"), received_at=_RECEIVED_AT)


def test_full_flow_advances_monotonically_to_restore_confirmation() -> None:
    # Arrange
    preparing = _preparing()

    # Act
    approved = preparing.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)
    exported = approved.export(
        idempotency_key=_IDEMPOTENCY_KEY,
        exported_at=_EXPORTED_AT,
        record_counts=dict(_COUNTS),
    )
    handed_over = exported.hand_over(handed_over_at=_HANDED_OVER_AT)
    received = handed_over.receive(received_by=UserId("custodian-1"), received_at=_RECEIVED_AT)
    restored = received.confirm_restore(verified_by=_APPROVED_BY, verified_at=_VERIFIED_AT)

    # Assert
    assert [
        job.status for job in (preparing, approved, exported, handed_over, received, restored)
    ] == [
        RetentionExportStatus.PREPARING,
        RetentionExportStatus.APPROVED,
        RetentionExportStatus.EXPORTED,
        RetentionExportStatus.HANDED_OVER,
        RetentionExportStatus.RECEIVED,
        RetentionExportStatus.RESTORED,
    ]
    assert dict(exported.record_counts) == _COUNTS
    assert restored.restore_verified_by == _APPROVED_BY


def test_approve_rejects_a_job_without_storage_contract_confirmation() -> None:
    # Arrange
    preparing = RetentionExportJob.initiate(
        id=RetentionExportId("retention-1"),
        corporation_id=CorporationId("corp-1"),
        scope=_scope(),
    )

    # Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="保管契約"):
        preparing.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)


def test_initiate_rejects_a_scope_of_another_corporation() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="法人"):
        RetentionExportJob.initiate(
            id=RetentionExportId("retention-1"),
            corporation_id=CorporationId("corp-9"),
            scope=_scope(),
            storage_contract_confirmed=True,
        )


def test_export_rejects_an_unapproved_job() -> None:
    # Arrange
    preparing = _preparing()

    # Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="承認済み"):
        preparing.export(
            idempotency_key=_IDEMPOTENCY_KEY,
            exported_at=_EXPORTED_AT,
            record_counts=dict(_COUNTS),
        )


def test_export_replay_with_the_same_idempotency_key_returns_the_same_result() -> None:
    # Arrange
    exported = _exported()

    # Act
    replayed = exported.export(
        idempotency_key=_IDEMPOTENCY_KEY,
        exported_at=_EXPORTED_AT,
        record_counts=dict(_COUNTS),
    )

    # Assert
    assert replayed is exported


def test_export_rejects_a_different_idempotency_key_after_export() -> None:
    # Arrange
    exported = _exported()

    # Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="同じ冪等キー"):
        exported.export(
            idempotency_key=RetentionExportIdempotencyKey("retention-export-other"),
            exported_at=_EXPORTED_AT,
            record_counts=dict(_COUNTS),
        )


def test_export_rejects_record_counts_outside_the_approved_scope() -> None:
    # Arrange
    approved = _approved()

    # Act / Assert
    with pytest.raises(DomainValidationError, match="承認範囲外"):
        approved.export(
            idempotency_key=_IDEMPOTENCY_KEY,
            exported_at=_EXPORTED_AT,
            record_counts={RetentionRecordType.DISPENSING_RECORD: 3},
        )


def test_export_rejects_a_record_type_without_manifest_builder() -> None:
    # Arrange
    scope = _scope(record_types=frozenset({RetentionRecordType.DISPENSING_RECORD}))
    preparing = RetentionExportJob.initiate(
        id=RetentionExportId("retention-1"),
        corporation_id=CorporationId("corp-1"),
        scope=scope,
        storage_contract_confirmed=True,
        manifest=RetentionExportManifest(builders={}),
    )
    approved = preparing.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)

    # Act / Assert
    with pytest.raises(DomainValidationError, match="マニフェスト"):
        approved.export(
            idempotency_key=_IDEMPOTENCY_KEY,
            exported_at=_EXPORTED_AT,
            record_counts={RetentionRecordType.DISPENSING_RECORD: 3},
        )


def test_manifest_extension_point_registers_a_builder_for_new_record_types() -> None:
    # Arrange
    manifest = default_manifest_builders()

    # Act
    extended = manifest.with_builder(RetentionRecordType.DISPENSING_RECORD, "custom_exporter")

    # Assert
    assert extended.resolve(RetentionRecordType.DISPENSING_RECORD) == "custom_exporter"
    assert (
        manifest.resolve(RetentionRecordType.DISPENSING_RECORD)
        == "default_dispensing_record_exporter"
    )


def test_backward_transitions_are_rejected() -> None:
    # Arrange
    exported = _exported()

    # Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="承認できるのは準備状態"):
        exported.approve(approved_by=_APPROVED_BY, approved_at=_APPROVED_AT)
    with pytest.raises(InvalidRetentionExportTransitionError, match="受領できるのは引渡済み"):
        exported.receive(received_by=UserId("custodian-1"), received_at=_RECEIVED_AT)
    with pytest.raises(InvalidRetentionExportTransitionError, match="復元確認できるのは受領済み"):
        exported.confirm_restore(verified_by=_APPROVED_BY, verified_at=_VERIFIED_AT)


def test_receive_rejects_a_job_before_handover() -> None:
    # Arrange
    exported = _exported()

    # Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="引渡済み"):
        exported.receive(received_by=UserId("custodian-1"), received_at=_RECEIVED_AT)


def test_ensure_retention_not_destroyed_rejects_destruction_within_retention() -> None:
    # Arrange / Act / Assert
    with pytest.raises(InvalidRetentionExportTransitionError, match="破棄できません"):
        ensure_retention_not_destroyed(
            RetentionExportStatus.EXPORTED, _RETENTION_UNTIL, date(2031, 1, 15)
        )
    ensure_retention_not_destroyed(
        RetentionExportStatus.PREPARING, _RETENTION_UNTIL, date(2031, 1, 15)
    )
    ensure_retention_not_destroyed(
        RetentionExportStatus.EXPORTED, _RETENTION_UNTIL, date(2031, 4, 1)
    )
