"""店舗の行政許可と麻薬小売業免許判定を提供する API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import (
    FacilityLicenseItem,
    FacilityLicenseKindValue,
    FacilityLicensePort,
    NarcoticsRetailLicenseCheck,
    RegisterFacilityLicenseInput,
)
from app.presentation.dependencies import (
    get_facility_licenses,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse


class FacilityLicenseRequest(BaseModel):
    """行政許可の新しい世代を登録する。"""

    model_config = ConfigDict(extra="forbid")

    kind: FacilityLicenseKindValue
    holder: str = Field(min_length=1, max_length=200)
    issuer: str = Field(min_length=1, max_length=200)
    number: str = Field(min_length=1, max_length=100)
    valid_from: date
    valid_to: date | None = Field(default=None, description="有効終了日。この日を含まない。")
    expires_on: date | None = Field(default=None, description="許可証に記載された有効期限日。")
    confirmed: StrictBool = False
    predecessor_id: str | None = Field(default=None, min_length=1)
    evidence: str | None = Field(default=None, max_length=500)


class FacilityLicenseConfirmationRequest(BaseModel):
    """許可の確認状態を変更する。"""

    model_config = ConfigDict(extra="forbid")

    confirmed: StrictBool
    evidence: str | None = Field(default=None, max_length=500)


router = APIRouter(
    prefix="/api/stores/{store_id}/licenses",
    tags=["stores"],
    dependencies=[Depends(require_vendor_user), Depends(verify_csrf_origin)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
_Service = Annotated[FacilityLicensePort, Depends(get_facility_licenses)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: {"model": ErrorResponse}})
def register_facility_license(
    store_id: str, body: FacilityLicenseRequest, service: _Service, actor: _Vendor
) -> FacilityLicenseItem:
    """許可世代の登録と、更新元となる許可の適用終了を同時に行う。"""
    return service.register_facility_license(
        store_id,
        RegisterFacilityLicenseInput(
            kind=body.kind,
            holder=body.holder,
            issuer=body.issuer,
            number=body.number,
            valid_from=body.valid_from,
            valid_to=body.valid_to,
            expires_on=body.expires_on,
            confirmed=body.confirmed,
            predecessor_id=body.predecessor_id,
            evidence=body.evidence,
            recorded_by=actor.user_id,
        ),
    )


@router.patch("/{license_id}/confirmation", responses={409: {"model": ErrorResponse}})
def confirm_facility_license(
    store_id: str,
    license_id: str,
    body: FacilityLicenseConfirmationRequest,
    service: _Service,
    actor: _Vendor,
) -> FacilityLicenseItem:
    """許可の確認状態を指定の世代に追記する。"""
    return service.confirm_facility_license(
        store_id,
        license_id,
        confirmed=body.confirmed,
        evidence=body.evidence,
        recorded_by=actor.user_id,
    )


@router.get("")
def list_facility_licenses(
    store_id: str,
    service: _Service,
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[FacilityLicenseItem, ...]:
    """許可世代を照会する。基準日を指定するとその日に有効な許可を返す。"""
    return service.list_facility_licenses(store_id, as_of=as_of, recorded_as_of=recorded_as_of)


@router.get("/narcotics-retail/status")
def check_narcotics_retail_license(
    store_id: str,
    as_of: date,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> NarcoticsRetailLicenseCheck:
    """有効かつ確認済みの麻薬小売業免許があるときだけ番号を返す。"""
    return service.check_narcotics_retail_license(
        store_id, as_of=as_of, recorded_as_of=recorded_as_of
    )
