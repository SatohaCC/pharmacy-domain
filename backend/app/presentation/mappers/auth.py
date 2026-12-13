"""共通認証 API の DTO ⇔ 公開契約変換マッパー。"""

from app.application.auth.contracts import (
    AuthLoginInput,
    AuthSessionView,
    AuthUserListResult,
    AuthUserView,
    ChangePasswordInput,
    CreateVendorUserInput,
    ResetVendorUserPasswordInput,
    UpdateVendorUserInput,
)
from app.presentation.dto.auth import (
    AuthLoginRequest,
    AuthSessionResponse,
    AuthUserListResponse,
    AuthUserResponse,
    ChangePasswordRequest,
    CreateVendorUserV2Request,
    ResetVendorUserPasswordRequest,
    UpdateVendorUserRequest,
)


def to_auth_login_input(
    payload: AuthLoginRequest,
    *,
    client_cert_corporation_key: str | None = None,
    client_cert_fingerprint: str | None = None,
) -> AuthLoginInput:
    """ログイン DTO をユースケース入力へ変換する。"""
    return AuthLoginInput(
        email=payload.email,
        login_id=payload.login_id,
        password=payload.password.get_secret_value(),
        scope_type=payload.scope_type,
        tenant_id=payload.tenant_id,
        corporation_key=payload.corporation_key,
        client_cert_corporation_key=client_cert_corporation_key,
        client_cert_fingerprint=client_cert_fingerprint,
    )


def to_create_vendor_user_v2_input(payload: CreateVendorUserV2Request) -> CreateVendorUserInput:
    """社員発行 DTO をユースケース入力へ変換する。"""
    return CreateVendorUserInput(
        email=payload.email,
        display_name=payload.display_name,
        roles=tuple(payload.roles),
        password=payload.password.get_secret_value(),
        valid_until=payload.valid_until,
    )


def to_update_vendor_user_input(payload: UpdateVendorUserRequest) -> UpdateVendorUserInput:
    """社員更新 DTO をユースケース入力へ変換する。"""
    return UpdateVendorUserInput(
        roles=tuple(payload.roles) if payload.roles is not None else None,
        valid_until=payload.valid_until,
        update_valid_until="valid_until" in payload.model_fields_set,
    )


def to_reset_vendor_user_password_input(
    payload: ResetVendorUserPasswordRequest,
) -> ResetVendorUserPasswordInput:
    """社員パスワード再設定 DTO をユースケース入力へ変換する。"""
    return ResetVendorUserPasswordInput(password=payload.password.get_secret_value())


def to_auth_user_response(view: AuthUserView) -> AuthUserResponse:
    """AuthUserView をレスポンス DTO へ変換する。"""
    return AuthUserResponse(
        id=view.id,
        email=view.email,
        login_id=view.login_id,
        display_name=view.display_name,
        affiliation_type=view.affiliation_type,
        tenant_id=view.tenant_id,
        roles=list(view.roles),
        status=view.status,
        created_at=view.created_at,
        updated_at=view.updated_at,
        valid_until=view.valid_until,
        must_change_password=view.must_change_password,
    )


def to_change_password_input(payload: ChangePasswordRequest) -> ChangePasswordInput:
    """パスワード変更 DTO をユースケース入力へ変換する。"""
    return ChangePasswordInput(
        current_password=payload.current_password.get_secret_value(),
        new_password=payload.new_password.get_secret_value(),
    )


def to_auth_session_response(session: AuthSessionView) -> AuthSessionResponse:
    """AuthSessionView を公開セッションレスポンス DTO へ変換する（生トークン除外）。"""
    return AuthSessionResponse(
        user=to_auth_user_response(session.user),
        access_token_expires_in_seconds=session.access_token_expires_in_seconds,
        refresh_token_expires_in_seconds=session.refresh_token_expires_in_seconds,
    )


def to_auth_user_list_response(result: AuthUserListResult) -> AuthUserListResponse:
    """AuthUserListResult を一覧レスポンス DTO へ変換する。"""
    return AuthUserListResponse(
        items=[to_auth_user_response(item) for item in result.items],
        total=result.total,
    )
