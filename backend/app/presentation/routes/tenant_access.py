"""法人職種・管理者区分・直接操作権限・監査記録 API ルーター。"""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.tenant_access.contracts import (
    ApplyJobTitleDefaultsInput,
    ApplyJobTitleDefaultsResult,
    AuditOperationTypeLiteral,
    AuditReviewRecordView,
    AuthorizeDelegatedSupportUseInput,
    ComprehensiveAuditLogView,
    CorporationRoleLiteral,
    CreateAuditReviewInput,
    CreateDelegatedSupportSessionInput,
    CreateJobTitleInput,
    DelegatedSupportAuthorizationView,
    DelegatedSupportOperationLiteral,
    DelegatedSupportSessionView,
    DelegatedSupportStatusLiteral,
    DirectPermissionSpec,
    JobTitleDefaultOperationLiteral,
    JobTitleView,
    ListComprehensiveAuditLogsQuery,
    ListDelegatedSupportSessionsQuery,
    ListPermissionAuditLogsQuery,
    PermissionAuditLogView,
    PermissionTargetScopeLiteral,
    StoreClosedViewOptionView,
    SuspiciousAccessReportView,
    SyncAccountPermissionsInput,
    TenantAccessPort,
    TenantAccountAccessView,
    TenantOperationLiteral,
    TenantStoreDetailView,
    TenantStoresLandingView,
    UpdateJobTitleInput,
)
from app.presentation.dependencies import (
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse


class CreateAuditReviewRequest(BaseModel):
    """不審アクセス定期レビュー記録の作成リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    period_from: date
    period_to: date
    summary_note: str = Field(min_length=1, max_length=2000)


class CreateDelegatedSupportSessionRequest(BaseModel):
    """保守代行セッションの発行要求リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    vendor_user_id: str
    reason: str = Field(min_length=1, max_length=500)
    allowed_operations: list[DelegatedSupportOperationLiteral] = Field(min_length=1)
    valid_from: datetime
    valid_to: datetime
    store_id: str | None = None


class AuthorizeDelegatedSupportUseRequest(BaseModel):
    """保守代行セッションを利用した操作実行の検証リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    operation: DelegatedSupportOperationLiteral
    store_id: str | None = None


class SetClosedViewOptionRequest(BaseModel):
    """閉店・休止店舗の閲覧契約オプション更新リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    enabled: bool


class CreateJobTitleRequest(BaseModel):
    """新規職種・既定権限テンプレート作成リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    default_operations: list[JobTitleDefaultOperationLiteral] = Field(default_factory=list)


class UpdateJobTitleRequest(BaseModel):
    """職種・既定権限テンプレート更新リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    default_operations: list[JobTitleDefaultOperationLiteral] = Field(default_factory=list)


class ApplyJobTitleDefaultsRequest(BaseModel):
    """職種既定権限の既存アカウント反映リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    target_user_ids: list[str] = Field(default_factory=list)
    store_ids: list[str] = Field(default_factory=list)


class SetAccountJobTitleRequest(BaseModel):
    """アカウントの職種紐付け変更リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    job_title_id: str | None = None


class SetCorporationRoleRequest(BaseModel):
    """法人権限区分（法人管理者・法人一般者・なし）更新リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    role: CorporationRoleLiteral


class DirectPermissionRequest(BaseModel):
    """直接操作権限の付与・取消リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    operation: TenantOperationLiteral
    target_scope: PermissionTargetScopeLiteral
    store_id: str | None = None
    conditions: dict[str, bool | str] | None = None
    valid_from: date | None = None
    valid_to: date | None = None

    def to_spec(self) -> DirectPermissionSpec:
        """公開入力契約へ変換する。"""
        return DirectPermissionSpec(
            operation=self.operation,
            target_scope=self.target_scope,
            store_id=self.store_id,
            conditions=self.conditions,
            valid_from=self.valid_from,
            valid_to=self.valid_to,
            valid_from_set="valid_from" in self.model_fields_set,
            valid_to_set="valid_to" in self.model_fields_set,
        )


class SyncAccountPermissionsRequest(BaseModel):
    """管理者確認後の操作権限一括同期リクエスト。"""

    model_config = ConfigDict(extra="forbid")

    permissions: list[DirectPermissionRequest] = Field(default_factory=list)
    scope_store_id: str | None = None


def _service(request: Request) -> TenantAccessPort:
    service: TenantAccessPort = request.app.state.tenant_access_service
    return service


def _tenant(actor: AuthPrincipal) -> str:
    if actor.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return actor.tenant_id


_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_VendorUser = Annotated[AuthPrincipal, Depends(require_vendor_user)]
_Service = Annotated[TenantAccessPort, Depends(_service)]

router = APIRouter(
    prefix="/api/tenant/access",
    tags=["tenant-access"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.get("/me")
def get_my_access(actor: _TenantUser, service: _Service) -> TenantAccountAccessView:
    """ログイン中ユーザー自身の管理者区分・職種・有効操作権限を返す。"""
    return service.get_my_access(actor.user_id, _tenant(actor))


@router.get("/job-titles")
def list_job_titles(actor: _TenantUser, service: _Service) -> tuple[JobTitleView, ...]:
    """自法人の職種と既定権限テンプレート一覧を返す。"""
    return service.list_job_titles(actor.user_id, _tenant(actor))


@router.post(
    "/job-titles",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def create_job_title(
    body: CreateJobTitleRequest, actor: _TenantUser, service: _Service
) -> JobTitleView:
    """法人管理者が自法人の新規職種を作成する。"""
    return service.create_job_title(
        actor.user_id,
        _tenant(actor),
        CreateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@router.patch(
    "/job-titles/{job_title_id}",
    dependencies=[Depends(verify_csrf_origin)],
)
def update_job_title(
    job_title_id: str,
    body: UpdateJobTitleRequest,
    actor: _TenantUser,
    service: _Service,
) -> JobTitleView:
    """法人管理者が職種名・既定権限を更新する（既存アカウント権限は維持）。"""
    return service.update_job_title(
        actor.user_id,
        _tenant(actor),
        job_title_id,
        UpdateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@router.post(
    "/job-titles/{job_title_id}/apply-defaults",
    dependencies=[Depends(verify_csrf_origin)],
)
def apply_job_title_defaults(
    job_title_id: str,
    body: ApplyJobTitleDefaultsRequest,
    actor: _TenantUser,
    service: _Service,
) -> ApplyJobTitleDefaultsResult:
    """法人管理者が職種の既定権限を既存アカウントへ明示的に反映する。"""
    return service.apply_job_title_defaults(
        actor.user_id,
        _tenant(actor),
        job_title_id,
        ApplyJobTitleDefaultsInput(
            target_user_ids=tuple(body.target_user_ids),
            store_ids=tuple(body.store_ids),
        ),
    )


@router.get("/accounts")
def list_accounts_access(
    actor: _TenantUser, service: _Service
) -> tuple[TenantAccountAccessView, ...]:
    """自法人アカウント一覧と操作権限を返す。"""
    return service.list_accounts_access(actor.user_id, _tenant(actor))


@router.get("/accounts/{user_id}")
def get_account_access(
    user_id: str, actor: _TenantUser, service: _Service
) -> TenantAccountAccessView:
    """対象アカウントの職種・管理者区分・操作権限を返す。"""
    return service.get_account_access(actor.user_id, _tenant(actor), user_id)


@router.put(
    "/accounts/{user_id}/job-title",
    dependencies=[Depends(verify_csrf_origin)],
)
def set_account_job_title(
    user_id: str,
    body: SetAccountJobTitleRequest,
    actor: _TenantUser,
    service: _Service,
) -> TenantAccountAccessView:
    """アカウントの職種紐付けを更新する（保存済み権限は変更しない）。"""
    return service.set_account_job_title(actor.user_id, _tenant(actor), user_id, body.job_title_id)


@router.put(
    "/accounts/{user_id}/corporation-role",
    dependencies=[Depends(verify_csrf_origin)],
)
def set_corporation_role(
    user_id: str,
    body: SetCorporationRoleRequest,
    actor: _TenantUser,
    service: _Service,
) -> TenantAccountAccessView:
    """法人管理者が対象アカウントの法人権限区分を更新する。"""
    return service.set_corporation_role(actor.user_id, _tenant(actor), user_id, body.role)


@router.put(
    "/accounts/{user_id}/store-admins/{store_id}",
    dependencies=[Depends(verify_csrf_origin)],
)
def grant_store_admin(
    user_id: str, store_id: str, actor: _TenantUser, service: _Service
) -> TenantAccountAccessView:
    """法人管理者が対象店舗の店舗管理者権限を付与する。"""
    return service.grant_store_admin(actor.user_id, _tenant(actor), user_id, store_id)


@router.delete(
    "/accounts/{user_id}/store-admins/{store_id}",
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_store_admin(
    user_id: str, store_id: str, actor: _TenantUser, service: _Service
) -> TenantAccountAccessView:
    """法人管理者が対象店舗の店舗管理者権限を取り消す。"""
    return service.revoke_store_admin(actor.user_id, _tenant(actor), user_id, store_id)


@router.post(
    "/accounts/{user_id}/permissions/grant",
    dependencies=[Depends(verify_csrf_origin)],
)
def grant_permission(
    user_id: str,
    body: DirectPermissionRequest,
    actor: _TenantUser,
    service: _Service,
) -> TenantAccountAccessView:
    """個人アカウントへ直接操作権限を付与する。"""
    return service.grant_permission(actor.user_id, _tenant(actor), user_id, body.to_spec())


@router.post(
    "/accounts/{user_id}/permissions/revoke",
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_permission(
    user_id: str,
    body: DirectPermissionRequest,
    actor: _TenantUser,
    service: _Service,
) -> TenantAccountAccessView:
    """個人アカウントから直接操作権限を取り消す。"""
    return service.revoke_permission(actor.user_id, _tenant(actor), user_id, body.to_spec())


@router.post(
    "/accounts/{user_id}/permissions/sync",
    dependencies=[Depends(verify_csrf_origin)],
)
def sync_account_permissions(
    user_id: str,
    body: SyncAccountPermissionsRequest,
    actor: _TenantUser,
    service: _Service,
) -> TenantAccountAccessView:
    """管理者確認後の操作権限セットを一括反映する。"""
    return service.sync_account_permissions(
        actor.user_id,
        _tenant(actor),
        user_id,
        SyncAccountPermissionsInput(
            permissions=tuple(item.to_spec() for item in body.permissions),
            scope_store_id=body.scope_store_id,
        ),
    )


@router.get("/audit-logs")
def list_audit_logs(
    actor: _TenantUser,
    service: _Service,
    target_user_id: str | None = None,
    store_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> tuple[PermissionAuditLogView, ...]:
    """権限付与・取消の監査記録を照会する。"""
    return service.list_audit_logs(
        actor.user_id,
        _tenant(actor),
        ListPermissionAuditLogsQuery(
            target_user_id=target_user_id,
            store_id=store_id,
            limit=limit,
        ),
    )


@router.get("/comprehensive-audit-logs")
def list_comprehensive_audit_logs(
    actor: _TenantUser,
    service: _Service,
    operation_type: AuditOperationTypeLiteral | None = None,
    actor_user_id: str | None = None,
    store_id: str | None = None,
    proxy_only: bool = False,
    only_anomalies: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> tuple[ComprehensiveAuditLogView, ...]:
    """認証・閲覧・更新・確定・権限変更等の包括的監査ログを照会する。"""
    return service.list_comprehensive_audit_logs(
        actor.user_id,
        _tenant(actor),
        ListComprehensiveAuditLogsQuery(
            operation_type=operation_type,
            actor_user_id=actor_user_id,
            store_id=store_id,
            proxy_only=proxy_only,
            only_anomalies=only_anomalies,
            limit=limit,
        ),
    )


@router.get("/suspicious-access")
def get_suspicious_access_report(
    actor: _TenantUser,
    service: _Service,
) -> SuspiciousAccessReportView:
    """不審アクセス検知ビューと定期レビュー履歴を取得する。"""
    return service.get_suspicious_access_report(actor.user_id, _tenant(actor))


@router.post(
    "/audit-reviews",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def create_audit_review(
    body: CreateAuditReviewRequest,
    actor: _TenantUser,
    service: _Service,
) -> AuditReviewRecordView:
    """不審アクセス定期レビュー記録を登録する。"""
    return service.create_audit_review(
        actor.user_id,
        _tenant(actor),
        CreateAuditReviewInput(
            period_from=body.period_from,
            period_to=body.period_to,
            summary_note=body.summary_note,
        ),
    )


@router.post(
    "/delegated-support-sessions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def request_delegated_support_session(
    body: CreateDelegatedSupportSessionRequest,
    actor: _TenantUser,
    service: _Service,
) -> DelegatedSupportSessionView:
    """法人管理者が保守代行セッションの発行要求を作成する（承認待ち状態）。"""
    return service.request_delegated_support_session(
        actor.user_id,
        _tenant(actor),
        CreateDelegatedSupportSessionInput(
            vendor_user_id=body.vendor_user_id,
            reason=body.reason,
            allowed_operations=tuple(body.allowed_operations),
            valid_from=body.valid_from,
            valid_to=body.valid_to,
            store_id=body.store_id,
        ),
    )


@router.get("/delegated-support-sessions")
def list_delegated_support_sessions(
    actor: _TenantUser,
    service: _Service,
    status: DelegatedSupportStatusLiteral | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> tuple[DelegatedSupportSessionView, ...]:
    """自法人の保守代行セッション一覧を照会する。"""
    return service.list_delegated_support_sessions(
        actor.user_id,
        _tenant(actor),
        ListDelegatedSupportSessionsQuery(status=status, limit=limit),
    )


@router.post(
    "/delegated-support-sessions/{session_id}/approve",
    dependencies=[Depends(verify_csrf_origin)],
)
def approve_delegated_support_session(
    session_id: str, actor: _TenantUser, service: _Service
) -> DelegatedSupportSessionView:
    """法人管理者が保守代行セッションの発行要求を承認する。"""
    return service.approve_delegated_support_session(actor.user_id, _tenant(actor), session_id)


@router.post(
    "/delegated-support-sessions/{session_id}/start",
    dependencies=[Depends(verify_csrf_origin)],
)
def start_delegated_support_session(
    session_id: str, actor: _TenantUser, service: _Service
) -> DelegatedSupportSessionView:
    """法人管理者が承認済みの保守代行セッションを開始する。"""
    return service.start_delegated_support_session(actor.user_id, _tenant(actor), session_id)


@router.post(
    "/delegated-support-sessions/{session_id}/end",
    dependencies=[Depends(verify_csrf_origin)],
)
def end_delegated_support_session(
    session_id: str, actor: _TenantUser, service: _Service
) -> DelegatedSupportSessionView:
    """法人管理者が実行中の保守代行セッションを終了する。"""
    return service.end_delegated_support_session(actor.user_id, _tenant(actor), session_id)


@router.post(
    "/delegated-support-sessions/{session_id}/revoke",
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_delegated_support_session(
    session_id: str, actor: _TenantUser, service: _Service
) -> DelegatedSupportSessionView:
    """法人管理者が保守代行セッションを取り消す。"""
    return service.revoke_delegated_support_session(actor.user_id, _tenant(actor), session_id)


@router.post(
    "/delegated-support-sessions/{session_id}/authorize-use",
    dependencies=[Depends(verify_csrf_origin)],
)
def authorize_delegated_support_use(
    session_id: str,
    body: AuthorizeDelegatedSupportUseRequest,
    actor: _TenantUser,
    service: _Service,
) -> DelegatedSupportAuthorizationView:
    """保守代行セッションを利用した操作実行の可否を検証し、結果を監査記録する。"""
    return service.authorize_delegated_support_use(
        actor.user_id,
        _tenant(actor),
        session_id,
        AuthorizeDelegatedSupportUseInput(
            operation=body.operation,
            store_id=body.store_id,
        ),
    )


vendor_router = APIRouter(
    prefix="/api/stores",
    tags=["stores"],
    dependencies=[Depends(require_vendor_user)],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)


@vendor_router.get("/{store_id}/closed-view-option")
def get_store_closed_view_option(store_id: str, service: _Service) -> StoreClosedViewOptionView:
    """店舗の閉店・休止店舗閲覧オプション設定を取得する。"""
    return service.get_store_closed_view_option(store_id)


@vendor_router.put(
    "/{store_id}/closed-view-option",
    dependencies=[Depends(verify_csrf_origin)],
)
def set_store_closed_view_option(
    store_id: str,
    body: SetClosedViewOptionRequest,
    actor: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    service: _Service,
) -> StoreClosedViewOptionView:
    """店舗の閉店・休止店舗閲覧オプション設定を更新する。"""
    return service.set_store_closed_view_option(actor.user_id, store_id, enabled=body.enabled)


tenant_stores_router = APIRouter(
    prefix="/api/tenant/stores",
    tags=["tenant-access"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)


@tenant_stores_router.get("")
def list_accessible_stores(actor: _TenantUser, service: _Service) -> TenantStoresLandingView:
    """ログイン後の法人ユーザーが利用可能な店舗一覧と遷移先判定を返す。"""
    return service.list_accessible_stores(actor.user_id, _tenant(actor))


@tenant_stores_router.get("/{store_id}")
def get_accessible_store(
    store_id: str, actor: _TenantUser, service: _Service
) -> TenantStoreDetailView:
    """対象店舗へのアクセス権限・営業状態・閲覧オプションを検証し詳細を返す。"""
    return service.get_accessible_store(actor.user_id, _tenant(actor), store_id)


@tenant_stores_router.put(
    "/{store_id}/last-visit",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def record_store_visit(store_id: str, actor: _TenantUser, service: _Service) -> None:
    """認可済みの店舗画面を開いたことを本人の最終利用店舗として記録する。"""
    service.record_store_visit(actor.user_id, _tenant(actor), store_id)


vendor_access_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/access",
    tags=["tenant-access"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_access_router.get("/job-titles")
def list_vendor_job_titles(
    corporation_id: str, actor: _VendorUser, service: _Service
) -> tuple[JobTitleView, ...]:
    """ベンダーが対象法人の職種と既定権限テンプレート一覧を返す。"""
    return service.list_vendor_job_titles(actor.user_id, corporation_id)


@vendor_access_router.post(
    "/job-titles",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def create_vendor_job_title(
    corporation_id: str,
    body: CreateJobTitleRequest,
    actor: _VendorUser,
    service: _Service,
) -> JobTitleView:
    """ベンダーが対象法人の新規職種を作成する。"""
    return service.create_vendor_job_title(
        actor.user_id,
        corporation_id,
        CreateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@vendor_access_router.patch(
    "/job-titles/{job_title_id}",
    dependencies=[Depends(verify_csrf_origin)],
)
def update_vendor_job_title(
    corporation_id: str,
    job_title_id: str,
    body: UpdateJobTitleRequest,
    actor: _VendorUser,
    service: _Service,
) -> JobTitleView:
    """ベンダーが対象法人の職種名・既定権限を更新する。"""
    return service.update_vendor_job_title(
        actor.user_id,
        corporation_id,
        job_title_id,
        UpdateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@vendor_access_router.post(
    "/job-titles/{job_title_id}/apply-defaults",
    dependencies=[Depends(verify_csrf_origin)],
)
def apply_vendor_job_title_defaults(
    corporation_id: str,
    job_title_id: str,
    body: ApplyJobTitleDefaultsRequest,
    actor: _VendorUser,
    service: _Service,
) -> ApplyJobTitleDefaultsResult:
    """ベンダーが対象法人の職種既定権限を既存アカウントへ反映する。"""
    return service.apply_vendor_job_title_defaults(
        actor.user_id,
        corporation_id,
        job_title_id,
        ApplyJobTitleDefaultsInput(
            target_user_ids=tuple(body.target_user_ids),
            store_ids=tuple(body.store_ids),
        ),
    )


@vendor_access_router.get("/accounts/{user_id}")
def get_vendor_account_access(
    corporation_id: str, user_id: str, actor: _VendorUser, service: _Service
) -> TenantAccountAccessView:
    """ベンダーが対象法人アカウントの職種・管理者区分・操作権限を返す。"""
    return service.get_vendor_account_access(actor.user_id, corporation_id, user_id)


@vendor_access_router.put(
    "/accounts/{user_id}/job-title",
    dependencies=[Depends(verify_csrf_origin)],
)
def set_vendor_account_job_title(
    corporation_id: str,
    user_id: str,
    body: SetAccountJobTitleRequest,
    actor: _VendorUser,
    service: _Service,
) -> TenantAccountAccessView:
    """ベンダーが対象法人アカウントの職種紐付けを更新する。"""
    return service.set_vendor_account_job_title(
        actor.user_id, corporation_id, user_id, body.job_title_id
    )


@vendor_access_router.get("/delegated-support-sessions")
def list_vendor_delegated_support_sessions(
    corporation_id: str, actor: _VendorUser, service: _Service
) -> tuple[DelegatedSupportSessionView, ...]:
    """ベンダーユーザーが対象法人の自身の保守代行セッション一覧を照会する。"""
    return service.list_own_delegated_support_sessions(actor.user_id, corporation_id)


@vendor_access_router.post(
    "/delegated-support-sessions/{session_id}/authorize-use",
    dependencies=[Depends(verify_csrf_origin)],
)
def authorize_vendor_delegated_support_use(
    corporation_id: str,
    session_id: str,
    body: AuthorizeDelegatedSupportUseRequest,
    actor: _VendorUser,
    service: _Service,
) -> DelegatedSupportAuthorizationView:
    """保守代行者が自身の保守代行セッションの利用可否を確認し、結果を監査記録する。"""
    return service.authorize_delegated_support_use(
        actor.user_id,
        corporation_id,
        session_id,
        AuthorizeDelegatedSupportUseInput(
            operation=body.operation,
            store_id=body.store_id,
        ),
    )


vendor_default_job_titles_router = APIRouter(
    prefix="/api/vendor/default-job-titles",
    tags=["tenant-access"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_default_job_titles_router.get("")
def list_vendor_default_job_titles(
    actor: _VendorUser, service: _Service
) -> tuple[JobTitleView, ...]:
    """ベンダー管理のデフォルト職種・既定権限一覧を返す。"""
    return service.list_vendor_default_job_titles(actor.user_id)


@vendor_default_job_titles_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def create_vendor_default_job_title(
    body: CreateJobTitleRequest,
    actor: _VendorUser,
    service: _Service,
) -> JobTitleView:
    """ベンダー管理のデフォルト職種・既定権限を作成する。"""
    return service.create_vendor_default_job_title(
        actor.user_id,
        CreateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@vendor_default_job_titles_router.patch(
    "/{default_job_title_id}",
    dependencies=[Depends(verify_csrf_origin)],
)
def update_vendor_default_job_title(
    default_job_title_id: str,
    body: UpdateJobTitleRequest,
    actor: _VendorUser,
    service: _Service,
) -> JobTitleView:
    """ベンダー管理のデフォルト職種・既定権限を更新する。"""
    return service.update_vendor_default_job_title(
        actor.user_id,
        default_job_title_id,
        UpdateJobTitleInput(
            name=body.name,
            default_operations=tuple(body.default_operations),
        ),
    )


@vendor_default_job_titles_router.delete(
    "/{default_job_title_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def delete_vendor_default_job_title(
    default_job_title_id: str,
    actor: _VendorUser,
    service: _Service,
) -> None:
    """ベンダー管理のデフォルト職種・既定権限を削除する。"""
    service.delete_vendor_default_job_title(actor.user_id, default_job_title_id)
