"""新構造 NSIPS JSON ペイロードの検証・正規化アダプタ。"""

import json
from datetime import date
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from app.application.foundation.errors import ApplicationValidationError
from app.application.nsips.reception import (
    ParsedNsipsBilling,
    ParsedNsipsBillingPoint,
    ParsedNsipsDrug,
    ParsedNsipsDrugSupplement,
    ParsedNsipsNarcoticInfo,
    ParsedNsipsPatient,
    ParsedNsipsPayload,
    ParsedNsipsPrescription,
    ParsedNsipsRemark,
    ParsedNsipsRpGroup,
    ParsedNsipsRpUsageSupplement,
)
from app.domain.foundation.exceptions import DomainValidationError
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


class NsipsPatientSchema(BaseModel):
    """NSIPS 患者・保険情報の入力スキーマ（仕様書 5.1 節）。"""

    model_config = ConfigDict(extra="forbid")

    insurance_symbol: str
    insurance_number: str
    name: str
    kana: str
    date_of_birth: date
    sex: Literal["male", "female", "unknown"]
    address: str
    local_patient_number: str = ""


class NsipsNarcoticInfoSchema(BaseModel):
    """NSIPS 麻薬施用レコードの入力スキーマ（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    license_number: str
    patient_address: str
    patient_phone: str


class NsipsRemarkSchema(BaseModel):
    """NSIPS 処方箋備考の入力スキーマ（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    sequence_number: int
    remark_type_code: str = ""
    text: str


class NsipsRpUsageSupplementSchema(BaseModel):
    """NSIPS 用法補足の入力スキーマ（仕様書 5.3 節）。"""

    model_config = ConfigDict(extra="forbid")

    category_code: str
    text: str
    supplementary_usage_code: str = ""
    body_site_code: str = ""


class NsipsDrugSupplementSchema(BaseModel):
    """NSIPS 薬品補足の入力スキーマ（仕様書 5.4 節）。"""

    model_config = ConfigDict(extra="forbid")

    category_code: str
    text: str
    supplementary_usage_code: str = ""


class NsipsDrugSchema(BaseModel):
    """NSIPS 薬品明細の入力スキーマ（仕様書 5.4 節）。"""

    model_config = ConfigDict(extra="forbid")

    drug_code: str
    drug_name: str
    dosage: str
    days_supply: int
    yj_code: str = ""
    info_category: str = "drug"
    drug_code_type: str = ""
    dosage_quantity: float | None = None
    dosage_unit: str = ""
    is_potency: bool = False
    unit_conversion_factor: float | None = None
    uneven_doses: list[float | None] = Field(default_factory=list)
    uneven_dose_pattern_code: str = ""
    single_dose_amount: float | None = None
    single_daily_dose_count: int | None = None
    supplements: list[NsipsDrugSupplementSchema] = Field(default_factory=list)


class NsipsRpGroupSchema(BaseModel):
    """NSIPS RP剤グループの入力スキーマ（仕様書 5.3 節）。"""

    model_config = ConfigDict(extra="forbid")

    rp_number: int
    dosage_form_code: str
    usage_name: str
    dispensing_quantity: int
    dosage_form_name: str = ""
    usage_code: str = ""
    daily_frequency: int | None = None
    usage_supplements: list[NsipsRpUsageSupplementSchema] = Field(default_factory=list)
    drugs: list[NsipsDrugSchema]


