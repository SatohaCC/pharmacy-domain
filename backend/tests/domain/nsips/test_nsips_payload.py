"""NSIPS 構造化ペイロード型（patient/prescription/rp_groups/drugs/billing）の単体テスト。

対象: AC-02 / AC-03 および INV-E3 / INV-D1 / INV-T1。
"""

from datetime import UTC, date, datetime

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.nsips.primitives import NsipsInsuranceNumber, NsipsInsuranceSymbol
from app.domain.nsips.value_objects import (
    BillingPointCategory,
    DrugInfoCategory,
    GenderEnum,
    NsipsBilling,
    NsipsBillingPoint,
    NsipsDrug,
    NsipsDrugSupplement,
    NsipsNarcoticInfo,
    NsipsPatient,
    NsipsPrescription,
    NsipsRemark,
    NsipsRpGroup,
    NsipsRpUsageSupplement,
)

_AS_OF = date(2026, 7, 22)


def _create_valid_patient(**overrides: object) -> NsipsPatient:
    defaults: dict[str, object] = {
        "insurance_symbol": "１２３Ａ",
        "insurance_number": " ５６７ ８９０　",
        "name": "山田 太郎",
        "kana": "ヤマダ タロウ",
        "date_of_birth": date(1980, 4, 1),
        "sex": GenderEnum.MALE,
        "address": "東京都千代田区千代田1-1",
        "local_patient_number": "P000123",
        "as_of": _AS_OF,
    }
    defaults.update(overrides)
    return NsipsPatient.create(**defaults)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("   ", ""),
        (" １２３ＡＢｚ　", "123ABz"),
        ("12-34", "12-34"),
    ],
)
def test_insurance_symbol_normalizes_fullwidth_and_allows_empty(
    raw: str,
    expected: str,
) -> None:
    """insurance_symbol は全角英数字→半角・trim され、空文字を許容する。"""
    assert NsipsInsuranceSymbol.parse(raw).value == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("５６７８９０", "567890"),
        (" １２３ ４５６　７ ", "1234567"),
        ("00123", "00123"),
    ],
)
def test_insurance_number_normalizes_fullwidth_digits_and_strips_spaces(
    raw: str,
    expected: str,
) -> None:
    """insurance_number は全角数字→半角・空白除去される。"""
    assert NsipsInsuranceNumber.parse(raw).value == expected


@pytest.mark.parametrize("invalid_number", ["", "   ", "\u3000"])
def test_insurance_number_rejects_empty(invalid_number: str) -> None:
    """insurance_number は空文字・空白のみを拒否する。"""
    with pytest.raises(DomainValidationError):
        NsipsInsuranceNumber.parse(invalid_number)


def test_patient_create_normalizes_symbol_and_number_and_allows_empty_symbol() -> None:
    """NsipsPatient.create は記号/番号を正規化し、空記号を許容する。"""
    patient = _create_valid_patient(insurance_symbol="  ")
    assert patient.insurance_symbol == ""
    assert patient.insurance_number == "567890"
    assert patient.name == "山田 太郎"
    assert patient.kana == "ヤマダ タロウ"
    assert patient.sex is GenderEnum.MALE


@pytest.mark.parametrize("invalid_name", ["", "   ", "あ" * 101])
def test_patient_rejects_empty_or_too_long_name(invalid_name: str) -> None:
    """name は空・空白のみ・101文字以上を拒否する。"""
    with pytest.raises(DomainValidationError):
        _create_valid_patient(name=invalid_name)


def test_patient_accepts_name_of_exact_max_length_100() -> None:
    """name は100文字ちょうどを許容する。"""
    patient = _create_valid_patient(name="あ" * 100)
    assert len(patient.name) == 100


@pytest.mark.parametrize("invalid_address", ["", "   ", "東" * 256])
def test_patient_rejects_empty_or_too_long_address(invalid_address: str) -> None:
    """address は空・空白のみ・256文字以上を拒否する。"""
    with pytest.raises(DomainValidationError):
        _create_valid_patient(address=invalid_address)


def test_patient_accepts_address_of_exact_max_length_255() -> None:
    """address は255文字ちょうどを許容する。"""
    patient = _create_valid_patient(address="東" * 255)
    assert len(patient.address) == 255


