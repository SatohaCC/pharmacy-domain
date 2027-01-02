"""NSIPS 取込台帳・電子処方箋/JAMI 別表コード・構造化ペイロードのドメイン値オブジェクト。"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum, StrEnum
from typing import Self

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.nsips.primitives import NsipsInsuranceNumber, NsipsInsuranceSymbol

_MIN_DATE_OF_BIRTH = date(1900, 1, 1)
_KANA_PATTERN = re.compile(r"^[ァ-ヴー ]+$")
_DIGITS_ONLY_PATTERN = re.compile(r"^[0-9]+$")
_MAX_PATIENT_NAME_LENGTH = 100
_MAX_PATIENT_ADDRESS_LENGTH = 255
_MAX_DRUG_FIELD_LENGTH = 120
_MAX_UNEVEN_DOSES = 5
_MIN_RP_NUMBER = 1
_MAX_RP_NUMBER = 999


class NsipsOperation(StrEnum):
    """NSIPS ファイル名先頭 1 文字から判定される正規化済み操作種別。"""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class NsipsImportStatus(StrEnum):
    """NSIPS 取込台帳の処理状態。"""

    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"


class GenderEnum(StrEnum):
    """NSIPS 患者性別区分。"""

    MALE = "male"
    FEMALE = "female"
    UNKNOWN = "unknown"


class BillingPointCategory(StrEnum):
    """NSIPS 算定点数区分。"""

    BASE = "base"
    ADDITION = "addition"


class DrugInfoCategory(StrEnum):
    """NSIPS 薬品情報区分（未知値は drug へフォールバック）。"""

    DRUG = "drug"
    MEDICAL_MATERIAL = "medical_material"

    @classmethod
    def from_code(cls, value: str | Self | None) -> Self:
        """文字列または自身を変換し、未知値・None は drug へフォールバックする。"""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                return cls.DRUG
        return cls.DRUG


def _parse_int_code(value: object) -> int | None:
    """整数または半角数字のみの文字列を int へ変換する（bool・float・記号付き等は None）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and _DIGITS_ONLY_PATTERN.fullmatch(value) is not None:
        return int(value)
    return None


class MedicalScoreType(IntEnum):
    """別表1: 診療報酬点数表区分（未知値は 1: 医科 へフォールバック）。"""

    MEDICAL = 1
    DENTAL = 3

    @classmethod
    def from_code(cls, value: int | str | Self | None) -> Self:
        """コード値を変換し、未知値は 1（医科）へフォールバックする。"""
        if isinstance(value, cls):
            return value
        code = _parse_int_code(value)
        if code is None:
            return cls.MEDICAL
        try:
            return cls(code)
        except ValueError:
            return cls.MEDICAL


class GenderCode(IntEnum):
    """別表5: 性別コード（未知値は 1: 男 へフォールバック）。"""

    MALE = 1
    FEMALE = 2

    @classmethod
    def from_code(cls, value: int | str | Self | None) -> Self:
        """コード値を変換し、未知値は 1（男）へフォールバックする。"""
        if isinstance(value, cls):
            return value
        code = _parse_int_code(value)
        if code is None:
            return cls.MALE
        try:
            return cls(code)
        except ValueError:
            return cls.MALE


class CopayCategoryCode(IntEnum):
    """別表6: 一部負担金区分コード。"""

    ELDERLY_GENERAL = 1
    ELDERLY_70_PERCENT = 2
    UNDER_6 = 3
    ELDERLY_80_PERCENT = 5


class InsuranceTypeCode(IntEnum):
    """別表7: 保険種別コード。"""

    MEDICAL_OR_PUBLIC = 1
    NATIONAL_HEALTH = 2
    LATE_ELDERLY = 7


class InsuredType(IntEnum):
    """別表8: 被保険者／被扶養者区分。"""

    INSURED = 1
    DEPENDENT = 2