class NsipsPrescriptionSchema(BaseModel):
    """NSIPS 処方・調剤情報の入力スキーマ（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    institution_name: str
    department_name: str
    prescriber_name: str
    prescription_date: date
    dispensing_date: date
    rp_groups: list[NsipsRpGroupSchema]
    expiration_date: date | None = None
    narcotic_info: NsipsNarcoticInfoSchema | None = None
    remaining_medication_check_code: str = ""
    refill_total_uses: int | None = None
    remarks: list[NsipsRemarkSchema] = Field(default_factory=list)


class NsipsBillingPointSchema(BaseModel):
    """NSIPS 算定点数明細の入力スキーマ（仕様書 5.5 節）。"""

    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    points: int
    category: Literal["base", "addition"]


class NsipsBillingSchema(BaseModel):
    """NSIPS 算定点数情報の入力スキーマ（仕様書 5.5 節）。"""

    model_config = ConfigDict(extra="forbid")

    points: list[NsipsBillingPointSchema]


class NsipsIngestRequestSchema(BaseModel):
    """新構造 NSIPS JSON 取込リクエストの入力スキーマ（仕様書 4.1 節）。"""

    model_config = ConfigDict(extra="forbid")

    file_name: str = Field(min_length=1, max_length=255)
    patient: NsipsPatientSchema | None = None
    prescription: NsipsPrescriptionSchema | None = None
    billing: NsipsBillingSchema | None = None


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate fields")
    return fields


def _to_parsed_patient(domain_patient: NsipsPatient) -> ParsedNsipsPatient:
    return ParsedNsipsPatient(
        insurance_symbol=domain_patient.insurance_symbol,
        insurance_number=domain_patient.insurance_number,
        name=domain_patient.name,
        kana=domain_patient.kana,
        date_of_birth=domain_patient.date_of_birth,
        sex=cast(Literal["male", "female", "unknown"], domain_patient.sex.value),
        address=domain_patient.address,
        local_patient_number=domain_patient.local_patient_number,
    )


def _to_parsed_prescription(domain_prescription: NsipsPrescription) -> ParsedNsipsPrescription:
    return ParsedNsipsPrescription(
        institution_name=domain_prescription.institution_name,
        department_name=domain_prescription.department_name,
        prescriber_name=domain_prescription.prescriber_name,
        prescription_date=domain_prescription.prescription_date,
        dispensing_date=domain_prescription.dispensing_date,
        expiration_date=domain_prescription.expiration_date,
        narcotic_info=(
            ParsedNsipsNarcoticInfo(
                license_number=domain_prescription.narcotic_info.license_number,
                patient_address=domain_prescription.narcotic_info.patient_address,
                patient_phone=domain_prescription.narcotic_info.patient_phone,
            )
            if domain_prescription.narcotic_info is not None
            else None
        ),
        remaining_medication_check_code=domain_prescription.remaining_medication_check_code,
        refill_total_uses=domain_prescription.refill_total_uses,
        remarks=tuple(
            ParsedNsipsRemark(
                sequence_number=remark.sequence_number,
                remark_type_code=remark.remark_type_code,
                text=remark.text,
            )
            for remark in domain_prescription.remarks
        ),
        rp_groups=tuple(
            ParsedNsipsRpGroup(
                rp_number=group.rp_number,
                dosage_form_code=group.dosage_form_code,
                dosage_form_name=group.dosage_form_name,
                usage_code=group.usage_code,
                usage_name=group.usage_name,
                daily_frequency=group.daily_frequency,
                dispensing_quantity=group.dispensing_quantity,
                usage_supplements=tuple(
                    ParsedNsipsRpUsageSupplement(
                        category_code=supp.category_code,
                        text=supp.text,
                        supplementary_usage_code=supp.supplementary_usage_code,
                        body_site_code=supp.body_site_code,
                    )
                    for supp in group.usage_supplements
                ),
                drugs=tuple(
                    ParsedNsipsDrug(
                        drug_code=drug.drug_code,
                        drug_name=drug.drug_name,
                        dosage=drug.dosage,
                        days_supply=drug.days_supply,
                        yj_code=drug.yj_code,
                        info_category=cast(
                            Literal["drug", "medical_material"],
                            drug.info_category.value,
                        ),
                        drug_code_type=drug.drug_code_type,
                        dosage_quantity=drug.dosage_quantity,
                        dosage_unit=drug.dosage_unit,
                        is_potency=drug.is_potency,
                        unit_conversion_factor=drug.unit_conversion_factor,
                        uneven_doses=drug.uneven_doses,
                        uneven_dose_pattern_code=drug.uneven_dose_pattern_code,
                        single_dose_amount=drug.single_dose_amount,
                        single_daily_dose_count=drug.single_daily_dose_count,
                        supplements=tuple(
                            ParsedNsipsDrugSupplement(
                                category_code=supp.category_code,
                                text=supp.text,
                                supplementary_usage_code=supp.supplementary_usage_code,
                            )
                            for supp in drug.supplements
                        ),
                    )
                    for drug in group.drugs
                ),
            )
            for group in domain_prescription.rp_groups
        ),
    )


def _to_parsed_billing(domain_billing: NsipsBilling) -> ParsedNsipsBilling:
    return ParsedNsipsBilling(
        points=tuple(
            ParsedNsipsBillingPoint(
                code=point.code,
                name=point.name,
                points=point.points,
                category=cast(Literal["base", "addition"], point.category.value),
            )
            for point in domain_billing.points
        )
    )


class DefaultNsipsJsonParser:
    """新構造 NSIPS JSON を domain/nsips 型で検証し ParsedNsipsPayload へ変換する。"""

    def parse(self, payload: str, *, as_of: date) -> ParsedNsipsPayload:
        try:
            raw = json.loads(payload, object_pairs_hook=_unique_fields)
            document = NsipsIngestRequestSchema.model_validate(raw)
        except ValueError, OverflowError, RecursionError:
            raise ApplicationValidationError(
                "NSIPS受付データのJSON形式が正しくありません。"
            ) from None
        try:
            parsed_patient: ParsedNsipsPatient | None = None
            if document.patient is not None:
                domain_patient = NsipsPatient.create(
                    insurance_symbol=document.patient.insurance_symbol,
                    insurance_number=document.patient.insurance_number,
                    name=document.patient.name,
                    kana=document.patient.kana,
                    date_of_birth=document.patient.date_of_birth,
                    sex=GenderEnum(document.patient.sex),
                    address=document.patient.address,
                    local_patient_number=document.patient.local_patient_number,
                    as_of=as_of,
                )
                parsed_patient = _to_parsed_patient(domain_patient)

            parsed_prescription: ParsedNsipsPrescription | None = None
            if document.prescription is not None:
                domain_prescription = NsipsPrescription(
                    institution_name=document.prescription.institution_name,
                    department_name=document.prescription.department_name,
                    prescriber_name=document.prescription.prescriber_name,
                    prescription_date=document.prescription.prescription_date,
                    dispensing_date=document.prescription.dispensing_date,
                    expiration_date=document.prescription.expiration_date,
                    narcotic_info=(
                        NsipsNarcoticInfo(
                            license_number=document.prescription.narcotic_info.license_number,
                            patient_address=document.prescription.narcotic_info.patient_address,
                            patient_phone=document.prescription.narcotic_info.patient_phone,
                        )
                        if document.prescription.narcotic_info is not None
                        else None
                    ),
                    remaining_medication_check_code=(
                        document.prescription.remaining_medication_check_code
                    ),
                    refill_total_uses=document.prescription.refill_total_uses,
                    remarks=tuple(
                        NsipsRemark(
                            sequence_number=remark.sequence_number,
                            remark_type_code=remark.remark_type_code,
                            text=remark.text,
                        )
                        for remark in document.prescription.remarks
                    ),
                    rp_groups=tuple(
                        NsipsRpGroup(
                            rp_number=group.rp_number,
                            dosage_form_code=group.dosage_form_code,
                            dosage_form_name=group.dosage_form_name,
                            usage_code=group.usage_code,
                            usage_name=group.usage_name,
                            daily_frequency=group.daily_frequency,
                            dispensing_quantity=group.dispensing_quantity,
                            usage_supplements=tuple(
                                NsipsRpUsageSupplement(
                                    category_code=supp.category_code,
                                    text=supp.text,
                                    supplementary_usage_code=supp.supplementary_usage_code,
                                    body_site_code=supp.body_site_code,
                                )
                                for supp in group.usage_supplements
                            ),
                            drugs=tuple(
                                NsipsDrug.create(
                                    drug_code=drug.drug_code,
                                    drug_name=drug.drug_name,
                                    dosage=drug.dosage,
                                    days_supply=drug.days_supply,
                                    yj_code=drug.yj_code,
                                    info_category=DrugInfoCategory.from_code(drug.info_category),
                                    drug_code_type=drug.drug_code_type,
                                    dosage_quantity=drug.dosage_quantity,
                                    dosage_unit=drug.dosage_unit,
                                    is_potency=drug.is_potency,
                                    unit_conversion_factor=drug.unit_conversion_factor,
                                    uneven_doses=drug.uneven_doses,
                                    uneven_dose_pattern_code=drug.uneven_dose_pattern_code,
                                    single_dose_amount=drug.single_dose_amount,
                                    single_daily_dose_count=drug.single_daily_dose_count,
                                    supplements=tuple(
                                        NsipsDrugSupplement(
                                            category_code=supp.category_code,
                                            text=supp.text,
                                            supplementary_usage_code=(
                                                supp.supplementary_usage_code
                                            ),
                                        )
                                        for supp in drug.supplements
                                    ),
                                )
                                for drug in group.drugs
                            ),
                        )
                        for group in document.prescription.rp_groups
                    ),
                )
                parsed_prescription = _to_parsed_prescription(domain_prescription)

            parsed_billing: ParsedNsipsBilling | None = None
            if document.billing is not None:
                domain_billing = NsipsBilling(
                    points=tuple(
                        NsipsBillingPoint(
                            code=point.code,
                            name=point.name,
                            points=point.points,
                            category=BillingPointCategory(point.category),
                        )
                        for point in document.billing.points
                    )
                )
                parsed_billing = _to_parsed_billing(domain_billing)
        except DomainValidationError as exc:
            raise ApplicationValidationError(exc.message) from exc
        return ParsedNsipsPayload(
            file_name=document.file_name,
            patient=parsed_patient,
            prescription=parsed_prescription,
            billing=parsed_billing,
        )
