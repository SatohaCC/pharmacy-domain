"""法人管理者向けスタッフ管理 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, Secret

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.staff.contracts import (
    RegisterStaffInput,
    StaffPort,
    StaffProfileInput,
    StaffRole,
    StaffView,
)
from app.presentation.dependencies import require_role, verify_csrf_origin


class StaffProfileRequest(BaseModel):
    """名字・名前・任意の連絡先。"""

    model_config = ConfigDict(extra="forbid")
    family_name: str = Field(min_length=1, max_length=99)
    given_name: str = Field(min_length=1, max_length=99)
    contact: str | None = Field(default=None, max_length=254)

    def to_input(self) -> StaffProfileInput:
        """公開入力契約に変換する。"""
        return StaffProfileInput(self.family_name, self.given_name, self.contact)


class StaffRegistrationRequest(StaffProfileRequest):
    """スタッフとアカウントの初回発行情報。"""

    email: str = Field(min_length=3, max_length=254)
    password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]
    role: StaffRole


def _service(request: Request) -> StaffPort:
    service: StaffPort = request.app.state.staff_service
    return service


def _tenant(actor: AuthPrincipal) -> str:
    if actor.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return actor.tenant_id


_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_Service = Annotated[StaffPort, Depends(_service)]

router = APIRouter(prefix="/api/tenant/staff", tags=["staff"])


@router.get("")
def list_staff(actor: _Admin, service: _Service) -> tuple[StaffView, ...]:
    """自法人のスタッフ一覧を返す。"""
    return service.list_staff(actor.user_id, _tenant(actor))


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_staff(body: StaffRegistrationRequest, actor: _Admin, service: _Service) -> StaffView:
    """スタッフとアカウントを発行する。"""
    return service.register(
        actor.user_id,
        _tenant(actor),
        RegisterStaffInput(
            body.to_input(), body.email, body.password.get_secret_value(), body.role
        ),
    )


@router.patch("/{staff_id}", dependencies=[Depends(verify_csrf_origin)])
def update_staff(
    staff_id: str, body: StaffProfileRequest, actor: _Admin, service: _Service
) -> StaffView:
    """自法人のスタッフ基本情報を更新する。"""
    return service.update(actor.user_id, _tenant(actor), staff_id, body.to_input())


@router.post("/{staff_id}/deactivate", dependencies=[Depends(verify_csrf_origin)])
def deactivate_staff(staff_id: str, actor: _Admin, service: _Service) -> StaffView:
    """自法人のスタッフを利用停止にする。"""
    return service.deactivate(actor.user_id, _tenant(actor), staff_id)
