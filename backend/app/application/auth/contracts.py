"""共通認証・スコープ付きロールの公開入出力契約および Inbound Port 定義。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, Protocol

type AffiliationTypeLiteral = Literal["vendor", "tenant"]
type RoleNameLiteral = Literal[
    "vendor_admin",
    "vendor_member",
    "tenant_admin",
    "tenant_viewer",
]
type VendorRoleNameLiteral = Literal["vendor_admin", "vendor_member"]
type UserStatusLiteral = Literal["active", "disabled"]
type TerminalCertificateStatusLiteral = Literal["active", "revoked"]


@dataclass(frozen=True, slots=True)
class AuthUserView:
    """外部公開用の共通認証ユーザー表現。"""

    id: str
    email: str | None
    display_name: str
    affiliation_type: AffiliationTypeLiteral
    tenant_id: str | None
    roles: tuple[RoleNameLiteral, ...]
    status: UserStatusLiteral
    created_at: datetime
    updated_at: datetime
    login_id: str | None = None
    valid_until: date | None = None
    must_change_password: bool = False


@dataclass(frozen=True, slots=True)
class AuthPrincipal:
    """アクセストークン検証済みの認証主体情報。"""

    user_id: str
    email: str | None
    display_name: str
    scope_type: AffiliationTypeLiteral
    tenant_id: str | None
    roles: tuple[RoleNameLiteral, ...]
    login_id: str | None = None
    must_change_password: bool = False


@dataclass(frozen=True, slots=True, repr=False)
class AuthSessionView:
    """ログイン・リフレッシュ成功時の認証セッション結果。"""

    user: AuthUserView
    access_token: str
    refresh_token: str
    access_token_expires_in_seconds: int
    refresh_token_expires_in_seconds: int


@dataclass(frozen=True, slots=True, repr=False)
class BootstrapVendorAdminInput:
    """初期ベンダー管理者アカウント発行コマンド入力。"""

    email: str
    display_name: str
    password: str


@dataclass(frozen=True, slots=True, repr=False)
class AuthLoginInput:
    """共通ログインコマンド入力。"""

    password: str
    email: str | None = None
    login_id: str | None = None
    scope_type: AffiliationTypeLiteral = "vendor"
    tenant_id: str | None = None
    corporation_key: str | None = None
    client_cert_corporation_key: str | None = None
    client_cert_fingerprint: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class RefreshAuthSessionInput:
    """リフレッシュトークン更新コマンド入力。"""

    refresh_token: str


@dataclass(frozen=True, slots=True, repr=False)
class LogoutAuthSessionInput:
    """ログアウトコマンド入力。"""

    refresh_token: str | None


@dataclass(frozen=True, slots=True, repr=False)
class CreateVendorUserInput:
    """ベンダー管理者によるベンダー社員アカウント発行コマンド入力。"""

    email: str
    display_name: str
    roles: tuple[VendorRoleNameLiteral, ...]
    password: str
    valid_until: date | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ChangePasswordInput:
    """認証済みユーザー自身によるパスワード変更コマンド入力。"""

    current_password: str = field(repr=False)
    new_password: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class AuthUserListResult:
    """認証ユーザー一覧取得結果。"""

    items: tuple[AuthUserView, ...]
    total: int


class AuthCommandPort(Protocol):
    """共通認証・初期管理者発行ユースケースの Inbound Port。"""

    def bootstrap_initial_vendor_admin(self, input_data: BootstrapVendorAdminInput) -> AuthUserView:
        """最初のシステムベンダー管理アカウントを発行する。"""
        ...

    def login(self, input_data: AuthLoginInput) -> AuthSessionView:
        """認証識別子とパスワードで認証し JWT セッションを発行する。"""
        ...

    def refresh(self, input_data: RefreshAuthSessionInput) -> AuthSessionView:
        """リフレッシュトークンを検証・ローテーションして新セッションを発行する。"""
        ...

    def logout(self, input_data: LogoutAuthSessionInput) -> None:
        """リフレッシュセッションファミリーを即時失効させる。"""
        ...

    def change_password(self, user_id: str, input_data: ChangePasswordInput) -> AuthSessionView:
        """現在のパスワードを検証して新しいパスワードへ変更し、新しいセッションを発行する。"""
        ...


@dataclass(frozen=True, slots=True)
class UpdateVendorUserInput:
    """ベンダー社員アカウントのロール・利用終了日更新入力。"""

    roles: tuple[str, ...] | None = None
    valid_until: date | None = None
    update_valid_until: bool = False


@dataclass(frozen=True, slots=True)
class ResetVendorUserPasswordInput:
    """ベンダー管理者による仮パスワード再設定入力。"""

    password: str


class VendorUserCommandPort(Protocol):
    """ベンダー社員アカウント管理の更新系 Inbound Port。"""

    def create_vendor_user(self, actor_id: str, input_data: CreateVendorUserInput) -> AuthUserView:
        """ベンダー管理者権限で新しいベンダー社員アカウントを発行する。"""
        ...

    def update_vendor_user(
        self, actor_id: str, target_user_id: str, input_data: UpdateVendorUserInput
    ) -> AuthUserView:
        """ベンダー管理者権限で他ベンダー社員のロール・利用終了日を更新する。"""
        ...

    def disable_vendor_user(self, actor_id: str, target_user_id: str) -> AuthUserView:
        """ベンダー管理者権限で他ベンダー社員アカウントを無効化する。"""
        ...

    def reset_vendor_user_password(
        self,
        actor_id: str,
        target_user_id: str,
        input_data: ResetVendorUserPasswordInput,
    ) -> AuthUserView:
        """ベンダー管理者権限で他ベンダー社員の仮パスワードを再設定する。"""
        ...


class AuthUserQueryPort(Protocol):
    """共通認証ユーザー参照系 Inbound Port。"""

    def get_current_user(self, user_id: str) -> AuthUserView:
        """認証済み自身のユーザー情報を取得する。"""
        ...

    def list_vendor_users(self, actor_id: str) -> AuthUserListResult:
        """ベンダー管理者権限でベンダー所属ユーザー一覧を取得する。"""
        ...


class AuthTokenVerifierPort(Protocol):
    """アクセストークン検証用 Inbound Port。"""

    def verify_access_token(self, raw_token: str) -> AuthPrincipal:
        """アクセストークンを検証し最新の有効ユーザー主体と有効ロールを返す。"""
        ...


@dataclass(frozen=True, slots=True)
class TerminalCertificateView:
    """外部公開用の端末クライアント証明書表現（秘密鍵は含まない）。"""

    id: str
    tenant_id: str
    terminal_label: str
    fingerprint: str
    serial: str
    valid_from: datetime
    valid_to: datetime
    status: TerminalCertificateStatusLiteral
    issued_at: datetime
    issuer: str | None = None
    subject: str | None = None
    issued_by: str | None = None
    revoked_at: datetime | None = None
    revoked_by: str | None = None
    revocation_reason: str | None = None
    replaced_by_certificate_id: str | None = None
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class TerminalCertificateListResult:
    """端末クライアント証明書一覧取得結果。"""

    items: tuple[TerminalCertificateView, ...]
    total: int


@dataclass(frozen=True, slots=True, repr=False)
class IssueTerminalCertificateInput:
    """端末クライアント証明書の台帳登録コマンド入力。"""

    tenant_id: str
    terminal_label: str
    fingerprint: str
    serial: str
    valid_to: datetime
    valid_from: datetime | None = None
    issuer: str | None = None
    subject: str | None = None
    notes: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class RenewTerminalCertificateInput:
    """端末クライアント証明書の更新切替コマンド入力（端末名は旧証明書を引き継ぐ）。"""

    fingerprint: str
    serial: str
    valid_to: datetime
    valid_from: datetime | None = None
    issuer: str | None = None
    subject: str | None = None
    notes: str | None = None
    revocation_reason: str | None = None


@dataclass(frozen=True, slots=True)
class RevokeTerminalCertificateInput:
    """端末クライアント証明書の失効コマンド入力。"""

    reason: str | None = None


class TerminalCertificateCommandPort(Protocol):
    """端末クライアント証明書の発行・更新・失効 Inbound Port。"""

    def issue_certificate(
        self, actor_id: str, input_data: IssueTerminalCertificateInput
    ) -> TerminalCertificateView:
        """対象法人テナントの端末証明書メタデータを台帳登録する。"""
        ...

    def renew_certificate(
        self,
        actor_id: str,
        certificate_id: str,
        input_data: RenewTerminalCertificateInput,
    ) -> TerminalCertificateView:
        """新しい証明書を登録し旧証明書を失効させて切り替える。"""
        ...

    def revoke_certificate(
        self,
        actor_id: str,
        certificate_id: str,
        input_data: RevokeTerminalCertificateInput,
    ) -> TerminalCertificateView:
        """端末証明書を失効させる。"""
        ...


class TerminalCertificateQueryPort(Protocol):
    """端末クライアント証明書の参照系 Inbound Port。"""

    def list_certificates(self, actor_id: str, tenant_id: str) -> TerminalCertificateListResult:
        """対象法人テナントの端末証明書一覧を返す。"""
        ...

    def get_certificate(self, actor_id: str, certificate_id: str) -> TerminalCertificateView:
        """ID で端末証明書を1件取得する。"""
        ...
