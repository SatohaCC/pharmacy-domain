"""受付取込でパーサーと業務処理が共有する契約。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, Protocol

from app.application.foundation.errors import ApplicationValidationError
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.medication_history.primitives import NsipsFileId, NsipsFileName


@dataclass(frozen=True)
class ParsedNsipsFileName:
    """NSIPS ファイル名から判定した操作種別と file_id。"""

    file_name: str
    operation: Literal["register", "update", "delete", "bulk"]
    file_id: str


class NsipsFileNameParser(Protocol):
    """NSIPS ファイル名先頭 1 文字から操作と file_id を判定する境界。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName: ...


_OPERATION_BY_PREFIX: dict[str, Literal["register", "update", "delete", "bulk"]] = {
    "A": "register",
    "U": "update",
    "D": "delete",
    "B": "bulk",
}


def parse_nsips_file_name(file_name: str) -> ParsedNsipsFileName:
    """ファイル名先頭 1 文字で操作を判定し、拡張子を除いた残りを file_id とする。

    未知の操作文字・不正な命名は ``NSIPS_INVALID_FILENAME`` で拒否し、登録と誤認しない。
    """
    operation = _OPERATION_BY_PREFIX.get(file_name[:1])
    if operation is None:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        )
    remainder = file_name[1:]
    if "." in remainder:
        file_id, extension = remainder.rsplit(".", 1)
        if not extension:
            raise ApplicationValidationError(
                "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
            )
    else:
        file_id = remainder
    try:
        NsipsFileName(file_name)
        NsipsFileId(file_id)
    except DomainValidationError:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        ) from None
    return ParsedNsipsFileName(
        file_name=file_name,
        operation=operation,
        file_id=file_id,
    )


class ReceptionFileNameParser:
    """application 層の既定ファイル名パーサ（注入なしの場合に service が使う）。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName:
        return parse_nsips_file_name(file_name)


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
