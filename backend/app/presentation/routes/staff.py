"""法人管理者向けスタッフ管理 API。"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, Secret

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.staff.contracts import (
    AdminRoleSelection,
    RegisterStaffInput,
    ResetStaffPasswordInput,
    StaffInitialPermissionInput,
    StaffPort,
    StaffProfileInput,
    StaffView,
    VendorTenantUserSummary,
)
from app.application.store.contracts import ListStoresQuery, StoreQueryPort
from app.presentation.dependencies import (
    get_store_queries,
    require_any_role,
    require_role,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse


class StaffProfileRequest(BaseModel):
    """名字・名前・任意の連絡先。"""

    model_config = ConfigDict(extra="forbid")
    family_name: str = Field(min_length=1, max_length=99)
    given_name: str = Field(min_length=1, max_length=99)
    contact: str | None = Field(default=None, max_length=254)
    valid_until: date | None = None

    def to_input(self) -> StaffProfileInput:
        """公開入力契約に変換する。"""
        return StaffProfileInput(
            self.family_name,
            self.given_name,
            self.contact,
            valid_until=self.valid_until,
            update_valid_until="valid_until" in self.model_fields_set,
        )


class InitialTenantAdminRequest(StaffProfileRequest):
    """スタッフとアカウントの初回発行情報。"""

    login_id: str = Field(min_length=3, max_length=254)
    email: str | None = Field(default=None, max_length=254)
    password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]


class StaffInitialPermissionRequest(BaseModel):
    """スタッフ登録時に付与する初期操作権限。"""

    model_config = ConfigDict(extra="forbid")

    operation: Literal[
        "medication_history_read",
        "medication_history_write",
        "medication_history_confirm",
        "store_settings_manage",
        "personal_settings_manage",
    ]
    target_scope: Literal["corporation", "store", "self"]
    store_id: str | None = None
    conditions: dict[str, bool | str] | None = None
    valid_from: date | None = None
    valid_to: date | None = None

    def to_input(self) -> StaffInitialPermissionInput:
        """公開入力契約へ変換する。"""
        return StaffInitialPermissionInput(
            operation=self.operation,
            target_scope=self.target_scope,
            store_id=self.store_id,
            conditions=self.conditions,
            valid_from=self.valid_from,
            valid_to=self.valid_to,
        )


class StaffRegistrationRequest(InitialTenantAdminRequest):
    """法人管理者が発行するスタッフの初回情報。"""

    admin_role: AdminRoleSelection = "none"
    job_title_id: str | None = None
    managed_store_ids: list[str] = Field(default_factory=list)
    initial_permissions: list[StaffInitialPermissionRequest] = Field(default_factory=list)


class VendorStaffRegistrationRequest(InitialTenantAdminRequest):
    """ベンダーが発行する一般の法人ユーザーの初回情報（権限なし）。"""


class ResetStaffPasswordRequest(BaseModel):
    """法人管理者によるスタッフパスワード再設定リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")
    password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]


def _service(request: Request) -> StaffPort:
    service: StaffPort = request.app.state.staff_service
    return service


def _tenant(actor: AuthPrincipal) -> str:
    if actor.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return actor.tenant_id


_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_AdminOrViewer = Annotated[
    AuthPrincipal,
    Depends(require_any_role("tenant_admin", "tenant_viewer", scope_type="tenant")),
]
_Service = Annotated[StaffPort, Depends(_service)]

router = APIRouter(prefix="/api/tenant/staff", tags=["staff"])


class AppointmentStoreOption(BaseModel):
    """管理薬剤師の就任先候補。"""

    id: str
    name: str


@router.get("/appointment-stores")
def list_appointment_stores(
    actor: _AdminOrViewer, queries: Annotated[StoreQueryPort, Depends(get_store_queries)]
) -> tuple[AppointmentStoreOption, ...]:
    """認証済みの自法人に所属する店舗を返す。"""
    result = queries.list_stores(ListStoresQuery(corporation_id=_tenant(actor)))
    return tuple(AppointmentStoreOption(id=item.id, name=item.name) for item in result.items)


@router.get("")
def list_staff(actor: _AdminOrViewer, service: _Service) -> tuple[StaffView, ...]:
    """自法人のスタッフ一覧を返す。"""
    return service.list_staff(actor.user_id, _tenant(actor))


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_staff(body: StaffRegistrationRequest, actor: _Admin, service: _Service) -> StaffView:
    """スタッフとアカウントを発行する。"""
    return service.register(
        actor.user_id,
        _tenant(actor),
        RegisterStaffInput(
            body.to_input(),
            body.login_id,
            body.password.get_secret_value(),
            email=body.email,
            admin_role=body.admin_role,
            job_title_id=body.job_title_id,
            managed_store_ids=tuple(body.managed_store_ids),
            initial_permissions=tuple(item.to_input() for item in body.initial_permissions),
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


@router.post("/{staff_id}/reset-password", dependencies=[Depends(verify_csrf_origin)])
def reset_staff_password(
    staff_id: str, body: ResetStaffPasswordRequest, actor: _Admin, service: _Service
) -> StaffView:
    """自法人のスタッフに仮パスワードを再設定し、次回ログイン時の変更を強制する。"""
    return service.reset_password(
        actor.user_id,
        _tenant(actor),
        staff_id,
        ResetStaffPasswordInput(password=body.password.get_secret_value()),
    )


_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]
vendor_router = APIRouter(prefix="/api/vendor/corporations", tags=["staff"])


@vendor_router.get("/{corporation_id}/staff")
def list_vendor_staff(
    corporation_id: str, actor: _Vendor, service: _Service
) -> tuple[StaffView, ...]:
    """ベンダーが選択した法人のスタッフ一覧を返す。"""
    return service.list_vendor_staff(actor.user_id, corporation_id)


@vendor_router.post(
    "/{corporation_id}/staff",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
def register_vendor_staff(
    corporation_id: str, body: VendorStaffRegistrationRequest, actor: _Vendor, service: _Service
) -> StaffView:
    """ベンダーが一般の法人ユーザー（権限なし）とアカウントを発行する。"""
    return service.register_vendor_staff(
        actor.user_id,
        corporation_id,
        RegisterStaffInput(
            body.to_input(),
            body.login_id,
            body.password.get_secret_value(),
            email=body.email,
        ),
    )


@vendor_router.post(
    "/{corporation_id}/initial-admin",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
def bootstrap_tenant_admin(
    corporation_id: str, body: InitialTenantAdminRequest, actor: _Vendor, service: _Service
) -> StaffView:
    """ベンダーユーザーが法人の最初の管理者を発行する。"""
    return service.bootstrap_admin(
        actor.user_id,
        corporation_id,
        RegisterStaffInput(
            body.to_input(),
            body.login_id,
            body.password.get_secret_value(),
            email=body.email,
            admin_role="corporation_admin",
        ),
    )


vendor_tenant_users_router = APIRouter(prefix="/api/vendor/tenant-users", tags=["staff"])


@vendor_tenant_users_router.get(
    "",
    responses={code: {"model": ErrorResponse} for code in (401, 403, 422)},
)
def search_vendor_tenant_users(
    actor: _Vendor,
    service: _Service,
    corporation_id: Annotated[str, Query(min_length=1)],
    q: str | None = None,
    store_id: str | None = None,
) -> tuple[VendorTenantUserSummary, ...]:
    """ベンダー向けに指定法人配下のユーザーを検索する。"""
    return service.search_vendor_tenant_users(
        actor.user_id,
        q=q,
        corporation_id=corporation_id,
        store_id=store_id,
    )