@pytest.mark.parametrize(
    "valid_kana",
    [
        "ヤマダ タロウ",
        "ァヴー",
        "サトウ ハナコ",
    ],
)
def test_patient_accepts_valid_fullwidth_katakana(valid_kana: str) -> None:
    """kana は全角カタカナ＋半角スペースのみを許容する。"""
    assert _create_valid_patient(kana=valid_kana).kana == valid_kana


@pytest.mark.parametrize(
    "invalid_kana",
    [
        "",
        "   ",  # 半角スペースのみ不可
        "やまだ たろう",
        "ヤマダ　タロウ",  # 全角スペース不可
        "YAMADA TARO",
        "山田 太郎",
        "ヤマダ1",
    ],
)
def test_patient_rejects_invalid_kana(invalid_kana: str) -> None:
    """kana は全角カタカナ＋半角スペース以外を拒否する。"""
    with pytest.raises(DomainValidationError):
        _create_valid_patient(kana=invalid_kana)


def test_patient_date_of_birth_boundaries() -> None:
    """生年月日は 1900-01-01 <= date_of_birth <= as_of の境界等号を含む（INV-E3 / INV-D1）。"""
    assert _create_valid_patient(date_of_birth=date(1900, 1, 1)).date_of_birth == date(1900, 1, 1)
    assert _create_valid_patient(date_of_birth=_AS_OF).date_of_birth == _AS_OF

    with pytest.raises(DomainValidationError):
        _create_valid_patient(date_of_birth=date(1899, 12, 31))

    with pytest.raises(DomainValidationError):
        _create_valid_patient(date_of_birth=date(2026, 7, 23))

    # datetime は date のサブクラスだが DomainValidationError で拒否する
    with pytest.raises(DomainValidationError):
        _create_valid_patient(date_of_birth=datetime(2000, 1, 1, tzinfo=UTC))
    with pytest.raises(DomainValidationError):
        _create_valid_patient(as_of=datetime(2026, 7, 22, tzinfo=UTC))


def test_patient_rejects_empty_insurance_number() -> None:
    """NsipsPatient.create / 直接構築のどちらでも空の insurance_number を拒否する。"""
    with pytest.raises(DomainValidationError):
        _create_valid_patient(insurance_number="   ")
    with pytest.raises(DomainValidationError):
        NsipsPatient(
            insurance_symbol="",
            insurance_number="",
            name="山田 太郎",
            kana="ヤマダ タロウ",
            date_of_birth=date(1980, 4, 1),
            sex=GenderEnum.MALE,
            address="東京都千代田区千代田1-1",
        )


@pytest.mark.parametrize(
    ("symbol", "number"),
    [
        ("１２３", "567890"),
        (" 123 ", "567890"),
        ("", "５６７８９０"),
        ("", "567 890"),
    ],
)
def test_patient_direct_init_rejects_unnormalized_symbol_or_number(
    symbol: str,
    number: str,
) -> None:
    """直接構築で未正規化の記号・番号が渡された場合は DomainValidationError で拒否する。"""
    with pytest.raises(DomainValidationError):
        NsipsPatient(
            insurance_symbol=symbol,
            insurance_number=number,
            name="山田 太郎",
            kana="ヤマダ タロウ",
            date_of_birth=date(1980, 4, 1),
            sex=GenderEnum.MALE,
            address="東京都千代田区千代田1-1",
        )