class WorkReasonCode(IntEnum):
    """別表9: 職務上事由コード。"""

    ON_DUTY = 1
    WITHIN_3M_AFTER_DISEMBARK = 2
    COMMUTING = 3


class ResidualDrugAction(IntEnum):
    """別表11: 残薬確認対応フラグ。"""

    DISPENSE_AFTER_INQUIRY = 1
    PROVIDE_INFO = 2


class RemarkTypeCategory(IntEnum):
    """別表12: 処方箋備考種別コード。"""

    ONE_DOSE_PACK = 1
    CRUSHING = 2


class DosageFormCategory(IntEnum):
    """別表13: 剤形区分コード。"""

    INTERNAL = 1
    AS_NEEDED = 2
    EXTERNAL = 3
    INTERNAL_DROPS = 4
    INJECTION = 5
    MEDICAL_MATERIAL = 6
    UNKNOWN = 9


class UsageSupplementCategory(IntEnum):
    """別表14: 用法補足区分コード。"""

    TAPER = 1
    ONE_DOSE_PACK = 2
    EVERY_OTHER_DAY = 3
    CRUSHING = 4
    USAGE_CONTINUATION = 5
    BODY_SITE = 6
    SINGLE_DOSE = 7
    JAMI_SUPPLEMENTARY_USAGE = 8
    JAMI_BODY_SITE = 9


class MedicineCodeType(IntEnum):
    """別表15: 薬品コード種別。"""

    HOT = 1
    RECEIPT_CODE = 2
    YJ = 4
    JAN = 6
    GENERIC_NAME = 7


class MedicineSupplementCategory(IntEnum):
    """別表16: 薬品補足区分コード。"""

    ONE_DOSE_PACK = 1
    CRUSHING = 2
    NO_GENERIC_SUBSTITUTION = 3
    NO_FORM_CHANGE = 4
    NO_STRENGTH_CHANGE = 5
    NO_FORM_OR_STRENGTH_CHANGE = 6
    JAMI_SUPPLEMENTARY_USAGE = 7
    BRAND_REQUESTED_BY_PATIENT = 8


@dataclass(frozen=True, slots=True)
class NsipsPatient:
    """NSIPS 患者・保険情報（正規化済みドメイン値オブジェクト）。"""

    insurance_symbol: str
    insurance_number: str
    name: str
    kana: str
    date_of_birth: date
    sex: GenderEnum
    address: str
    local_patient_number: str = ""

    def __post_init__(self) -> None:
        if (
            not isinstance(self.insurance_symbol, str)
            or NsipsInsuranceSymbol.parse(self.insurance_symbol).value != self.insurance_symbol
        ):
            raise DomainValidationError("保険記号は正規化済みの値で指定してください。")
        if (
            not isinstance(self.insurance_number, str)
            or not self.insurance_number.strip()
            or NsipsInsuranceNumber.parse(self.insurance_number).value != self.insurance_number
        ):
            raise DomainValidationError("保険番号は正規化済みの非空値で指定してください。")
        if not isinstance(self.name, str) or not self.name.strip():
            raise DomainValidationError("患者氏名は空にできません。")
        if len(self.name) > _MAX_PATIENT_NAME_LENGTH:
            raise DomainValidationError("患者氏名は100文字以内で指定してください。")
        if (
            not isinstance(self.kana, str)
            or not self.kana.strip()
            or _KANA_PATTERN.fullmatch(self.kana) is None
        ):
            raise DomainValidationError(
                "患者氏名カナは全角カタカナと半角スペースのみで指定してください。"
            )
        if not isinstance(self.address, str) or not self.address.strip():
            raise DomainValidationError("患者住所は空にできません。")
        if len(self.address) > _MAX_PATIENT_ADDRESS_LENGTH:
            raise DomainValidationError("患者住所は255文字以内で指定してください。")
        if (
            not isinstance(self.date_of_birth, date)
            or isinstance(self.date_of_birth, datetime)
            or self.date_of_birth < _MIN_DATE_OF_BIRTH
        ):
            raise DomainValidationError("生年月日は1900-01-01以降の日付で指定してください。")
        if not isinstance(self.sex, GenderEnum):
            raise DomainValidationError("性別区分が正しくありません。")

    def validate_as_of(self, as_of: date) -> None:
        """基準日 as_of に対して生年月日が未来日でないことを検証する。"""
        if not isinstance(as_of, date) or isinstance(as_of, datetime):
            raise DomainValidationError("基準日は日付で指定してください。")
        if self.date_of_birth > as_of:
            raise DomainValidationError("生年月日に未来日は指定できません。")

    @classmethod
    def create(
        cls,
        *,
        insurance_symbol: str,
        insurance_number: str,
        name: str,
        kana: str,
        date_of_birth: date,
        sex: GenderEnum,
        address: str,
        as_of: date,
        local_patient_number: str = "",
    ) -> Self:
        """保険記号・番号を正規化し、基準日 as_of に対する未来日検証付きで生成する。"""
        normalized_symbol = NsipsInsuranceSymbol.parse(insurance_symbol).value
        normalized_number = NsipsInsuranceNumber.parse(insurance_number).value
        patient = cls(
            insurance_symbol=normalized_symbol,
            insurance_number=normalized_number,
            name=name,
            kana=kana,
            date_of_birth=date_of_birth,
            sex=sex,
            address=address,
            local_patient_number=local_patient_number,
        )
        patient.validate_as_of(as_of)
        return patient


