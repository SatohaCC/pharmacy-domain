"""NSIPS 電子処方箋・JAMI 別表コード Enum の単体テスト（AC-01 / INV-T1）。"""

from enum import IntEnum, StrEnum
from pathlib import Path

import pytest

from app.domain.nsips.value_objects import (
    BillingPointCategory,
    CopayCategoryCode,
    DosageFormCategory,
    DrugInfoCategory,
    GenderCode,
    GenderEnum,
    InsuranceTypeCode,
    InsuredType,
    MedicalScoreType,
    MedicineCodeType,
    MedicineSupplementCategory,
    RemarkTypeCategory,
    ResidualDrugAction,
    UsageSupplementCategory,
    WorkReasonCode,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_GLOSSARY_PATH = _REPO_ROOT / "docs" / "pharmacy" / "05-pharmaceutical-care" / "glossary.md"

_EXPECTED_ENUM_NAMES = (
    "GenderEnum",
    "BillingPointCategory",
    "DrugInfoCategory",
    "MedicalScoreType",
    "GenderCode",
    "CopayCategoryCode",
    "InsuranceTypeCode",
    "InsuredType",
    "WorkReasonCode",
    "ResidualDrugAction",
    "RemarkTypeCategory",
    "DosageFormCategory",
    "UsageSupplementCategory",
    "MedicineCodeType",
    "MedicineSupplementCategory",
)


def test_str_enums_match_specification() -> None:
    """3 種 StrEnum が仕様書 6.1 節の値定義と一致する。"""
    assert issubclass(GenderEnum, StrEnum)
    assert issubclass(BillingPointCategory, StrEnum)
    assert issubclass(DrugInfoCategory, StrEnum)

    assert [member.value for member in GenderEnum] == ["male", "female", "unknown"]
    assert [member.value for member in BillingPointCategory] == ["base", "addition"]
    assert [member.value for member in DrugInfoCategory] == ["drug", "medical_material"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("drug", DrugInfoCategory.DRUG),
        ("medical_material", DrugInfoCategory.MEDICAL_MATERIAL),
        (DrugInfoCategory.MEDICAL_MATERIAL, DrugInfoCategory.MEDICAL_MATERIAL),
        ("unknown", DrugInfoCategory.DRUG),
        ("", DrugInfoCategory.DRUG),
        (None, DrugInfoCategory.DRUG),
        ("DRUG", DrugInfoCategory.DRUG),
    ],
)
def test_drug_info_category_from_code_fallbacks_to_drug(
    raw: str | DrugInfoCategory | None,
    expected: DrugInfoCategory,
) -> None:
    """DrugInfoCategory.from_code は未知値・空・None を 'drug' へフォールバックする。"""
    assert DrugInfoCategory.from_code(raw) is expected


def test_int_enums_match_specification_tables() -> None:
    """別表 1/5/6/7/8/9/11/12/13/14/15/16 の 12 種 IntEnum が仕様書 6.2 節と一致する。"""
    expected_tables: list[tuple[type[IntEnum], list[int]]] = [
        (MedicalScoreType, [1, 3]),
        (GenderCode, [1, 2]),
        (CopayCategoryCode, [1, 2, 3, 5]),
        (InsuranceTypeCode, [1, 2, 7]),
        (InsuredType, [1, 2]),
        (WorkReasonCode, [1, 2, 3]),
        (ResidualDrugAction, [1, 2]),
        (RemarkTypeCategory, [1, 2]),
        (DosageFormCategory, [1, 2, 3, 4, 5, 6, 9]),
        (UsageSupplementCategory, [1, 2, 3, 4, 5, 6, 7, 8, 9]),
        (MedicineCodeType, [1, 2, 4, 6, 7]),
        (MedicineSupplementCategory, [1, 2, 3, 4, 5, 6, 7, 8]),
    ]
    for enum_cls, expected_values in expected_tables:
        assert issubclass(enum_cls, IntEnum)
        assert [int(member) for member in enum_cls] == expected_values


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1, MedicalScoreType.MEDICAL),
        (3, MedicalScoreType.DENTAL),
        ("3", MedicalScoreType.DENTAL),
        (MedicalScoreType.DENTAL, MedicalScoreType.DENTAL),
        (2, MedicalScoreType.MEDICAL),
        (99, MedicalScoreType.MEDICAL),
        ("invalid", MedicalScoreType.MEDICAL),
        (None, MedicalScoreType.MEDICAL),
        (True, MedicalScoreType.MEDICAL),
        (False, MedicalScoreType.MEDICAL),
    ],
)
def test_medical_score_type_from_code_fallbacks_to_1(
    raw: int | str | MedicalScoreType | None,
    expected: MedicalScoreType,
) -> None:
    """MedicalScoreType.from_code は未知値・変換不能・bool を 1（医科）へフォールバックする。"""
    assert MedicalScoreType.from_code(raw) is expected


def test_medical_score_type_from_code_rejects_float_truncation() -> None:
    """実行時に float が渡されても切り捨てず 1（医科）へフォールバックする。"""
    assert MedicalScoreType.from_code(3.9) is MedicalScoreType.MEDICAL  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1, GenderCode.MALE),
        (2, GenderCode.FEMALE),
        ("2", GenderCode.FEMALE),
        (GenderCode.FEMALE, GenderCode.FEMALE),
        (0, GenderCode.MALE),
        (9, GenderCode.MALE),
        ("0_2", GenderCode.MALE),
        (" 2", GenderCode.MALE),
        ("+2", GenderCode.MALE),
        ("unknown", GenderCode.MALE),
        (None, GenderCode.MALE),
        (True, GenderCode.MALE),
        (False, GenderCode.MALE),
    ],
)
def test_gender_code_from_code_fallbacks_to_1(
    raw: int | str | GenderCode | None,
    expected: GenderCode,
) -> None:
    """GenderCode.from_code は未知値・変換不能・bool を 1（男）へフォールバックする。"""
    assert GenderCode.from_code(raw) is expected


def test_nsips_enums_are_registered_in_glossary() -> None:
    """追加した 15 種 Enum が 05-pharmaceutical-care 用語集へ登録されている。"""
    glossary_text = _GLOSSARY_PATH.read_text(encoding="utf-8")
    for enum_name in _EXPECTED_ENUM_NAMES:
        assert f"`{enum_name}`" in glossary_text, (
            f"{enum_name} が docs/pharmacy/05-pharmaceutical-care/glossary.md に未登録です。"
        )