def test_structured_vos_coerce_list_collections_to_tuple() -> None:
    """直接構築で list が渡されても不変な tuple へ変換される。"""
    drug_supp = NsipsDrugSupplement(category_code="3", text="後発品変更不可")
    drug = NsipsDrug(
        drug_code="620000001",
        drug_name="アムロジピン錠5mg",
        dosage="1錠",
        days_supply=14,
        uneven_doses=[1.0, 2.0],  # type: ignore[arg-type]
        supplements=[drug_supp],  # type: ignore[arg-type]
    )
    usage_supp = NsipsRpUsageSupplement(category_code="2", text="一包化")
    rp_group = NsipsRpGroup(
        rp_number=1,
        dosage_form_code="1",
        usage_name="1日3回 毎食後",
        dispensing_quantity=14,
        drugs=[drug],  # type: ignore[arg-type]
        usage_supplements=[usage_supp],  # type: ignore[arg-type]
    )
    remark = NsipsRemark(sequence_number=1, text="一包化希望")
    prescription = NsipsPrescription(
        institution_name="サンプル内科クリニック",
        department_name="内科",
        prescriber_name="佐藤 花子",
        prescription_date=date(2026, 7, 22),
        dispensing_date=date(2026, 7, 22),
        rp_groups=[rp_group],  # type: ignore[arg-type]
        remarks=[remark],  # type: ignore[arg-type]
    )
    point = NsipsBillingPoint(
        code="410000010",
        name="調剤基本料1",
        points=45,
        category=BillingPointCategory.BASE,
    )
    billing = NsipsBilling(points=[point])  # type: ignore[arg-type]

    assert isinstance(drug.uneven_doses, tuple)
    assert isinstance(drug.supplements, tuple)
    assert isinstance(rp_group.drugs, tuple)
    assert isinstance(rp_group.usage_supplements, tuple)
    assert isinstance(prescription.rp_groups, tuple)
    assert isinstance(prescription.remarks, tuple)
    assert isinstance(billing.points, tuple)


def test_drug_create_truncates_uneven_doses_to_first_five_and_fallbacks_category() -> None:
    """NsipsDrug.create は uneven_doses を先頭5要素へ切り詰め、未知 info_category を変換する。"""
    drug = NsipsDrug.create(
        drug_code="620000001",
        drug_name="アムロジピン錠5mg",
        dosage="1錠",
        days_supply=14,
        info_category="unknown_category",
        uneven_doses=[1.0, 2.0, None, 0.5, 1.5, 9.9, 8.8],
        supplements=(
            NsipsDrugSupplement(
                category_code="3",
                text="後発品変更不可",
                supplementary_usage_code="",
            ),
        ),
    )

    assert drug.info_category is DrugInfoCategory.DRUG
    assert drug.uneven_doses == (1.0, 2.0, None, 0.5, 1.5)
    assert len(drug.uneven_doses) == 5
    assert drug.supplements[0].text == "後発品変更不可"


