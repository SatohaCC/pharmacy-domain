"""法人管理者・店舗管理者・ベンダー向け薬局認定 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.store.contracts import (
    PharmacyRecognitionCommandPort,
    PharmacyRecognitionQueryPort,
)
from app.presentation.dependencies import (
    get_pharmacy_recognition_commands,
    get_pharmacy_recognition_queries,
    require_role,
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.pharmacy_recognitions import (
    KIND_PATTERN,
    STATUS_PATTERN,
    ConfirmPharmacyRecognitionRequest,
    PharmacyRecognitionListResponse,
    PharmacyRecognitionResponse,
    RegisterPharmacyRecognitionRequest,
    UpdatePharmacyRecognitionRequest,
)
from app.presentation.mappers.pharmacy_recognitions import (
    to_confirm_input,
    to_kind_value,
    to_recognition_list_response,
    to_recognition_response,
    to_register_input,
    to_status_value,
    to_update_input,
)


def _commands(request: Request) -> PharmacyRecognitionCommandPort:
    return get_pharmacy_recognition_commands(request)


def _queries(request: Request) -> PharmacyRecognitionQueryPort:
    return get_pharmacy_recognition_queries(request)


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


_Commands = Annotated[PharmacyRecognitionCommandPort, Depends(_commands)]
_Queries = Annotated[PharmacyRecognitionQueryPort, Depends(_queries)]
_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]
_StoreId = Annotated[str, Path(pattern=r"[^\s/]+")]
_KindQuery = Annotated[str | None, Query(pattern=KIND_PATTERN)]
_StatusQuery = Annotated[str | None, Query(pattern=STATUS_PATTERN, alias="status")]

router = APIRouter(
    prefix="/api/tenant/stores/{store_id}/pharmacy-recognitions",
    tags=["pharmacy-recognitions"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)

vendor_router = APIRouter(
    prefix="/api/vendor/stores/{store_id}/pharmacy-recognitions",
    tags=["vendor-pharmacy-recognitions"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post(
    "",
    response_model=PharmacyRecognitionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_recognition(
    store_id: _StoreId,
    body: RegisterPharmacyRecognitionRequest,
    actor: _Admin,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """法人管理者が店舗の薬局認定を登録する。既定は申請中として記録する。"""
    return to_recognition_response(
        service.register_pharmacy_recognition(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin",
    response_model=PharmacyRecognitionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_recognition_as_store_admin(
    store_id: _StoreId,
    body: RegisterPharmacyRecognitionRequest,
    actor: _TenantUser,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """担当店舗の店舗管理者が店舗の薬局認定を登録する。"""
    return to_recognition_response(
        service.register_pharmacy_recognition(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


def _update(
    service: PharmacyRecognitionCommandPort,
    actor: AuthPrincipal,
    scope_type: str,
    tenant_id: str | None,
    store_id: str,
    recognition_id: str,
    body: UpdatePharmacyRecognitionRequest,
) -> PharmacyRecognitionResponse:
    """薬局認定の改訂を追記する。"""
    return to_recognition_response(
        service.update_pharmacy_recognition(
            store_id,
            recognition_id,
            to_update_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
        )
    )


@router.patch(
    "/{recognition_id}",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_recognition(
    store_id: _StoreId,
    recognition_id: str,
    body: UpdatePharmacyRecognitionRequest,
    actor: _Admin,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """法人管理者が店舗の薬局認定を改訂する。"""
    return _update(service, actor, "tenant", _tenant(actor), store_id, recognition_id, body)


@router.patch(
    "/store-admin/{recognition_id}",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_recognition_as_store_admin(
    store_id: _StoreId,
    recognition_id: str,
    body: UpdatePharmacyRecognitionRequest,
    actor: _TenantUser,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """担当店舗の店舗管理者が店舗の薬局認定を改訂する。"""
    return _update(service, actor, "tenant", _tenant(actor), store_id, recognition_id, body)


def _confirm(
    service: PharmacyRecognitionCommandPort,
    actor: AuthPrincipal,
    scope_type: str,
    tenant_id: str | None,
    store_id: str,
    recognition_id: str,
    body: ConfirmPharmacyRecognitionRequest,
) -> PharmacyRecognitionResponse:
    """申請中の薬局認定を認定確認済みへ確定する。"""
    return to_recognition_response(
        service.confirm_pharmacy_recognition(
            store_id,
            recognition_id,
            to_confirm_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
        )
    )


@router.post(
    "/{recognition_id}/confirm",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def confirm_recognition(
    store_id: _StoreId,
    recognition_id: str,
    body: ConfirmPharmacyRecognitionRequest,
    actor: _Admin,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """法人管理者が申請中の薬局認定を認定確認済みへ確定する。"""
    return _confirm(service, actor, "tenant", _tenant(actor), store_id, recognition_id, body)


@router.post(
    "/store-admin/{recognition_id}/confirm",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def confirm_recognition_as_store_admin(
    store_id: _StoreId,
    recognition_id: str,
    body: ConfirmPharmacyRecognitionRequest,
    actor: _TenantUser,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """担当店舗の店舗管理者が申請中の薬局認定を認定確認済みへ確定する。"""
    return _confirm(service, actor, "tenant", _tenant(actor), store_id, recognition_id, body)


@router.get("", response_model=PharmacyRecognitionListResponse)
def list_recognitions(
    store_id: _StoreId,
    actor: _TenantUser,
    queries: _Queries,
    as_of: date | None = None,
    kind: _KindQuery = None,
    recognition_status: _StatusQuery = None,
    recorded_as_of: AwareDatetime | None = None,
) -> PharmacyRecognitionListResponse:
    """基準日を指定すると認定確認済みで認定期間内の有効な認定だけを返す。基準日と申請中の併用は常に空になる。"""
    return to_recognition_list_response(
        queries.list_pharmacy_recognitions(
            store_id,
            as_of=as_of,
            kind=to_kind_value(kind),
            status=to_status_value(recognition_status),
            recorded_as_of=recorded_as_of,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.get("/{recognition_id}", response_model=PharmacyRecognitionResponse)
def get_recognition(
    store_id: _StoreId, recognition_id: str, actor: _TenantUser, queries: _Queries
) -> PharmacyRecognitionResponse:
    """法人管理者・店舗管理者・閲覧者が薬局認定1件の最新改訂を参照する。"""
    return to_recognition_response(
        queries.get_pharmacy_recognition(
            store_id,
            recognition_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@vendor_router.post(
    "",
    response_model=PharmacyRecognitionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_recognition_as_vendor(
    store_id: _StoreId,
    body: RegisterPharmacyRecognitionRequest,
    actor: _Vendor,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """ベンダースタッフが店舗の薬局認定を登録する。"""
    return to_recognition_response(
        service.register_pharmacy_recognition(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.patch(
    "/{recognition_id}",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_recognition_as_vendor(
    store_id: _StoreId,
    recognition_id: str,
    body: UpdatePharmacyRecognitionRequest,
    actor: _Vendor,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """ベンダースタッフが店舗の薬局認定を改訂する。"""
    return _update(service, actor, "vendor", None, store_id, recognition_id, body)


@vendor_router.post(
    "/{recognition_id}/confirm",
    response_model=PharmacyRecognitionResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def confirm_recognition_as_vendor(
    store_id: _StoreId,
    recognition_id: str,
    body: ConfirmPharmacyRecognitionRequest,
    actor: _Vendor,
    service: _Commands,
) -> PharmacyRecognitionResponse:
    """ベンダースタッフが申請中の薬局認定を認定確認済みへ確定する。"""
    return _confirm(service, actor, "vendor", None, store_id, recognition_id, body)


@vendor_router.get("", response_model=PharmacyRecognitionListResponse)
def list_recognitions_as_vendor(
    store_id: _StoreId,
    actor: _Vendor,
    queries: _Queries,
    as_of: date | None = None,
    kind: _KindQuery = None,
    recognition_status: _StatusQuery = None,
    recorded_as_of: AwareDatetime | None = None,
) -> PharmacyRecognitionListResponse:
    """ベンダーが店舗の薬局認定を参照する。基準日で有効な認定に絞れる。"""
    return to_recognition_list_response(
        queries.list_pharmacy_recognitions(
            store_id,
            as_of=as_of,
            kind=to_kind_value(kind),
            status=to_status_value(recognition_status),
            recorded_as_of=recorded_as_of,
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get("/{recognition_id}", response_model=PharmacyRecognitionResponse)
def get_recognition_as_vendor(
    store_id: _StoreId, recognition_id: str, actor: _Vendor, queries: _Queries
) -> PharmacyRecognitionResponse:
    """ベンダーが薬局認定1件の最新改訂を参照する。"""
    return to_recognition_response(
        queries.get_pharmacy_recognition(
            store_id,
            recognition_id,
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )
