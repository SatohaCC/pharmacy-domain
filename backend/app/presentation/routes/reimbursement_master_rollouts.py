"""ベンダー向け算定用マスタ配信・店舗別適用確認 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status

from app.application.auth.contracts import AuthPrincipal
from app.application.corporate.contracts import (
    ReimbursementMasterRolloutCommandPort,
    ReimbursementMasterRolloutQueryPort,
)
from app.presentation.dependencies import (
    get_reimbursement_master_rollout_commands,
    get_reimbursement_master_rollout_queries,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.reimbursement_master_rollouts import (
    KIND_PATTERN,
    MarkStoreMasterApplicationAppliedRequest,
    MarkStoreMasterApplicationFailedRequest,
    RegisterReimbursementMasterRolloutRequest,
    ReimbursementMasterRolloutListResponse,
    ReimbursementMasterRolloutResponse,
    RetryStoreMasterApplicationRequest,
    StoreMasterApplicationResponse,
)
from app.presentation.mappers.reimbursement_master_rollouts import (
    to_application_response,
    to_applied_input,
    to_failed_input,
    to_list_query,
    to_register_input,
    to_retry_input,
    to_rollout_list_response,
    to_rollout_response,
)


def _commands(request: Request) -> ReimbursementMasterRolloutCommandPort:
    return get_reimbursement_master_rollout_commands(request)


def _queries(request: Request) -> ReimbursementMasterRolloutQueryPort:
    return get_reimbursement_master_rollout_queries(request)


_Commands = Annotated[ReimbursementMasterRolloutCommandPort, Depends(_commands)]
_Queries = Annotated[ReimbursementMasterRolloutQueryPort, Depends(_queries)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]
_RolloutId = Annotated[str, Path(pattern=r"[^\s/]+")]
_ApplicationId = Annotated[str, Path(pattern=r"[^\s/]+")]
_KindQuery = Annotated[str | None, Query(pattern=KIND_PATTERN)]

router = APIRouter(
    prefix="/api/vendor/reimbursement-master-rollouts",
    tags=["vendor-reimbursement-master-rollouts"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post(
    "",
    response_model=ReimbursementMasterRolloutResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_rollout(
    body: RegisterReimbursementMasterRolloutRequest,
    actor: _Vendor,
    service: _Commands,
) -> ReimbursementMasterRolloutResponse:
    """ベンダースタッフが算定用マスタ配信版を登録し対象店舗へ配信する。"""
    return to_rollout_response(
        service.register_rollout(
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@router.get("", response_model=ReimbursementMasterRolloutListResponse)
def list_rollouts(
    actor: _Vendor,
    queries: _Queries,
    kind: _KindQuery = None,
    region: str | None = Query(default=None, max_length=100),
    store_id: str | None = Query(default=None, max_length=128),
) -> ReimbursementMasterRolloutListResponse:
    """ベンダーが配信版一覧を種別・地域・店舗で絞り込む。"""
    return to_rollout_list_response(
        queries.list_rollouts(
            to_list_query(kind=kind, region=region, store_id=store_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@router.get("/{rollout_id}", response_model=ReimbursementMasterRolloutResponse)
def get_rollout(
    rollout_id: _RolloutId, actor: _Vendor, queries: _Queries
) -> ReimbursementMasterRolloutResponse:
    """ベンダーが配信版1件と店舗別適用記録を参照する。"""
    return to_rollout_response(
        queries.get_rollout(
            rollout_id,
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@router.post(
    "/{rollout_id}/store-applications/{application_id}/applied",
    response_model=StoreMasterApplicationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def mark_applied(
    rollout_id: _RolloutId,
    application_id: _ApplicationId,
    body: MarkStoreMasterApplicationAppliedRequest,
    actor: _Vendor,
    service: _Commands,
) -> StoreMasterApplicationResponse:
    """ベンダースタッフが店舗への適用完了を記録する。"""
    return to_application_response(
        service.mark_applied(
            rollout_id,
            application_id,
            to_applied_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@router.post(
    "/{rollout_id}/store-applications/{application_id}/failed",
    response_model=StoreMasterApplicationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def mark_failed(
    rollout_id: _RolloutId,
    application_id: _ApplicationId,
    body: MarkStoreMasterApplicationFailedRequest,
    actor: _Vendor,
    service: _Commands,
) -> StoreMasterApplicationResponse:
    """ベンダースタッフが店舗への配信失敗と理由を記録する。"""
    return to_application_response(
        service.mark_failed(
            rollout_id,
            application_id,
            to_failed_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@router.post(
    "/{rollout_id}/store-applications/{application_id}/retry",
    response_model=StoreMasterApplicationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def retry_application(
    rollout_id: _RolloutId,
    application_id: _ApplicationId,
    body: RetryStoreMasterApplicationRequest,
    actor: _Vendor,
    service: _Commands,
) -> StoreMasterApplicationResponse:
    """ベンダースタッフが配信失敗の店舗だけを再配信する。"""
    return to_application_response(
        service.retry_application(
            rollout_id,
            application_id,
            to_retry_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )
