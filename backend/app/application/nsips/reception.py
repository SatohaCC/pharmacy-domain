"""受付取込でパーサーと業務処理が共有する契約。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, Protocol

from app.application.foundation.errors import ApplicationValidationError


@dataclass(frozen=True)
class ParsedNsipsFileName:
    """NSIPS ファイル名から判定した操作種別と file_id。"""

    file_name: str
    operation: Literal["create", "update", "delete"]
    file_id: str
    is_bulk: bool = False


class NsipsFileNameParser(Protocol):
    """NSIPS ファイル名先頭 1 文字から操作と file_id を判定する境界。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName: ...


@dataclass(frozen=True)
class ImportedReception:
    receipt_id: str
    patient_id: str | None
    received_at: datetime


class ReceptionParser(Protocol):
    def parse(self, payload: str) -> ImportedReception: ...


class NsipsCsvParser(Protocol):
    def parse(self, payload: str) -> ParsedNsipsCsv: ...


@dataclass(frozen=True)
class CsvRowError:
    """CSVの行単位の検証失敗（行番号はヘッダー行を1とするファイル行番号）。"""

    row: int
    column: str
    reason: str


@dataclass(frozen=True)
class NsipsCsvDrugRow:
    """CSVの明細1行分の処方・調剤薬。"""

    drug_code: str
    drug_name: str
    dosage: str
    dose_per_time: str
    frequency_per_day: str
    days: str
    dispensed_quantity: str


@dataclass(frozen=True)
class NsipsCsvReceipt:
    """CSVの受付1件分（同一受付番号の明細行を束ねたもの）。"""

    receipt_id: str
    received_at: datetime
    rececon_patient_id: str
    patient_name: str
    patient_name_kana: str
    birth_date: date | None
    sex: str
    insurance_symbol: str
    insurance_number: str
    address: str
    institution_name: str
    department_name: str
    prescriber_name: str
    prescription_date: date | None
    drugs: tuple[NsipsCsvDrugRow, ...] = field(default_factory=tuple)
    first_row: int = 0


@dataclass(frozen=True)
class ParsedNsipsCsv:
    """CSV全文の検証済み解析結果。"""

    receipts: tuple[NsipsCsvReceipt, ...]
    row_count: int


class NsipsCsvValidationError(ApplicationValidationError):
    """CSVの検証失敗を行番号・カラム・理由の一覧とともに表す例外。"""

    default_code = "NSIPS_CSV_INVALID"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        row_errors: tuple[CsvRowError, ...] = (),
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        merged = dict(details or {})
        merged.setdefault("error_count", len(row_errors))
        super().__init__(message, code=code, details=merged)
        self.row_errors = tuple(row_errors)
