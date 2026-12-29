"""患者氏名検索の正規化と検索語値オブジェクトの単体・性質テスト。"""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.medication_history.value_objects import (
    ClinicalProfile,
    PatientNameQuery,
    PatientSex,
    normalize_patient_name_for_search,
)


def test_patient_name_query_normalizes_kana_width_spaces_and_matches() -> None:
    profile = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        full_name="山田　太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date=date(1990, 5, 10),
        sex=PatientSex.MALE,
    )

    assert PatientNameQuery.parse("山田太郎").matches(profile)
    assert PatientNameQuery.parse("　山 田　").matches(profile)
    assert PatientNameQuery.parse("やまだ たろう").matches(profile)
    assert PatientNameQuery.parse("ﾔﾏﾀﾞﾀﾛｳ").matches(profile)
    assert not PatientNameQuery.parse("佐藤").matches(profile)


def test_patient_name_query_boundary_lengths() -> None:
    assert PatientNameQuery.parse("山田").normalized == "山田"
    assert PatientNameQuery.parse("　山　田　").normalized == "山田"
    assert len(PatientNameQuery.parse("あ" * 100).normalized) == 100

    for short in ("", "   ", "山", "　山　"):
        with pytest.raises(DomainValidationError) as exc_info:
            PatientNameQuery.parse(short)
        assert exc_info.value.code == "SEARCH_QUERY_TOO_SHORT"

    with pytest.raises(DomainValidationError):
        PatientNameQuery.parse("あ" * 101)


def test_patient_name_query_matches_ascii_case_insensitively() -> None:
    profile = ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        full_name="John Smith",
        full_name_kana="",
    )

    assert PatientNameQuery.parse("john").matches(profile)
    assert PatientNameQuery.parse("SMITH").matches(profile)


@given(
    text=st.text(
        alphabet=st.characters(categories=("L", "N", "Zs")),
        min_size=0,
        max_size=40,
    )
)
def test_normalize_patient_name_is_idempotent_and_space_invariant(text: str) -> None:
    once = normalize_patient_name_for_search(text)
    assert normalize_patient_name_for_search(once) == once
    assert normalize_patient_name_for_search(f"  {text}　") == once