def test_drug_direct_init_rejects_more_than_five_uneven_doses() -> None:
    """直接構築で6要素以上の uneven_doses を渡した場合は不変条件違反として拒否する。"""
    with pytest.raises(DomainValidationError):
        NsipsDrug(
            drug_code="620000001",
            drug_name="アムロジピン錠5mg",
            dosage="1錠",
            days_supply=14,
            uneven_doses=(1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
        )


def test_drug_accepts_exact_120_char_boundaries_and_empty_code_or_dosage() -> None:
    """NsipsDrug は120文字ちょうどの各明細および空の drug_code/dosage を許容する。"""
    max_drug = NsipsDrug.create(
        drug_code="C" * 120,
        drug_name="薬" * 120,
        dosage="用" * 120,
        days_supply=14,
    )
    minimal_drug = NsipsDrug(
        drug_code="",
        drug_name="アムロジピン錠5mg",
        dosage="",
        days_supply=14,
    )
    assert len(max_drug.drug_code) == 120
    assert len(max_drug.drug_name) == 120
    assert len(max_drug.dosage) == 120
    assert minimal_drug.drug_code == ""
    assert minimal_drug.dosage == ""


@pytest.mark.parametrize("invalid_drug_name", ["", "   ", "\u3000", "薬" * 121])
def test_drug_rejects_empty_or_overlong_drug_name(invalid_drug_name: str) -> None:
    """drug_name は空・空白のみ・121文字以上を直接構築・create の双方で拒否する。"""
    with pytest.raises(DomainValidationError):
        NsipsDrug(
            drug_code="620000001",
            drug_name=invalid_drug_name,
            dosage="1錠",
            days_supply=14,
        )
    with pytest.raises(DomainValidationError):
        NsipsDrug.create(
            drug_code="620000001",
            drug_name=invalid_drug_name,
            dosage="1錠",
            days_supply=14,
        )


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("drug_code", "C" * 121),
        ("dosage", "用" * 121),
    ],
)
def test_drug_rejects_overlong_code_or_dosage(field_name: str, invalid_value: str) -> None:
    """drug_code / dosage は121文字以上を直接構築・create の双方で拒否する。"""
    kwargs: dict[str, object] = {
        "drug_code": "620000001",
        "drug_name": "アムロジピン錠5mg",
        "dosage": "1錠",
        "days_supply": 14,
        field_name: invalid_value,
    }
    with pytest.raises(DomainValidationError):
        NsipsDrug(**kwargs)  # type: ignore[arg-type]
    with pytest.raises(DomainValidationError):
        NsipsDrug.create(**kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize("invalid_rp_number", [0, -1, 1000, True, False])
def test_rp_group_rejects_out_of_range_rp_number(invalid_rp_number: int) -> None:
    """RP番号は 1〜999 の範囲外および bool を拒否する。"""
    with pytest.raises(DomainValidationError):
        NsipsRpGroup(
            rp_number=invalid_rp_number,
            dosage_form_code="1",
            usage_name="1日3回 毎食後",
            dispensing_quantity=14,
            drugs=(),
        )


@pytest.mark.parametrize("valid_rp_number", [1, 999])
def test_rp_group_accepts_boundary_rp_numbers(valid_rp_number: int) -> None:
    """RP番号は 1 と 999 の境界値を許容する。"""
    group = NsipsRpGroup(
        rp_number=valid_rp_number,
        dosage_form_code="1",
        usage_name="1日3回 毎食後",
        dispensing_quantity=14,
        drugs=(),
    )
    assert group.rp_number == valid_rp_number


def test_prescription_and_billing_structured_payload() -> None:
    """prescription（narcotic_info/remarks/rp_groups）と billing.points[] が構築できる。"""
    drug = NsipsDrug.create(
        drug_code="620000001",
        drug_name="アムロジピン錠5mg",
        dosage="1錠",
        days_supply=14,
        yj_code="2171022F2028",
        info_category=DrugInfoCategory.DRUG,
        drug_code_type="2",
        dosage_quantity=1.0,
        dosage_unit="錠",
        is_potency=False,
        single_dose_amount=1.0,
        single_daily_dose_count=1,
        supplements=(
            NsipsDrugSupplement(
                category_code="3",
                text="後発品変更不可",
                supplementary_usage_code="",
            ),
        ),
    )
    rp_group = NsipsRpGroup(
        rp_number=1,
        dosage_form_code="1",
        dosage_form_name="",
        usage_code="1013044400000000",
        usage_name="1日3回 毎食後",
        daily_frequency=3,
        dispensing_quantity=14,
        usage_supplements=(
            NsipsRpUsageSupplement(
                category_code="2",
                text="一包化",
                supplementary_usage_code="",
                body_site_code="",
            ),
        ),
        drugs=(drug,),
    )
    prescription = NsipsPrescription(
        institution_name="サンプル内科クリニック",
        department_name="内科",
        prescriber_name="佐藤 花子",
        prescription_date=date(2026, 7, 22),
        dispensing_date=date(2026, 7, 22),
        expiration_date=date(2026, 7, 25),
        narcotic_info=NsipsNarcoticInfo(
            license_number="N-12345",
            patient_address="東京都千代田区千代田1-1",
            patient_phone="03-1234-5678",
        ),
        remaining_medication_check_code="1",
        refill_total_uses=3,
        remarks=(
            NsipsRemark(
                sequence_number=1,
                remark_type_code="1",
                text="一包化希望",
            ),
        ),
        rp_groups=(rp_group,),
    )
    billing = NsipsBilling(
        points=(
            NsipsBillingPoint(
                code="410000010",
                name="調剤基本料1",
                points=45,
                category=BillingPointCategory.BASE,
            ),
            NsipsBillingPoint(
                code="410000110",
                name="服薬管理指導料",
                points=59,
                category=BillingPointCategory.ADDITION,
            ),
        ),
    )

    assert prescription.narcotic_info is not None
    assert prescription.narcotic_info.license_number == "N-12345"
    assert prescription.remarks[0].sequence_number == 1
    assert prescription.rp_groups[0].rp_number == 1
    assert prescription.rp_groups[0].usage_supplements[0].category_code == "2"
    assert prescription.rp_groups[0].drugs[0].supplements[0].category_code == "3"
    assert len(billing.points) == 2
    assert billing.points[0].category is BillingPointCategory.BASE
    assert billing.points[1].category is BillingPointCategory.ADDITION
