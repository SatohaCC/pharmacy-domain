"""受付取込でパーサーと業務処理が共有する契約。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, Protocol

from app.application.foundation.errors import ApplicationValidationError

type NsipsSexLiteral = Literal["male", "female", "unknown"]
type NsipsDrugInfoCategoryLiteral = Literal["drug", "medical_material"]
type NsipsBillingPointCategoryLiteral = Literal["base", "addition"]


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


@dataclass(frozen=True, slots=True)
class ParsedNsipsPatient:
    """正規化済み NSIPS 患者情報（アプリケーション境界 DTO）。"""

    insurance_symbol: str
    insurance_number: str
    name: str
    kana: str
    date_of_birth: date
    sex: NsipsSexLiteral
    address: str
    local_patient_number: str = ""


@dataclass(frozen=True, slots=True)
class ParsedNsipsNarcoticInfo:
    """NSIPS 麻薬施用情報。"""

    license_number: str
    patient_address: str
    patient_phone: str


@dataclass(frozen=True, slots=True)
class ParsedNsipsRemark:
    """NSIPS 処方箋備考。"""

    sequence_number: int
    text: str
    remark_type_code: str = ""


@dataclass(frozen=True, slots=True)
class ParsedNsipsRpUsageSupplement:
    """NSIPS 用法補足情報。"""

    category_code: str
    text: str
    supplementary_usage_code: str = ""
    body_site_code: str = ""


@dataclass(frozen=True, slots=True)
class ParsedNsipsDrugSupplement:
    """NSIPS 薬品補足情報。"""

    category_code: str
    text: str
    supplementary_usage_code: str = ""


@dataclass(frozen=True, slots=True)
class ParsedNsipsDrug:
    """NSIPS 薬品明細。"""

    drug_code: str
    drug_name: str
    dosage: str
    days_supply: int
    yj_code: str = ""
    info_category: NsipsDrugInfoCategoryLiteral = "drug"
    drug_code_type: str = ""
    dosage_quantity: float | None = None
    dosage_unit: str = ""
    is_potency: bool = False
    unit_conversion_factor: float | None = None
    uneven_doses: tuple[float | None, ...] = ()
    uneven_dose_pattern_code: str = ""
    single_dose_amount: float | None = None
    single_daily_dose_count: int | None = None
    supplements: tuple[ParsedNsipsDrugSupplement, ...] = ()


@dataclass(frozen=True, slots=True)
class ParsedNsipsRpGroup:
    """NSIPS RP剤グループ。"""

    rp_number: int
    dosage_form_code: str
    usage_name: str
    dispensing_quantity: int
    drugs: tuple[ParsedNsipsDrug, ...]
    dosage_form_name: str = ""
    usage_code: str = ""
    daily_frequency: int | None = None
    usage_supplements: tuple[ParsedNsipsRpUsageSupplement, ...] = ()


@dataclass(frozen=True, slots=True)
class ParsedNsipsPrescription:
    """NSIPS 処方・調剤情報。"""

    institution_name: str
    department_name: str
    prescriber_name: str
    prescription_date: date
    dispensing_date: date
    rp_groups: tuple[ParsedNsipsRpGroup, ...]
    expiration_date: date | None = None
    narcotic_info: ParsedNsipsNarcoticInfo | None = None
    remaining_medication_check_code: str = ""
    refill_total_uses: int | None = None
    remarks: tuple[ParsedNsipsRemark, ...] = ()


@dataclass(frozen=True, slots=True)
class ParsedNsipsBillingPoint:
    """NSIPS 算定点数明細。"""

    code: str
    name: str
    points: int
    category: NsipsBillingPointCategoryLiteral


@dataclass(frozen=True, slots=True)
class ParsedNsipsBilling:
    """NSIPS 算定点数情報。"""

    points: tuple[ParsedNsipsBillingPoint, ...] = ()


@dataclass(frozen=True, slots=True)
class ParsedNsipsPayload:
    """構造化 NSIPS JSON 取込ペイロードの解析結果。"""

    file_name: str
    patient: ParsedNsipsPatient | None = None
    prescription: ParsedNsipsPrescription | None = None
    billing: ParsedNsipsBilling | None = None


class ReceptionParser(Protocol):
    """構造化 NSIPS ペイロードを解析する差し替え可能境界。"""

    def parse(self, payload: str, *, as_of: date) -> ParsedNsipsPayload: ...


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
