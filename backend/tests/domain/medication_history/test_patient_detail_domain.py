"""患者詳細プロフィール項目と JST 暦日年齢のドメイン不変条件を検証する。"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.medication_history.value_objects import ClinicalProfile, PatientSex
from app.domain.store.value_objects import JAPAN_TIME


def test_clinical_profile_accepts_valid_detail_boundaries() -> None:
    """公開参照キー・身長・体重・住所・電話番号・版番号の有効境界を受け入れる。"""
    minimal = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        public_ref="pat_0123456789ab",
        height_cm=Decimal("0.1"),
        weight_kg=Decimal("0.1"),
        address="",
        phone="",
        version=1,
    )
    maximal = ClinicalProfile(
        allergies=("ペニシリン",),
        adverse_reactions=("発疹",),
        full_name="山田 太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date=date(1990, 1, 15),
        sex=PatientSex.MALE,
        public_ref="pat_abcdef012345",
        height_cm=Decimal("300.0"),
        weight_kg=Decimal("500.0"),
        address="あ" * 255,
        phone="0" * 30,
        version=42,
    )
    integer_values = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        height_cm=Decimal("170"),
        weight_kg=Decimal("65"),
    )

    assert minimal.public_ref == "pat_0123456789ab"
    assert minimal.height_cm == Decimal("0.1")
    assert minimal.weight_kg == Decimal("0.1")
    assert minimal.version == 1
    assert maximal.height_cm == Decimal("300.0")
    assert maximal.weight_kg == Decimal("500.0")
    assert len(maximal.address) == 255
    assert len(maximal.phone) == 30
    assert maximal.version == 42
    assert integer_values.public_ref == ""
    assert integer_values.height_cm == Decimal("170")
    assert integer_values.weight_kg == Decimal("65")
    assert integer_values.version == 1


@pytest.mark.parametrize(
    "invalid_height",
    [
        Decimal("0"),
        Decimal("0.0"),
        Decimal("-0.1"),
        Decimal("300.1"),
        Decimal("170.12"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_clinical_profile_rejects_invalid_height_cm(invalid_height: Decimal) -> None:
    """身長が 0 以下・300.0 超過・小数2桁以上・非有限値のとき拒否する。"""
    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            height_cm=invalid_height,
        )


@pytest.mark.parametrize(
    "invalid_weight",
    [
        Decimal("0"),
        Decimal("0.0"),
        Decimal("-0.1"),
        Decimal("500.1"),
        Decimal("65.25"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_clinical_profile_rejects_invalid_weight_kg(invalid_weight: Decimal) -> None:
    """体重が 0 以下・500.0 超過・小数2桁以上・非有限値のとき拒否する。"""
    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            weight_kg=invalid_weight,
        )


def test_clinical_profile_rejects_overlong_address_and_phone() -> None:
    """住所が 255 文字超過、または電話番号が 30 文字超過のとき拒否する。"""
    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            address="あ" * 256,
        )

    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            phone="0" * 31,
        )


@pytest.mark.parametrize("invalid_version", [0, -1, True])
def test_clinical_profile_rejects_invalid_version(invalid_version: int) -> None:
    """楽観的排他用の版番号が 1 未満または真偽値のとき拒否する。"""
    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            version=invalid_version,
        )


@pytest.mark.parametrize(
    "invalid_ref",
    [
        "pat_123",
        "cev_0123456789ab",
        "PAT_0123456789ab",
        "pat_0123456789ag",
        "pat_0123456789abc",
        "patient-1",
    ],
)
def test_clinical_profile_rejects_invalid_public_ref(invalid_ref: str) -> None:
    """患者公開参照キーが pat_ + 小文字12桁16進数でないとき拒否する。"""
    with pytest.raises(DomainValidationError):
        ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            public_ref=invalid_ref,
        )


def test_clinical_profile_age_on_jst_calendar_boundaries() -> None:
    """満年齢が JST 暦日の誕生日境界・うるう日・未来生年月日を正しく判定する。"""
    profile = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        birth_date=date(1990, 1, 15),
    )
    just_before_jst_midnight = datetime(2027, 1, 14, 14, 59, 59, tzinfo=UTC)
    exact_jst_midnight = datetime(2027, 1, 14, 15, 0, 0, tzinfo=UTC)

    assert profile.age_on(just_before_jst_midnight.astimezone(JAPAN_TIME).date()) == 36
    assert profile.age_on(exact_jst_midnight.astimezone(JAPAN_TIME).date()) == 37
    assert profile.age_on(date(1990, 1, 14)) is None

    leap_profile = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        birth_date=date(1996, 2, 29),
    )
    assert leap_profile.age_on(date(2027, 2, 28)) == 30
    assert leap_profile.age_on(date(2027, 3, 1)) == 31
    assert leap_profile.age_on(date(2028, 2, 29)) == 32

    unset_profile = ClinicalProfile(allergies=(), adverse_reactions=(), birth_date=None)
    assert unset_profile.age_on(date(2027, 1, 15)) is None
