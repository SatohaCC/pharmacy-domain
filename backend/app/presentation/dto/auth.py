"""共通認証 API の Pydantic DTO 定義。"""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, Secret


class AuthLoginRequest(BaseModel):
    """共通ログインリクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, min_length=1, max_length=254)
    login_id: str | None = Field(default=None, min_length=1, max_length=254)
    password: Secret[Annotated[str, Field(min_length=1, max_length=128)]]
    scope_type: Literal["vendor", "tenant"] = "vendor"
    tenant_id: str | None = None
    corporation_key: str | None = Field(default=None, min_length=1, max_length=32)


def _default_vendor_roles() -> list[Literal["vendor_admin", "vendor_member"]]:
    return ["vendor_member"]


class CreateVendorUserV2Request(BaseModel):
    """ベンダー社員アカウント発行リクエスト DTO（ロール配列対応）。"""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=100)
    roles: list[Literal["vendor_admin", "vendor_member"]] = Field(
        default_factory=_default_vendor_roles,
        min_length=1,
    )
    password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]
    valid_until: date | None = None


class AuthUserResponse(BaseModel):
    """共通認証ユーザーレスポンス DTO。"""

    id: str
    email: str | None
    login_id: str | None = None
    display_name: str
    affiliation_type: Literal["vendor", "tenant"]
    tenant_id: str | None
    roles: list[Literal["vendor_admin", "vendor_member", "tenant_admin", "tenant_viewer"]]
    status: Literal["active", "disabled"]
    created_at: AwareDatetime
    updated_at: AwareDatetime
    valid_until: date | None = None
    must_change_password: bool = False


class ChangePasswordRequest(BaseModel):
    """認証済みユーザー自身によるパスワード変更リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    current_password: Secret[Annotated[str, Field(min_length=1, max_length=128)]]
    new_password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]


class AuthSessionResponse(BaseModel):
    """ログイン・トークン更新成功時のレスポンス DTO。"""

    user: AuthUserResponse
    access_token_expires_in_seconds: int
    refresh_token_expires_in_seconds: int


class AuthUserListResponse(BaseModel):
    """共通認証ユーザー一覧レスポンス DTO。"""

    items: list[AuthUserResponse]
    total: int


class UpdateVendorUserRequest(BaseModel):
    """ベンダー社員アカウントのロール・利用終了日更新リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    roles: list[Literal["vendor_admin", "vendor_member"]] | None = Field(default=None, min_length=1)
    valid_until: date | None = None


class ResetVendorUserPasswordRequest(BaseModel):
    """ベンダー社員アカウントの仮パスワード再設定リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    password: Secret[Annotated[str, Field(min_length=13, max_length=128)]]
