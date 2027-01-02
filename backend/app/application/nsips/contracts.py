"""NSIPS 取込の公開入出力。"""

from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

# 取込応答ヘッダ X-Nsips-Import-File-Id 用に service が設定する台帳ID（リクエスト単位）。
nsips_import_file_id_context: ContextVar[str | None] = ContextVar(
    "nsips_import_file_id", default=None
)
type NsipsOperationLiteral = Literal["create", "update", "delete"]
type NsipsImportStatusLiteral = Literal["pending", "applied", "failed"]


@dataclass(frozen=True, slots=True)
class NsipsIngestResponse:
    """構造化 NSIPS JSON 取込 API の応答（台帳記録時は成否によらず HTTP 201）。"""

    file_id: str
    operation: NsipsOperationLiteral
    status: NsipsImportStatusLiteral
    reception_id: str | None = None
    patient_id: str | None = None
    medication_history_entry_id: str | None = None
    already_applied: bool = False
    error_text: str = ""


@dataclass(frozen=True, slots=True)
class NsipsCsvReceiptResult:
    receipt_id: str
    event_id: str
    version: int
    public_ref: str
    patient_id: str
    created_patient: bool
    applied: str


@dataclass(frozen=True, slots=True)
class NsipsCsvImportView:
    results: tuple[NsipsCsvReceiptResult, ...]


@dataclass(frozen=True, slots=True)
class NsipsImportFileView:
    """NSIPS 取込台帳 1 件の公開ビュー（生データは閲覧権限ありのみへ返却する）。"""

    id: str
    store_id: str
    file_name: str
    file_id: str
    operation: NsipsOperationLiteral
    status: NsipsImportStatusLiteral
    is_bulk: bool
    received_at: datetime
    raw_payload: str = field(repr=False)
    target_event_id: str | None
    target_event_ids: tuple[str, ...]
    processed_at: datetime | None
    failure_reason: str | None
    retention_until: datetime | None


class NsipsImportPort(Protocol):
    """NSIPS 取込・台帳閲覧・再処理の公開境界。"""

    def import_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        file_name: str,
        raw_payload: str,
    ) -> NsipsIngestResponse: ...

    def import_csv_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> NsipsCsvImportView: ...

    def get_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
    ) -> NsipsImportFileView: ...

    def reprocess_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
        *,
        patient_id: str | None = None,
    ) -> NsipsImportFileView: ...
