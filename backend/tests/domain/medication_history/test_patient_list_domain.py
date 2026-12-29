"""患者一覧の検索・表示順・残薬メモの業務判定を検証する。"""

from datetime import date

import pytest

from app.domain.medication_history.value_objects import (
    ClinicalProfile,
    PatientListSortOrder,
    is_remaining_medication_note_key,
    matches_patient_list_query,
)


def test_patient_list_sort_orders() -> None:
    assert [order.value for order in PatientListSortOrder] == [
        "recent_visit_desc",
        "name_asc",
        "patient_id_asc",
    ]


@pytest.fixture
def profile() -> ClinicalProfile:
    return ClinicalProfile(
        allergies=("保険番号相当の照合対象外の値", "EXT123456"),
        adverse_reactions=(),
        full_name="山田　John",
        full_name_kana="ヤマダ ジョン",
        birth_date=date(1990, 5, 10),
    )


@pytest.mark.parametrize(
    "query",
    ["山", "山 田", "　ＪＯＨＮ　", "やまだ\tじょ", "ﾔﾏﾀﾞ ｼﾞｮﾝ", "", "　\t"],
)
def test_patient_list_query_matches_normalized_names_or_empty(
    profile: ClinicalProfile, query: str
) -> None:
    assert matches_patient_list_query(profile, query)


@pytest.mark.parametrize("query", ["1990-05-10", "1990/05/10", "19900510", "１９９０／０５／１０"])
def test_patient_list_query_matches_full_birth_date(profile: ClinicalProfile, query: str) -> None:
    assert matches_patient_list_query(profile, query)


@pytest.mark.parametrize(
    "query",
    ["保険番号", "EXT123456", "patient-internal-241", "1990", "05-10", "1990/05-10", "1990-05-11"],
)
def test_patient_list_query_excludes_other_fields_and_partial_dates(
    profile: ClinicalProfile, query: str
) -> None:
    assert not matches_patient_list_query(profile, query)


def test_patient_list_query_handles_unset_birth_date() -> None:
    profile = ClinicalProfile(allergies=(), adverse_reactions=(), full_name="山田")

    assert not matches_patient_list_query(profile, "19900510")


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("残薬", True),
        ("Ｓ／Ｏ：残薬の確認", True),
        ("残薬なし", True),
        ("薬剤名", False),
        ("", False),
    ],
)
def test_remaining_medication_note_key_requires_marker(key: str, expected: bool) -> None:
    assert is_remaining_medication_note_key(key) is expected
