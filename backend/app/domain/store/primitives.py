"""店舗コンテキストの Domain Primitive。"""

import re
from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import FiniteFloatPrimitive, NonEmptyString

_MAX_PUBLIC_PROGRAM_NUMBER_LENGTH = 100
_MAX_PUBLIC_PROGRAM_AUTHORITY_LENGTH = 200
_MAX_PHARMACY_RECOGNITION_AUTHORITY_LENGTH = 200
_MAX_STORE_NAME_LENGTH = 120
_MAX_STORE_ADDRESS_LENGTH = 500
_MAX_STORE_SECTION_LENGTH = 200
_MAX_STORE_BRAND_NAME_LENGTH = 120
_MIN_LATITUDE = -90.0
_MAX_LATITUDE = 90.0
_MIN_LONGITUDE = -180.0
_MAX_LONGITUDE = 180.0


def _reject_control_characters(value: str, *, field: str, label: str) -> None:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise DomainValidationError(
            f"{label}に制御文字は使用できません。",
            details={"field": field},
        )


def _validate_bounded_text(value: str, *, max_length: int, field: str, label: str) -> None:
    _reject_control_characters(value, field=field, label=label)
    if len(value) > max_length:
        raise DomainValidationError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field, "max_length": max_length},
        )


@dataclass(frozen=True, slots=True)
class StoreName(NonEmptyString):
    """店舗名を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_STORE_NAME_LENGTH,
            field="name",
            label="店舗名",
        )


@dataclass(frozen=True, slots=True)
class StoreAddress(NonEmptyString):
    """物理拠点の所在地を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_STORE_ADDRESS_LENGTH,
            field="address",
            label="住所",
        )


@dataclass(frozen=True, slots=True)
class StoreBuildingSection(NonEmptyString):
    """物理拠点の区画・建物名・階数を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_STORE_SECTION_LENGTH,
            field="section",
            label="区画",
        )


@dataclass(frozen=True, slots=True)
class Latitude(FiniteFloatPrimitive):
    """物理拠点の緯度（-90.0 〜 90.0）を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        if not (_MIN_LATITUDE <= self.value <= _MAX_LATITUDE):
            raise DomainValidationError(
                "緯度は -90.0 以上 90.0 以下で指定してください。",
                details={"field": "latitude"},
            )


@dataclass(frozen=True, slots=True)
class Longitude(FiniteFloatPrimitive):
    """物理拠点の経度（-180.0 〜 180.0）を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        if not (_MIN_LONGITUDE <= self.value <= _MAX_LONGITUDE):
            raise DomainValidationError(
                "経度は -180.0 以上 180.0 以下で指定してください。",
                details={"field": "longitude"},
            )


@dataclass(frozen=True, slots=True)
class StoreBrandName(NonEmptyString):
    """店舗に割り当てる屋号・ブランド名を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_STORE_BRAND_NAME_LENGTH,
            field="brand_name",
            label="屋号・ブランド名",
        )


@dataclass(frozen=True, slots=True)
class PublicProgramDesignationNumber(NonEmptyString):
    """公費・労災・介護指定の指定番号を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_PUBLIC_PROGRAM_NUMBER_LENGTH,
            field="number",
            label="指定番号",
        )


@dataclass(frozen=True, slots=True)
class PublicProgramAuthority(NonEmptyString):
    """指定を行った行政機関等の根拠機関名を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_PUBLIC_PROGRAM_AUTHORITY_LENGTH,
            field="authority",
            label="根拠機関",
        )


@dataclass(frozen=True, slots=True)
class PharmacyRecognitionAuthority(NonEmptyString):
    """薬局認定を行った認定機関名を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _validate_bounded_text(
            self.value,
            max_length=_MAX_PHARMACY_RECOGNITION_AUTHORITY_LENGTH,
            field="authority",
            label="認定機関",
        )


@dataclass(frozen=True, slots=True)
class InsurancePharmacyCode:
    """先頭ゼロを保持する都道府県・点数表区分・機関コード。"""

    prefecture: str
    fee_schedule: str
    institution: str

    def __post_init__(self) -> None:
        for name, value, length in (
            ("prefecture", self.prefecture, 2),
            ("fee_schedule", self.fee_schedule, 1),
            ("institution", self.institution, 7),
        ):
            if re.fullmatch(rf"[0-9]{{{length}}}", value) is None:
                raise DomainValidationError(
                    "保険薬局コードの各区分を所定の桁数の数字で指定してください。",
                    details={"field": name, "length": length},
                )

    @property
    def value(self) -> str:
        """レセプト等に渡す10桁コードを返す。"""
        return self.prefecture + self.fee_schedule + self.institution
