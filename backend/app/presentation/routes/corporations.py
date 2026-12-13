"""法人 API 用ルーター。入力変換と Command / Query 委譲のみを担う。"""

from datetime import date
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Query, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.corporate.contracts import (
    CorporateRelationQueryPort,
    CorporationCommandPort,
    CorporationQueryPort,
    DataSuccessionCommandPort,
    ListCorporateRelationsQuery,
)
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.store.contracts import (
    CorporationStoreBrandItem,
    StoreBrandCommandPort,
    StoreBrandQueryPort,
)
from app.presentation.dependencies import (
    get_corporate_relation_queries,
    get_corporation_commands,
    get_corporation_queries,
    get_data_succession_commands,
    get_store_brand_commands,
    get_store_brand_queries,
    require_tenant_corporation_reader,
    require_vendor_admin,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.corporate_relations import (
    RelationKind,
    TenantCorporateRelationListResponse,
    TenantCorporateRelationResponse,
)
from app.presentation.dto.corporations import (
    CorporationCreateRequest,
    CorporationHistoryCorrectionRequest,
    CorporationHistoryResponse,
    CorporationListResponse,
    CorporationMergerRequest,
    CorporationResponse,
    CorporationStatusChangeRequest,
    CorporationUpdateRequest,
    CorporationUsageStatusChangeRequest,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.mappers.corporations import (
    to_change_status_input,
    to_change_usage_status_input,
    to_corporation_history_response,
    to_corporation_list_response,
    to_corporation_response,
    to_correction_input,
    to_list_corporations_query,
    to_merger_input,
    to_register_corporation_input,
    to_update_corporation_input,
)

router = APIRouter(
    prefix="/api/corporations",
    tags=["corporations"],
    dependencies=[Depends(require_vendor_user), Depends(verify_csrf_origin)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
)


class CorporationStoreBrandRequest(BaseModel):
    """法人に登録する屋号。"""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)


@router.get("/{corporation_id}/store-brands")
def list_corporation_store_brands(
    corporation_id: str,
    queries: Annotated[StoreBrandQueryPort, Depends(get_store_brand_queries)],
) -> tuple[CorporationStoreBrandItem, ...]:
    """店舗登録に使う法人の屋号を返す。"""
    return queries.list_corporation_brands(corporation_id)


@router.post(
    "/{corporation_id}/store-brands",
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def register_corporation_store_brand(
    corporation_id: str,
    body: CorporationStoreBrandRequest,
    commands: Annotated[StoreBrandCommandPort, Depends(get_store_brand_commands)],
) -> CorporationStoreBrandItem:
    """法人に店舗用の屋号を登録する。"""
    return commands.register_corporation_brand(corporation_id, body.name)


@router.get("", response_model=CorporationListResponse)
def list_corporations(
    queries: Annotated[CorporationQueryPort, Depends(get_corporation_queries)],
    category: Literal["corporation", "individual"] | None = None,
    corporation_status: Annotated[
        Literal["active", "dissolved", "merged_out"] | None,
        Query(alias="status"),
    ] = None,
    usage_status: Literal["not_started", "active", "suspended"] | None = None,
    q: str | None = None,
) -> CorporationListResponse:
    """条件に一致する法人一覧を返す。"""
    result = queries.list_corporations(
        to_list_corporations_query(
            category=category,
            status=corporation_status,
            usage_status=usage_status,
            q=q,
        )
    )
    return to_corporation_list_response(result)


@router.post(
    "",
    response_model=CorporationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def register_corporation(
    payload: CorporationCreateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[CorporationCommandPort, Depends(get_corporation_commands)],
) -> CorporationResponse:
    """新しい法人（または個人開設者）を登録する。"""
    created = commands.register_corporation(
        to_register_corporation_input(payload, recorded_by=principal.user_id)
    )
    return to_corporation_response(created)


@router.get(
    "/{corporation_id}",
    response_model=CorporationResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_corporation(
    corporation_id: str,
    queries: Annotated[CorporationQueryPort, Depends(get_corporation_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> CorporationResponse:
    """指定 ID の法人の現在状態、または指定日に把握していた状態を取得する。"""
    if as_of is not None:
        record = queries.get_corporation_at(corporation_id, as_of, recorded_as_of)
        return to_corporation_response(record.corporation)
    if recorded_as_of is not None:
        raise ApplicationValidationError("記録日時の指定には as_of も必要です。")
    item = queries.get_corporation(corporation_id)
    return to_corporation_response(item)


@router.patch(
    "/{corporation_id}",
    response_model=CorporationResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def update_corporation(
    corporation_id: str,
    payload: CorporationUpdateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[CorporationCommandPort, Depends(get_corporation_commands)],
) -> CorporationResponse:
    """指定 ID の法人基本情報を部分更新する。"""
    updated = commands.update_corporation(
        corporation_id,
        to_update_corporation_input(payload, recorded_by=principal.user_id),
    )
    return to_corporation_response(updated)


@router.patch(
    "/{corporation_id}/status",
    response_model=CorporationResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def change_corporation_status(
    corporation_id: str,
    payload: CorporationStatusChangeRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_admin)],
    commands: Annotated[CorporationCommandPort, Depends(get_corporation_commands)],
) -> CorporationResponse:
    """指定 ID の法人の存続状態を変更する。"""
    updated = commands.change_status(
        corporation_id,
        to_change_status_input(payload, recorded_by=principal.user_id),
    )
    return to_corporation_response(updated)


@router.patch(
    "/{corporation_id}/usage-status",
    response_model=CorporationResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def change_corporation_usage_status(
    corporation_id: str,
    payload: CorporationUsageStatusChangeRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_admin)],
    commands: Annotated[CorporationCommandPort, Depends(get_corporation_commands)],
) -> CorporationResponse:
    """指定 ID の法人のシステム利用状態を変更する。"""
    updated = commands.change_usage_status(
        corporation_id,
        to_change_usage_status_input(payload, recorded_by=principal.user_id),
    )
    return to_corporation_response(updated)


@router.get(
    "/{corporation_id}/history",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_corporation_history(
    corporation_id: str,
    queries: Annotated[CorporationQueryPort, Depends(get_corporation_queries)],
) -> list[CorporationHistoryResponse]:
    """法人の登録・変更・訂正・存続状態の記録を追記順に取得する。"""
    return [to_corporation_history_response(item) for item in queries.list_history(corporation_id)]


@router.patch(
    "/{corporation_id}/history",
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def correct_corporation_history(
    corporation_id: str,
    payload: CorporationHistoryCorrectionRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_admin)],
    commands: Annotated[CorporationCommandPort, Depends(get_corporation_commands)],
) -> CorporationHistoryResponse:
    """指定日を含む確認済みの期間について、過去の名称・所在地・法人番号を訂正する。"""
    record = commands.correct_history(
        corporation_id,
        payload.as_of,
        to_correction_input(payload, recorded_by=principal.user_id),
    )
    return to_corporation_history_response(record)


@router.post(
    "/{corporation_id}/merge",
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def merge_corporation(
    corporation_id: str,
    payload: CorporationMergerRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_admin)],
    succession_commands: Annotated[
        DataSuccessionCommandPort, Depends(get_data_succession_commands)
    ],
) -> CorporationResponse:
    """存続法人・効力日・根拠を記録して吸収合併を確定する。"""
    return to_corporation_response(
        succession_commands.merge_corporation(
            corporation_id,
            to_merger_input(payload, recorded_by=principal.user_id),
            actor_user_id=principal.user_id,
        )
    )


tenant_router = APIRouter(
    prefix="/api/tenant/corporation",
    tags=["tenant-corporation"],
    dependencies=[Depends(require_tenant_corporation_reader)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)


def _require_tenant_id(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。", code="INSUFFICIENT_ROLE")
    return principal.tenant_id


@tenant_router.get("", response_model=CorporationResponse)
def get_my_corporation(
    principal: Annotated[AuthPrincipal, Depends(require_tenant_corporation_reader)],
    queries: Annotated[CorporationQueryPort, Depends(get_corporation_queries)],
) -> CorporationResponse:
    """自法人の登録情報（閲覧専用）を取得する。"""
    tenant_id = _require_tenant_id(principal)
    return to_corporation_response(queries.get_corporation(tenant_id))


@tenant_router.get(
    "/relations",
    response_model=TenantCorporateRelationListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_my_corporation_relations(
    principal: Annotated[AuthPrincipal, Depends(require_tenant_corporation_reader)],
    relation_queries: Annotated[
        CorporateRelationQueryPort, Depends(get_corporate_relation_queries)
    ],
    corp_queries: Annotated[CorporationQueryPort, Depends(get_corporation_queries)],
    as_of: date | None = None,
    relation_type: RelationKind | None = None,
) -> TenantCorporateRelationListResponse:
    """自法人が関わる法人間関係一覧（閲覧専用）を取得する。"""
    tenant_id = _require_tenant_id(principal)
    records = relation_queries.list_relations(
        ListCorporateRelationsQuery(
            corporation_id=tenant_id,
            as_of=as_of,
            relation_type=relation_type,
        )
    )
    corp_names: dict[str, str] = {}

    def _resolve_corp_name(corp_id: str) -> str:
        cached = corp_names.get(corp_id)
        if cached is not None:
            return cached
        try:
            name = corp_queries.get_corporation(corp_id).name
        except ApplicationNotFoundError:
            name = corp_id
        corp_names[corp_id] = name
        return name

    items = [
        TenantCorporateRelationResponse(
            id=record.id,
            source_corporation_id=record.source_corporation_id,
            source_corporation_name=_resolve_corp_name(record.source_corporation_id),
            target_corporation_id=record.target_corporation_id,
            target_corporation_name=_resolve_corp_name(record.target_corporation_id),
            relation_type=cast(RelationKind, record.relation_type),
            valid_from=record.valid_from,
            valid_to=record.valid_to,
            evidence=record.evidence,
            recorded_at=record.recorded_at,
        )
        for record in records
    ]
    return TenantCorporateRelationListResponse(items=items, total=len(items))
