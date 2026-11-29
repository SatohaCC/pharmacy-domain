"""保険薬局指定の管理と店舗の基準日スナップショット API。"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import (
    FacilityLicenseItem,
    FacilityLicenseKindValue,
    FacilityLicensePort,
    InsuranceDesignationItem,
    InsuranceDesignationPort,
    RegisterInsuranceDesignationInput,
    StoreBrandCommandPort,
    StoreLocationCommandPort,
    StoreOperationalSnapshot,
)
from app.presentation.dependencies import (
    get_facility_licenses,
    get_insurance_designations,
    get_store_brand_commands,
    get_store_location_commands,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.stores import (
    StoreBrandAssignmentResponse,
    StoreBrandCreateRequest,
    StoreBrandEndRequest,
    StoreBrandSwitchRequest,
    StoreLocationCreateRequest,
    StoreLocationRelocateRequest,
    StoreLocationResponse,
    StoreLocationUpdateRequest,
)
from app.presentation.mappers.stores import (
    to_end_store_brand_input,
    to_store_brand_response,
    to_store_location_response,
    to_update_store_location_input,
)
from app.presentation.routes.facility_licenses import (
    FacilityLicenseConfirmationRequest,
    FacilityLicenseRequest,
    register_facility_license,
)
from app.presentation.routes.stores import (
    register_store_brand,
    register_store_location,
    relocate_store_location,
    switch_store_brand,
)


class InsuranceDesignationRequest(BaseModel):
    """保険薬局指定の登録情報。"""

    model_config = ConfigDict(extra="forbid")

    corporation_id: str | None = Field(
        default=None, description="指定した場合は店舗の現在の開設者との一致を確認する。"
    )
    prefecture: str = Field(pattern=r"^[0-9]{2}$")
    fee_schedule: str = Field(pattern=r"^[0-9]$")
    institution: str = Field(pattern=r"^[0-9]{7}$")
    designated_on: date
    valid_from: date
    valid_to: date | None = None
    predecessor_id: str | None = Field(default=None, min_length=1)
    evidence: str | None = Field(default=None, max_length=500)


class DesignationAuditRequest(BaseModel):
    """指定の変更に付随する監査情報。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = Field(default=None, max_length=500)


class ConfirmCertificateRequest(DesignationAuditRequest):
    """電子証明書の実際のインストール日時。"""

    electronic_certificate_installed_at: AwareDatetime


class RecordPendingDesignation(InsuranceDesignationRequest):
    """店舗履歴に準備中の指定を追記する。"""

    kind: Literal["insurance_designation_pending"]


class CompletePendingDesignation(ConfirmCertificateRequest):
    """準備中の指定を業務項目で選び、証明書確認と切替を同時に記録する。"""

    kind: Literal["insurance_designation_ready"]
    code: str = Field(pattern=r"^[0-9]{10}$")
    designated_on: date
    valid_from: date


class RecordStoreLocation(BaseModel):
    """店舗履歴に所在地を登録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["location_record"]
    data: StoreLocationCreateRequest


class RelocateStoreLocation(BaseModel):
    """店舗履歴に移転を記録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["location_relocate"]
    data: StoreLocationRelocateRequest


class RecordStoreBrand(BaseModel):
    """店舗履歴に屋号を登録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["brand_record"]
    data: StoreBrandCreateRequest


class SwitchStoreBrand(BaseModel):
    """店舗履歴に屋号の切替を記録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["brand_switch"]
    data: StoreBrandSwitchRequest


class RecordFacilityLicense(BaseModel):
    """店舗履歴に行政許可を登録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["license_record"]
    data: FacilityLicenseRequest


class CorrectStoreLocation(BaseModel):
    """適用開始日で特定した所在地を訂正する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["location_correct"]
    valid_from: date
    data: StoreLocationUpdateRequest


class EndStoreBrand(BaseModel):
    """適用開始日で特定した屋号の適用を終了する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["brand_end"]
    valid_from: date
    data: StoreBrandEndRequest


class ConfirmFacilityLicense(BaseModel):
    """種別、許可番号、適用開始日で特定した許可の確認を記録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["license_confirm"]
    license_kind: FacilityLicenseKindValue
    number: str = Field(min_length=1, max_length=100)
    valid_from: date
    data: FacilityLicenseConfirmationRequest


