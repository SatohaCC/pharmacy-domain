"""NSIPS 取込台帳集約（NsipsImportFile）と関連 Primitive の単体テスト（AC-01 / INV-E1）。"""

from datetime import UTC, datetime

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CareEventId
from app.domain.nsips.entities import NsipsImportFile
from app.domain.nsips.identifiers import NsipsImportFileId
from app.domain.nsips.primitives import (
    NsipsFailureReason,
    NsipsFileId,
    NsipsFileName,
)
from app.domain.nsips.value_objects import NsipsImportStatus, NsipsOperation
from app.domain.store.identifiers import StoreId

_TENANT = TenantId("corp-a")
_STORE = StoreId("store-a")
_ACTOR = UserId("user-1")
_RECEIVED_AT = AwareDatetime(datetime(2026, 2, 1, 1, 0, tzinfo=UTC))
_PROCESSED_AT = AwareDatetime(datetime(2026, 2, 1, 1, 1, tzinfo=UTC))
_REPROCESSED_AT = AwareDatetime(datetime(2026, 2, 1, 1, 5, tzinfo=UTC))


def _received_file(
    *,
    raw_payload: str = "secret-raw-payload",
    is_bulk: bool = False,
) -> NsipsImportFile:
    return NsipsImportFile.receive(
        id=NsipsImportFileId("imp-001"),
        tenant_id=_TENANT,
        store_id=_STORE,
        file_name=NsipsFileName("A_20260201001.csv"),
        file_id=NsipsFileId("20260201001"),
        operation=NsipsOperation.CREATE,
        received_at=_RECEIVED_AT,
        raw_payload=raw_payload,
        recorded_by=_ACTOR,
        is_bulk=is_bulk,
    )


def test_nsips_enums_match_new_specification() -> None:
    assert [op.value for op in NsipsOperation] == ["create", "update", "delete"]
    assert [st.value for st in NsipsImportStatus] == ["pending", "applied", "failed"]


def test_nsips_import_file_receive_and_mark_applied_transitions_state() -> None:
    # 準備: 受信直後の台帳レコードを生成する
    received = _received_file(raw_payload="秘密の生データ行")

    assert received.status == NsipsImportStatus.PENDING
    assert received.is_bulk is False
    assert received.target_event_id is None
    assert received.target_event_ids == ()
    assert received.processed_at is None
    assert received.failure_reason is None
    assert received.retention_until is None
    # repr へ生データが露出しないこと
    assert "秘密の生データ行" not in repr(received)

    # 一括受信フラグ is_bulk=True を保持できること
    bulk_received = _received_file(is_bulk=True)
    assert bulk_received.operation == NsipsOperation.CREATE
    assert bulk_received.is_bulk is True

    # 操作: 適用済みへ遷移させる
    event_id = CareEventId("event-001")
    applied = received.mark_applied(
        processed_at=_PROCESSED_AT,
        target_event_id=event_id,
        target_event_ids=(event_id,),
    )

    # 検証: 状態・対象受付・処理日時が反映され、失敗理由は None のまま
    assert applied.status == NsipsImportStatus.APPLIED
    assert applied.target_event_id == event_id
    assert applied.target_event_ids == (event_id,)
    assert applied.processed_at == _PROCESSED_AT
    assert applied.failure_reason is None


def test_nsips_import_file_failed_can_reprocess_to_applied_but_applied_cannot_retransition() -> (
    None
):
    # 準備: 受信→失敗の台帳を作る
    received = _received_file()
    failed = received.mark_failed(
        failure_reason=NsipsFailureReason("更新対象の適用済み登録が見つかりません。"),
        processed_at=_PROCESSED_AT,
    )
    assert failed.status == NsipsImportStatus.FAILED
    assert failed.failure_reason == NsipsFailureReason("更新対象の適用済み登録が見つかりません。")
    assert failed.target_event_id is None

    # 操作: 失敗状態から生データ再処理で適用済みへ遷移する
    event_id = CareEventId("event-002")
    applied = failed.mark_applied(
        processed_at=_REPROCESSED_AT,
        target_event_id=event_id,
    )

    # 検証: 失敗理由がクリアされ、適用済み後の再適用・失敗遷移は競合エラーで拒否される
    assert applied.status == NsipsImportStatus.APPLIED
    assert applied.failure_reason is None
    assert applied.target_event_id == event_id
    assert applied.target_event_ids == (event_id,)
    assert applied.processed_at == _REPROCESSED_AT

    with pytest.raises(DomainConflictError):
        applied.mark_applied(processed_at=_REPROCESSED_AT, target_event_id=event_id)
    with pytest.raises(DomainConflictError):
        applied.mark_failed(
            failure_reason=NsipsFailureReason("再失敗は不可"),
            processed_at=_REPROCESSED_AT,
        )


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "   ",
        "../A001.csv",
        "dir/A001.csv",
        "dir\\A001.csv",
        "A001\x00.csv",
        "A" * 256,
    ],
)
def test_nsips_file_name_rejects_invalid_values(invalid_name: str) -> None:
    with pytest.raises(DomainValidationError):
        NsipsFileName(invalid_name)


@pytest.mark.parametrize(
    "valid_file_id",
    [
        "20260722.001",
        "20260722-0001_a",
        "A" * 100,
    ],
)
def test_nsips_file_id_accepts_valid_values(valid_file_id: str) -> None:
    assert NsipsFileId(valid_file_id).value == valid_file_id


@pytest.mark.parametrize(
    "invalid_file_id",
    [
        "",
        "   ",
        ".001",
        "-001",
        "_001",
        "has space",
        "path/sep",
        "日本語ID",
        "x" * 101,
    ],
)
def test_nsips_file_id_rejects_invalid_values(invalid_file_id: str) -> None:
    with pytest.raises(DomainValidationError):
        NsipsFileId(invalid_file_id)


@pytest.mark.parametrize(
    "legacy_or_valid_id",
    [
        "_123",
        "-123",
        "a" * 128,
        "20260722.001",
    ],
)
def test_nsips_file_id_from_persisted_restores_legacy_and_current_values(
    legacy_or_valid_id: str,
) -> None:
    restored = NsipsFileId.from_persisted(legacy_or_valid_id)
    assert restored.value == legacy_or_valid_id
    assert restored == NsipsFileId.from_persisted(legacy_or_valid_id)
    assert hash(restored) == hash(NsipsFileId.from_persisted(legacy_or_valid_id))


@pytest.mark.parametrize(
    "invalid_persisted_id",
    [
        "",
        "   ",
        " _123 ",
        "../bad",
        "has space",
        "x" * 129,
        "日本語",
        "_" + "a" * 100 + ".1",
    ],
)
def test_nsips_file_id_from_persisted_rejects_corrupted_values(
    invalid_persisted_id: str,
) -> None:
    with pytest.raises(DomainValidationError):
        NsipsFileId.from_persisted(invalid_persisted_id)


@pytest.mark.parametrize(
    "invalid_reason",
    [
        "",
        "   ",
        "bad\x00reason",
        "あ" * 501,
    ],
)
def test_nsips_failure_reason_rejects_invalid_values(invalid_reason: str) -> None:
    with pytest.raises(DomainValidationError):
        NsipsFailureReason(invalid_reason)
