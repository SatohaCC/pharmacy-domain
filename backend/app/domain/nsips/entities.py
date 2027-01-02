"""NSIPS 取込台帳のドメインエンティティ。"""

from dataclasses import dataclass, field, replace
from typing import Literal

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CareEventId, CarePatientId
from app.domain.nsips.identifiers import NsipsImportFileId
from app.domain.nsips.primitives import NsipsFailureReason, NsipsFileId, NsipsFileName
from app.domain.nsips.value_objects import NsipsImportStatus, NsipsOperation
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class NsipsImportFile:
    """NSIPS 受信ファイル 1 件の取込台帳集約。"""

    id: NsipsImportFileId
    tenant_id: TenantId
    store_id: StoreId
    file_name: NsipsFileName
    file_id: NsipsFileId
    operation: NsipsOperation
    status: NsipsImportStatus
    received_at: AwareDatetime
    raw_payload: str = field(repr=False)
    recorded_by: UserId
    is_bulk: bool = False
    target_event_id: CareEventId | None = None
    target_event_ids: tuple[CareEventId, ...] = ()
    processed_at: AwareDatetime | None = None
    failure_reason: NsipsFailureReason | None = None
    retention_until: AwareDatetime | None = None
    payload_format: Literal["json", "csv"] | None = None
    patient_id: CarePatientId | None = None
    failure_code: str | None = None
    failure_kind: Literal["validation", "conflict", "not_found"] | None = None
    failure_row_errors: tuple[tuple[int, str, str], ...] = ()
    failure_column_count: int | None = None
    result_receipts: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.payload_format not in (None, "json", "csv"):
            raise DomainValidationError("NSIPS取込の形式はjsonまたはcsvで指定してください。")
        if self.failure_kind not in (None, "validation", "conflict", "not_found"):
            raise DomainValidationError("NSIPS取込の失敗種別が正しくありません。")

    @classmethod
    def receive(
        cls,
        *,
        id: NsipsImportFileId,
        tenant_id: TenantId,
        store_id: StoreId,
        file_name: NsipsFileName,
        file_id: NsipsFileId,
        operation: NsipsOperation,
        received_at: AwareDatetime,
        raw_payload: str,
        recorded_by: UserId,
        retention_until: AwareDatetime | None = None,
        payload_format: Literal["json", "csv"] | None = None,
        patient_id: CarePatientId | None = None,
        is_bulk: bool = False,
    ) -> NsipsImportFile:
        """受信直後（PENDING）の台帳レコードを生成する。"""
        return cls(
            id=id,
            tenant_id=tenant_id,
            store_id=store_id,
            file_name=file_name,
            file_id=file_id,
            operation=operation,
            status=NsipsImportStatus.PENDING,
            received_at=received_at,
            raw_payload=raw_payload,
            recorded_by=recorded_by,
            is_bulk=is_bulk,
            retention_until=retention_until,
            payload_format=payload_format,
            patient_id=patient_id,
        )

    def mark_applied(
        self,
        *,
        processed_at: AwareDatetime,
        target_event_id: CareEventId | None,
        target_event_ids: tuple[CareEventId, ...] = (),
        result_receipts: tuple[tuple[str, str], ...] = (),
    ) -> NsipsImportFile:
        """台帳を適用済み（APPLIED）へ遷移させる（受信・失敗からのみ）。

        初回応答の受付番号とイベントの対応を保持し、再送応答の組み立てと
        後続の更新・削除での受付特定に使う。失敗時の記録はすべて取り除く。
        """
        if self.status is NsipsImportStatus.APPLIED:
            raise DomainConflictError("適用済みのNSIPS取込台帳は再適用できません。")
        resolved_ids = target_event_ids or (
            (target_event_id,) if target_event_id is not None else ()
        )
        resolved_target = target_event_id or (resolved_ids[0] if resolved_ids else None)
        return replace(
            self,
            status=NsipsImportStatus.APPLIED,
            processed_at=processed_at,
            target_event_id=resolved_target,
            target_event_ids=resolved_ids,
            failure_reason=None,
            failure_code=None,
            failure_kind=None,
            failure_row_errors=(),
            failure_column_count=None,
            result_receipts=result_receipts,
        )

    def mark_failed(
        self,
        *,
        failure_reason: NsipsFailureReason,
        processed_at: AwareDatetime,
        failure_code: str | None = None,
        failure_kind: Literal["validation", "conflict", "not_found"] | None = None,
        failure_row_errors: tuple[tuple[int, str, str], ...] = (),
        failure_column_count: int | None = None,
    ) -> NsipsImportFile:
        """台帳を失敗（FAILED）へ遷移させる（適用済みからは遷移しない）。

        失敗コードと安全な詳細を保持し、再送時に再処理せず同じ失敗を返す。
        """
        if self.status is NsipsImportStatus.APPLIED:
            raise DomainConflictError("適用済みのNSIPS取込台帳は失敗へできません。")
        return replace(
            self,
            status=NsipsImportStatus.FAILED,
            processed_at=processed_at,
            failure_reason=failure_reason,
            failure_code=failure_code,
            failure_kind=failure_kind,
            failure_row_errors=failure_row_errors,
            failure_column_count=failure_column_count,
        )