router = APIRouter(
    prefix="/api/stores/{store_id}",
    tags=["stores"],
    dependencies=[Depends(require_vendor_user), Depends(verify_csrf_origin)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
_Service = Annotated[InsuranceDesignationPort, Depends(get_insurance_designations)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]


@router.post(
    "/history/updates",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def append_store_history_update(
    store_id: str,
    body: Annotated[
        RecordPendingDesignation
        | CompletePendingDesignation
        | RecordStoreLocation
        | RelocateStoreLocation
        | RecordStoreBrand
        | SwitchStoreBrand
        | RecordFacilityLicense
        | CorrectStoreLocation
        | EndStoreBrand
        | ConfirmFacilityLicense,
        Field(discriminator="kind"),
    ],
    service: _Service,
    actor: _Vendor,
    locations: Annotated[StoreLocationCommandPort, Depends(get_store_location_commands)],
    brands: Annotated[StoreBrandCommandPort, Depends(get_store_brand_commands)],
    licenses: Annotated[FacilityLicensePort, Depends(get_facility_licenses)],
) -> (
    InsuranceDesignationItem
    | StoreLocationResponse
    | StoreBrandAssignmentResponse
    | FacilityLicenseItem
):
    """店舗の所在地、屋号、許可、保険薬局指定の変更を履歴に記録する。"""
    if isinstance(body, RecordStoreLocation):
        return register_store_location(store_id, body.data, actor, locations)
    if isinstance(body, RelocateStoreLocation):
        return relocate_store_location(store_id, body.data, actor, locations)
    if isinstance(body, RecordStoreBrand):
        return register_store_brand(store_id, body.data, actor, brands)
    if isinstance(body, SwitchStoreBrand):
        return switch_store_brand(store_id, body.data, actor, brands)
    if isinstance(body, RecordFacilityLicense):
        return register_facility_license(store_id, body.data, licenses, actor)
    if isinstance(body, CorrectStoreLocation):
        return to_store_location_response(
            locations.update_location(
                store_id,
                body.valid_from,
                to_update_store_location_input(body.data, recorded_by=actor.user_id),
            )
        )
    if isinstance(body, EndStoreBrand):
        return to_store_brand_response(
            brands.end_brand(
                store_id,
                body.valid_from,
                to_end_store_brand_input(body.data, recorded_by=actor.user_id),
            )
        )
    if isinstance(body, ConfirmFacilityLicense):
        return licenses.confirm_facility_license(
            store_id,
            (body.license_kind, body.number, body.valid_from),
            confirmed=body.data.confirmed,
            evidence=body.data.evidence,
            recorded_by=actor.user_id,
        )
    if isinstance(body, RecordPendingDesignation):
        return service.register_insurance_designation(
            store_id, _registration_input(body, actor.user_id)
        )
    return service.complete_pending_designation(
        store_id,
        code=body.code,
        designated_on=body.designated_on,
        valid_from=body.valid_from,
        installed_at=body.electronic_certificate_installed_at,
        evidence=body.evidence,
        recorded_by=actor.user_id,
    )


@router.post(
    "/insurance-designations",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def register_insurance_designation(
    store_id: str,
    body: InsuranceDesignationRequest,
    service: _Service,
    actor: _Vendor,
) -> InsuranceDesignationItem:
    """指定を記録する。コードの適用には電子証明書確認と切替操作が必要。"""
    return service.register_insurance_designation(
        store_id, _registration_input(body, actor.user_id)
    )


def _registration_input(
    body: InsuranceDesignationRequest, recorded_by: str
) -> RegisterInsuranceDesignationInput:
    return RegisterInsuranceDesignationInput(
        corporation_id=body.corporation_id,
        prefecture=body.prefecture,
        fee_schedule=body.fee_schedule,
        institution=body.institution,
        designated_on=body.designated_on,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        predecessor_id=body.predecessor_id,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


@router.patch(
    "/insurance-designations/{designation_id}/certificate",
    responses={409: {"model": ErrorResponse}},
)
def confirm_electronic_certificate(
    store_id: str,
    designation_id: str,
    body: ConfirmCertificateRequest,
    service: _Service,
    actor: _Vendor,
) -> InsuranceDesignationItem:
    """電子証明書のインストール日時を記録する。"""
    return service.confirm_electronic_certificate(
        store_id,
        designation_id,
        installed_at=body.electronic_certificate_installed_at,
        evidence=body.evidence,
        recorded_by=actor.user_id,
    )


@router.post(
    "/insurance-designations/{designation_id}/activate", responses={409: {"model": ErrorResponse}}
)
def activate_insurance_designation(
    store_id: str,
    designation_id: str,
    body: DesignationAuditRequest,
    service: _Service,
    actor: _Vendor,
) -> InsuranceDesignationItem:
    """電子証明書の確認済み指定を適用する。"""
    return service.activate_insurance_designation(
        store_id,
        designation_id,
        evidence=body.evidence,
        recorded_by=actor.user_id,
    )


@router.get("/insurance-designations")
def list_insurance_designations(
    store_id: str,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[InsuranceDesignationItem, ...]:
    """未適用と適用済みの指定を指定した記録時点で一覧する。"""
    return service.list_insurance_designations(store_id, recorded_as_of=recorded_as_of)


@router.get("/snapshot")
def get_operational_snapshot(
    store_id: str,
    as_of: date,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> StoreOperationalSnapshot:
    """開設者・営業日時・有効許可・適用コードを同じ時点で復元する。"""
    return service.get_operational_snapshot(store_id, as_of=as_of, recorded_as_of=recorded_as_of)