@dataclass(frozen=True, slots=True)
class NsipsNarcoticInfo:
    """NSIPS 麻薬施用レコード。"""

    license_number: str
    patient_address: str
    patient_phone: str


@dataclass(frozen=True, slots=True)
class NsipsRemark:
    """NSIPS 処方箋備考。"""

    sequence_number: int
    text: str
    remark_type_code: str = ""


@dataclass(frozen=True, slots=True)
class NsipsRpUsageSupplement:
    """NSIPS 用法補足情報（一包化・粉砕・部位等）。"""

    category_code: str
    text: str
    supplementary_usage_code: str = ""
    body_site_code: str = ""


@dataclass(frozen=True, slots=True)
class NsipsDrugSupplement:
    """NSIPS 薬品補足情報（後発品変更不可等）。"""

    category_code: str
    text: str
    supplementary_usage_code: str = ""


@dataclass(frozen=True, slots=True)
class NsipsDrug:
    """NSIPS 薬品明細。"""

    drug_code: str
    drug_name: str
    dosage: str
    days_supply: int
    yj_code: str = ""
    info_category: DrugInfoCategory = DrugInfoCategory.DRUG
    drug_code_type: str = ""
    dosage_quantity: float | None = None
    dosage_unit: str = ""
    is_potency: bool = False
    unit_conversion_factor: float | None = None
    uneven_doses: tuple[float | None, ...] = ()
    uneven_dose_pattern_code: str = ""
    single_dose_amount: float | None = None
    single_daily_dose_count: int | None = None
    supplements: tuple[NsipsDrugSupplement, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.drug_name, str) or not self.drug_name.strip():
            raise DomainValidationError("薬品名は空にできません。")
        if len(self.drug_name) > _MAX_DRUG_FIELD_LENGTH:
            raise DomainValidationError("薬品名は120文字以内で指定してください。")
        if not isinstance(self.drug_code, str) or len(self.drug_code) > _MAX_DRUG_FIELD_LENGTH:
            raise DomainValidationError("薬品コードは120文字以内で指定してください。")
        if not isinstance(self.dosage, str) or len(self.dosage) > _MAX_DRUG_FIELD_LENGTH:
            raise DomainValidationError("用法・用量は120文字以内で指定してください。")
        if not isinstance(self.uneven_doses, tuple):
            object.__setattr__(self, "uneven_doses", tuple(self.uneven_doses))
        if not isinstance(self.supplements, tuple):
            object.__setattr__(self, "supplements", tuple(self.supplements))
        if len(self.uneven_doses) > _MAX_UNEVEN_DOSES:
            raise DomainValidationError("不均等服用量は5要素以内で指定してください。")

    @classmethod
    def create(
        cls,
        *,
        drug_code: str,
        drug_name: str,
        dosage: str,
        days_supply: int,
        yj_code: str = "",
        info_category: DrugInfoCategory | str | None = DrugInfoCategory.DRUG,
        drug_code_type: str = "",
        dosage_quantity: float | None = None,
        dosage_unit: str = "",
        is_potency: bool = False,
        unit_conversion_factor: float | None = None,
        uneven_doses: Sequence[float | None] = (),
        uneven_dose_pattern_code: str = "",
        single_dose_amount: float | None = None,
        single_daily_dose_count: int | None = None,
        supplements: Sequence[NsipsDrugSupplement] = (),
    ) -> Self:
        """uneven_doses を5要素に切り詰め、未知の info_category を変換して生成する。"""
        return cls(
            drug_code=drug_code,
            drug_name=drug_name,
            dosage=dosage,
            days_supply=days_supply,
            yj_code=yj_code,
            info_category=DrugInfoCategory.from_code(info_category),
            drug_code_type=drug_code_type,
            dosage_quantity=dosage_quantity,
            dosage_unit=dosage_unit,
            is_potency=is_potency,
            unit_conversion_factor=unit_conversion_factor,
            uneven_doses=tuple(uneven_doses[:_MAX_UNEVEN_DOSES]),
            uneven_dose_pattern_code=uneven_dose_pattern_code,
            single_dose_amount=single_dose_amount,
            single_daily_dose_count=single_daily_dose_count,
            supplements=tuple(supplements),
        )


