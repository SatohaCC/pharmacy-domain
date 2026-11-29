"""保険薬局指定の管理と店舗の基準日スナップショット API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import (
    InsuranceDesignationItem,
    InsuranceDesignationPort,
    RegisterInsuranceDesignationInput,
    StoreOperationalSnapshot,
)
from app.presentation.dependencies import (
    get_insurance_designations,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse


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
        store_id,
        RegisterInsuranceDesignationInput(
            corporation_id=body.corporation_id,
            prefecture=body.prefecture,
            fee_schedule=body.fee_schedule,
            institution=body.institution,
            designated_on=body.designated_on,
            valid_from=body.valid_from,
            valid_to=body.valid_to,
            predecessor_id=body.predecessor_id,
            evidence=body.evidence,
            recorded_by=actor.user_id,
        ),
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
