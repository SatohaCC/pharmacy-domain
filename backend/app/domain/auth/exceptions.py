"""共通認証コンテキストのドメイン例外定義。"""

from typing import ClassVar

from app.domain.foundation.exceptions import (
    DomainAuthenticationError,
    DomainAuthorizationError,
    DomainConflictError,
    DomainNotFoundError,
    DomainValidationError,
)


class DuplicateUserEmailError(DomainConflictError):
    """同一所属スコープ内でメールアドレスが重複している場合の例外。"""

    default_code: ClassVar[str] = "DUPLICATE_USER_EMAIL"


class DuplicateUserLoginIdError(DomainConflictError):
    """同一法人テナント内でログイン用ユーザーIDが重複している場合の例外。"""

    default_code: ClassVar[str] = "DUPLICATE_USER_LOGIN_ID"


class BootstrapAdminAlreadyExistsError(DomainConflictError):
    """既にベンダーユーザーが存在するため初期管理者を発行できない場合の例外。"""

    default_code: ClassVar[str] = "BOOTSTRAP_ADMIN_ALREADY_EXISTS"


class AuthUserNotFoundError(DomainNotFoundError):
    """対象の認証ユーザーが見つからない場合の例外。"""

    default_code: ClassVar[str] = "AUTH_USER_NOT_FOUND"


class InsufficientRoleError(DomainAuthorizationError):
    """必要なスコープ付きロールを持たない場合の認可例外。"""

    default_code: ClassVar[str] = "INSUFFICIENT_ROLE"


class ScopeViolationError(DomainValidationError):
    """ロールの許容スコープや 1 ユーザー 1 所属制約に違反した場合の例外。"""

    default_code: ClassVar[str] = "INVALID_ROLE_SCOPE"


class InvalidCredentialsError(DomainAuthenticationError):
    """資格情報の不一致またはアカウント無効時の例外。"""

    default_code: ClassVar[str] = "INVALID_CREDENTIALS"


class RefreshSessionInvalidError(DomainAuthenticationError):
    """リフレッシュセッションが無効・失効済み・期限切れの場合の例外。"""

    default_code: ClassVar[str] = "REFRESH_TOKEN_INVALID"


class LastCorporationAdminProtectedError(DomainConflictError):
    """最後の有効な法人管理者を剥奪・降格・停止しようとした場合の例外。"""

    default_code: ClassVar[str] = "LAST_CORPORATION_ADMIN_PROTECTED"


class TerminalCertificateNotFoundError(DomainNotFoundError):
    """対象の端末クライアント証明書が見つからない場合の例外。"""

    default_code: ClassVar[str] = "TERMINAL_CERTIFICATE_NOT_FOUND"


class DuplicateTerminalCertificateFingerprintError(DomainConflictError):
    """証明書フィンガープリントが台帳内で重複している場合の例外。"""

    default_code: ClassVar[str] = "DUPLICATE_CERTIFICATE_FINGERPRINT"


class TerminalCertificateRevokedError(DomainConflictError):
    """失効済みの端末クライアント証明書に変更操作を行おうとした場合の例外。"""

    default_code: ClassVar[str] = "TERMINAL_CERTIFICATE_REVOKED"