@dataclass(frozen=True, slots=True)
class NsipsRpGroup:
    """NSIPS RP剤グループ（1〜999）。"""

    rp_number: int
    dosage_form_code: str
    usage_name: str
    dispensing_quantity: int
    drugs: tuple[NsipsDrug, ...]
    dosage_form_name: str = ""
    usage_code: str = ""
    daily_frequency: int | None = None
    usage_supplements: tuple[NsipsRpUsageSupplement, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.drugs, tuple):
            object.__setattr__(self, "drugs", tuple(self.drugs))
        if not isinstance(self.usage_supplements, tuple):
            object.__setattr__(self, "usage_supplements", tuple(self.usage_supplements))
        if (
            isinstance(self.rp_number, bool)
            or not isinstance(self.rp_number, int)
            or not (_MIN_RP_NUMBER <= self.rp_number <= _MAX_RP_NUMBER)
        ):
            raise DomainValidationError("RP番号は1から999の整数で指定してください。")


@dataclass(frozen=True, slots=True)
class NsipsPrescription:
    """NSIPS 処方・調剤情報。"""

    institution_name: str
    department_name: str
    prescriber_name: str
    prescription_date: date
    dispensing_date: date
    rp_groups: tuple[NsipsRpGroup, ...]
    expiration_date: date | None = None
    narcotic_info: NsipsNarcoticInfo | None = None
    remaining_medication_check_code: str = ""
    refill_total_uses: int | None = None
    remarks: tuple[NsipsRemark, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.rp_groups, tuple):
            object.__setattr__(self, "rp_groups", tuple(self.rp_groups))
        if not isinstance(self.remarks, tuple):
            object.__setattr__(self, "remarks", tuple(self.remarks))


@dataclass(frozen=True, slots=True)
class NsipsBillingPoint:
    """NSIPS 算定点数明細。"""

    code: str
    name: str
    points: int
    category: BillingPointCategory


@dataclass(frozen=True, slots=True)
class NsipsBilling:
    """NSIPS 算定点数情報。"""

    points: tuple[NsipsBillingPoint, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.points, tuple):
            object.__setattr__(self, "points", tuple(self.points))
