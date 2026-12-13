"""法人管理者向けスタッフ資格 API。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import (
    ProfessionalDevelopmentCategoryLiteral,
    ProfessionalDevelopmentInput,
    ProfessionalDevelopmentView,
    QualificationInput,
    QualificationView,
    StaffProfessionalDevelopmentPort,
    StaffQualificationsPort,
    VerificationStatusLiteral,
    VerifyProfessionalDevelopmentInput,
)
from app.presentation.dependencies import require_tenant_user, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _AdminOrViewer, _tenant, _Vendor


class QualificationRequest(BaseModel):
    """資格の四項目を登録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=100)
    identifier: str = Field(min_length=1, max_length=100, repr=False)
    experience_years: Decimal = Field(ge=0)
    valid_from: date
    valid_to: date | None = None

    def to_input(self) -> QualificationInput:
        """アプリケーション入力へ変換する。"""
        return QualificationInput(
            self.kind, self.identifier, self.experience_years, self.valid_from, self.valid_to
        )


def _service(request: Request) -> StaffQualificationsPort:
    service: StaffQualificationsPort = request.app.state.staff_qualifications_service
    return service


_Service = Annotated[StaffQualificationsPort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/qualifications",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_router.get("")
def list_vendor_qualifications(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[QualificationView, ...]:
    """ベンダーが対象法人のスタッフ資格を有効日・記録日時で照会する。"""
    return service.list_vendor_qualifications(
        actor.user_id, corporation_id, staff_id, as_of, recorded_as_of
    )


@vendor_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_vendor_qualification(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """ベンダーが対象法人のスタッフに資格を登録する。"""
    return service.save_vendor_qualification(
        actor.user_id, corporation_id, staff_id, None, body.to_input()
    )


@vendor_router.put("/{qualification_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_vendor_qualification(
    corporation_id: str,
    staff_id: str,
    qualification_id: str,
    actor: _Vendor,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """ベンダーが対象法人のスタッフ資格情報の訂正を追記する。"""
    return service.save_vendor_qualification(
        actor.user_id, corporation_id, staff_id, qualification_id, body.to_input()
    )


@router.get("")
def list_qualifications(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[QualificationView, ...]:
    """有効日と記録日時を指定して資格を取得する。"""
    return service.list_qualifications(
        actor.user_id, _tenant(actor), staff_id, as_of, recorded_as_of
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_qualification(
    staff_id: str, actor: _Admin, service: _Service, body: QualificationRequest
) -> QualificationView:
    """スタッフに資格を登録する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, None, body.to_input())


@router.put("/{qualification_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_qualification(
    staff_id: str,
    qualification_id: str,
    actor: _Admin,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """資格情報の訂正を追記する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, qualification_id, body.to_input())


class ProfessionalDevelopmentRequest(BaseModel):
    """資格更新・研修・地域活動実績の登録・訂正リクエスト。"""

    model_config = ConfigDict(extra="forbid")
    category: ProfessionalDevelopmentCategoryLiteral
    title: str = Field(min_length=1, max_length=150)
    organizer: str = Field(min_length=1, max_length=150)
    occurred_on: date
    valid_from: date
    valid_to: date | None = None
    evaluation_framework: str = Field(min_length=1, max_length=100)
    evidence_reference: str | None = Field(default=None, max_length=255)

    def to_input(self) -> ProfessionalDevelopmentInput:
        """アプリケーション入力へ変換する。"""
        return ProfessionalDevelopmentInput(
            category=self.category,
            title=self.title,
            organizer=self.organizer,
            occurred_on=self.occurred_on,
            valid_from=self.valid_from,
            valid_to=self.valid_to,
            evaluation_framework=self.evaluation_framework,
            evidence_reference=self.evidence_reference,
        )


class VerifyProfessionalDevelopmentRequest(BaseModel):
    """資格更新・研修・地域活動実績の根拠確認状態更新リクエスト。"""

    model_config = ConfigDict(extra="forbid")
    verification_status: Literal["verified", "rejected"]
    verification_note: str | None = Field(default=None, max_length=500)

    def to_input(self) -> VerifyProfessionalDevelopmentInput:
        """アプリケーション入力へ変換する。"""
        return VerifyProfessionalDevelopmentInput(
            verification_status=self.verification_status,
            verification_note=self.verification_note,
        )


def _prof_dev_service(request: Request) -> StaffProfessionalDevelopmentPort:
    service: StaffProfessionalDevelopmentPort = (
        request.app.state.staff_professional_development_service
    )
    return service


_ProfDevService = Annotated[StaffProfessionalDevelopmentPort, Depends(_prof_dev_service)]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]

prof_dev_router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/professional-development",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
me_prof_dev_router = APIRouter(
    prefix="/api/tenant/me/professional-development",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_prof_dev_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@prof_dev_router.get("")
def list_professional_development(
    staff_id: str,
    actor: _TenantUser,
    service: _ProfDevService,
    category: ProfessionalDevelopmentCategoryLiteral | None = None,
    verification_status: VerificationStatusLiteral | None = None,
    as_of: date | None = None,
    verified_only: bool = False,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[ProfessionalDevelopmentView, ...]:
    """スタッフの資格更新・研修・地域活動実績を種別・確認状態・有効日で参照する。"""
    return service.list_records(
        actor.user_id,
        _tenant(actor),
        staff_id,
        category=category,
        verification_status=verification_status,
        as_of=as_of,
        verified_only=verified_only,
        recorded_as_of=recorded_as_of,
    )


@prof_dev_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_professional_development(
    staff_id: str,
    actor: _TenantUser,
    service: _ProfDevService,
    body: ProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """スタッフの資格更新・研修・地域活動実績を登録する。"""
    return service.register(actor.user_id, _tenant(actor), staff_id, body.to_input())


@prof_dev_router.put("/{record_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_professional_development(
    staff_id: str,
    record_id: str,
    actor: _TenantUser,
    service: _ProfDevService,
    body: ProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """スタッフの資格更新・研修・地域活動実績の訂正を追記する。"""
    return service.correct(actor.user_id, _tenant(actor), staff_id, record_id, body.to_input())


@prof_dev_router.post("/{record_id}/verify", dependencies=[Depends(verify_csrf_origin)])
def verify_professional_development(
    staff_id: str,
    record_id: str,
    actor: _TenantUser,
    service: _ProfDevService,
    body: VerifyProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """管理者（店舗管理者・法人管理者）が実績の根拠確認状態を更新する。"""
    return service.verify(actor.user_id, _tenant(actor), staff_id, record_id, body.to_input())


@me_prof_dev_router.get("")
def list_my_professional_development(
    actor: _TenantUser,
    service: _ProfDevService,
    category: ProfessionalDevelopmentCategoryLiteral | None = None,
    verification_status: VerificationStatusLiteral | None = None,
    as_of: date | None = None,
    verified_only: bool = False,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[ProfessionalDevelopmentView, ...]:
    """アカウント本人の資格更新・研修・地域活動実績を一覧取得する。"""
    return service.list_my_records(
        actor.user_id,
        _tenant(actor),
        category=category,
        verification_status=verification_status,
        as_of=as_of,
        verified_only=verified_only,
        recorded_as_of=recorded_as_of,
    )


@me_prof_dev_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_my_professional_development(
    actor: _TenantUser,
    service: _ProfDevService,
    body: ProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """アカウント本人が自身の資格更新・研修・地域活動実績を登録する。"""
    return service.register_my_record(actor.user_id, _tenant(actor), body.to_input())


@me_prof_dev_router.put("/{record_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_my_professional_development(
    record_id: str,
    actor: _TenantUser,
    service: _ProfDevService,
    body: ProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """アカウント本人が自身の資格更新・研修・地域活動実績を訂正する。"""
    return service.correct_my_record(actor.user_id, _tenant(actor), record_id, body.to_input())


@vendor_prof_dev_router.get("")
def list_vendor_professional_development(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _ProfDevService,
    category: ProfessionalDevelopmentCategoryLiteral | None = None,
    verification_status: VerificationStatusLiteral | None = None,
    as_of: date | None = None,
    verified_only: bool = False,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[ProfessionalDevelopmentView, ...]:
    """ベンダーが対象法人のスタッフ資格更新・研修・地域活動実績を照会する。"""
    return service.list_vendor_records(
        actor.user_id,
        corporation_id,
        staff_id,
        category=category,
        verification_status=verification_status,
        as_of=as_of,
        verified_only=verified_only,
        recorded_as_of=recorded_as_of,
    )


@vendor_prof_dev_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_vendor_professional_development(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _ProfDevService,
    body: ProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """ベンダーが対象法人のスタッフ実績を登録する。"""
    return service.register_vendor_record(actor.user_id, corporation_id, staff_id, body.to_input())


@vendor_prof_dev_router.post("/{record_id}/verify", dependencies=[Depends(verify_csrf_origin)])
def verify_vendor_professional_development(
    corporation_id: str,
    staff_id: str,
    record_id: str,
    actor: _Vendor,
    service: _ProfDevService,
    body: VerifyProfessionalDevelopmentRequest,
) -> ProfessionalDevelopmentView:
    """ベンダーが対象法人のスタッフ実績の根拠確認状態を更新する。"""
    return service.verify_vendor_record(
        actor.user_id, corporation_id, staff_id, record_id, body.to_input()
    )
