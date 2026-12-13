"""共通認証コンテキストのエンティティと不変条件（1 ユーザー 1 所属 + スコープ付きロール）。"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta, timezone

from app.domain.auth.exceptions import (
    InvalidCredentialsError,
    LastCorporationAdminProtectedError,
    ScopeViolationError,
    TerminalCertificateRevokedError,
)
from app.domain.auth.identifiers import (
    RefreshSessionId,
    RefreshTokenFamilyId,
    RoleAssignmentId,
    TenantId,
    TerminalCertificateId,
    UserId,
)
from app.domain.auth.primitives import (
    PasswordHash,
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
    TokenHash,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import (
    AffiliationType,
    AuthScope,
    RoleName,
    TerminalCertificateStatus,
    UserStatus,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime

ACCESS_TOKEN_TTL_MINUTES = 30
REFRESH_TOKEN_TTL_MINUTES = 480
_JAPAN_TIME = timezone(timedelta(hours=9))
_MAX_CERTIFICATE_TEXT_LENGTH = 500
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(slots=True)
class User:
    """認証主体（1 ユーザー 1 所属スコープ）。"""

    id: UserId
    email: UserEmail | None
    display_name: UserDisplayName
    affiliation: AuthScope
    status: UserStatus
    password_hash: PasswordHash
    created_at: AwareDatetime
    updated_at: AwareDatetime
    created_by: UserId | None = None
    login_id: UserLoginId | None = None
    valid_until: date | None = None
    must_change_password: bool = False
    token_version: int = 0

    def __post_init__(self) -> None:
        if self.affiliation.scope_type == AffiliationType.VENDOR:
            if self.email is None:
                raise DomainValidationError(
                    "ベンダーユーザーにはメールアドレスが必須です。",
                    code="INVALID_USER_EMAIL",
                )
            if self.login_id is not None:
                raise DomainValidationError(
                    "ベンダーユーザーにはログイン用ユーザーIDを設定できません。",
                    code="INVALID_USER_LOGIN_ID",
                )
        else:
            if self.login_id is None:
                raise DomainValidationError(
                    "法人ユーザーにはログイン用ユーザーIDが必須です。",
                    code="INVALID_USER_LOGIN_ID",
                )

    def __setattr__(self, name: str, value: object) -> None:
        if name == "affiliation" and hasattr(self, name):
            raise AttributeError("ユーザーの所属は作成後に変更できません。")
        if name == "login_id" and hasattr(self, name):
            raise AttributeError("ログイン用ユーザーIDは作成後に変更できません。")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        if name == "affiliation":
            raise AttributeError("ユーザーの所属は削除できません。")
        if name == "login_id":
            raise AttributeError("ログイン用ユーザーIDは削除できません。")
        object.__delattr__(self, name)

    @classmethod
    def create_bootstrap_vendor_admin(
        cls,
        *,
        user_id: UserId,
        email: UserEmail,
        display_name: UserDisplayName,
        password_hash: PasswordHash,
        now: AwareDatetime,
    ) -> User:
        """コンソールから最初のシステムベンダー管理ユーザーを作成する。"""
        return cls(
            id=user_id,
            email=email,
            display_name=display_name,
            affiliation=AuthScope.vendor(),
            status=UserStatus.ACTIVE,
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
            created_by=None,
        )

    @classmethod
    def create_vendor_user(
        cls,
        *,
        actor_id: UserId,
        user_id: UserId,
        email: UserEmail,
        display_name: UserDisplayName,
        password_hash: PasswordHash,
        now: AwareDatetime,
        valid_until: date | None = None,
        must_change_password: bool = True,
    ) -> User:
        """ベンダー管理者が新しいベンダー社員ユーザーを作成する。"""
        return cls(
            id=user_id,
            email=email,
            display_name=display_name,
            affiliation=AuthScope.vendor(),
            status=UserStatus.ACTIVE,
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
            created_by=actor_id,
            valid_until=valid_until,
            must_change_password=must_change_password,
        )

    @classmethod
    def create_tenant_user(
        cls,
        *,
        actor_id: UserId | None,
        user_id: UserId,
        tenant_id: TenantId,
        login_id: UserLoginId,
        email: UserEmail | None = None,
        display_name: UserDisplayName,
        password_hash: PasswordHash,
        now: AwareDatetime,
        valid_until: date | None = None,
        must_change_password: bool = False,
    ) -> User:
        """指定された薬局テナントに所属するユーザーを作成する（1 ユーザー 1 所属）。"""
        return cls(
            id=user_id,
            email=email,
            login_id=login_id,
            display_name=display_name,
            affiliation=AuthScope.tenant(tenant_id),
            status=UserStatus.ACTIVE,
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
            created_by=actor_id,
            valid_until=valid_until,
            must_change_password=must_change_password,
        )

    def is_expired_at(self, as_of: AwareDatetime) -> bool:
        """指定時点（日本標準時の暦日基準）で利用終了日を過ぎているかを返す。"""
        return self.would_be_expired_with(self.valid_until, as_of)

    def would_be_expired_with(self, valid_until: date | None, as_of: AwareDatetime) -> bool:
        """指定した利用終了日を適用した場合に as_of 時点で期限切れとなるかを返す。"""
        if valid_until is None:
            return False
        return as_of.value.astimezone(_JAPAN_TIME).date() > valid_until

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        """指定時点でアカウントが有効かつ利用期限内であるかを返す。"""
        return self.status == UserStatus.ACTIVE and not self.is_expired_at(as_of)

    def ensure_can_authenticate(self, as_of: AwareDatetime | None = None) -> None:
        """アカウントが認証・トークン更新可能な有効状態であることを検証する。"""
        if self.status != UserStatus.ACTIVE or (as_of is not None and self.is_expired_at(as_of)):
            raise InvalidCredentialsError(
                "認証情報が正しくありません。",
                code="INVALID_CREDENTIALS",
            )

    def set_valid_until(self, valid_until: date | None, at: AwareDatetime) -> None:
        """アカウントの利用終了日を設定または解除する。"""
        self.valid_until = valid_until
        self.updated_at = at

    def change_password(self, new_password_hash: PasswordHash, at: AwareDatetime) -> None:
        """本人によるパスワード変更を反映し、初回PW変更強制フラグ解除とトークン世代更新を行う。"""
        self.password_hash = new_password_hash
        self.must_change_password = False
        self.token_version += 1
        self.updated_at = at

    def reset_password(self, new_password_hash: PasswordHash, at: AwareDatetime) -> None:
        """管理者によるパスワード再設定を反映し、次回変更強制とトークン世代更新を行う。"""
        self.password_hash = new_password_hash
        self.must_change_password = True
        self.token_version += 1
        self.updated_at = at

    def disable(self, at: AwareDatetime) -> None:
        """アカウントを無効化し、既存のアクセストークンを即時失効させる。"""
        self.status = UserStatus.DISABLED
        self.token_version += 1
        self.updated_at = at

    def bump_token_version(self, at: AwareDatetime) -> None:
        """ロール変更や期限切れ等に伴い既存アクセストークンを即時失効させる。"""
        self.token_version += 1
        self.updated_at = at


@dataclass(slots=True)
class RoleAssignment:
    """ユーザーへのスコープ付きロール付与（半開区間 [valid_from, valid_to)）。"""

    id: RoleAssignmentId
    user_id: UserId
    role: RoleName
    scope: AuthScope
    valid_from: AwareDatetime
    valid_to: AwareDatetime | None
    granted_at: AwareDatetime
    revoked_at: AwareDatetime | None = None
    granted_by: UserId | None = None

    def __post_init__(self) -> None:
        if self.role.allowed_scope_type() != self.scope.scope_type:
            raise ScopeViolationError(
                f"ロール {self.role.value} は "
                f"{self.scope.scope_type.value} スコープへ付与できません。",
                code="INVALID_ROLE_SCOPE",
            )
        if self.valid_to is not None and self.valid_from.value >= self.valid_to.value:
            raise DomainValidationError(
                "ロール有効期間の開始日時は終了日時より前である必要があります。",
                code="INVALID_ROLE_VALIDITY_RANGE",
            )

    @classmethod
    def grant_to_user(
        cls,
        *,
        assignment_id: RoleAssignmentId,
        user: User,
        role: RoleName,
        scope: AuthScope,
        valid_from: AwareDatetime,
        valid_to: AwareDatetime | None = None,
        granted_at: AwareDatetime,
        granted_by: UserId | None = None,
    ) -> RoleAssignment:
        """1 ユーザー 1 所属の不変条件を検証したうえでロールを付与する。"""
        if user.affiliation != scope:
            raise ScopeViolationError(
                "ユーザーの所属スコープと異なるスコープのロールは付与できません。",
                code="INVALID_ROLE_SCOPE",
            )
        return cls(
            id=assignment_id,
            user_id=user.id,
            role=role,
            scope=scope,
            valid_from=valid_from,
            valid_to=valid_to,
            granted_at=granted_at,
            granted_by=granted_by,
        )

    def is_active_at(self, now: AwareDatetime) -> bool:
        """指定時点でこのロール付与が有効かどうかを返す（半開区間 [valid_from, valid_to)）。"""
        if self.revoked_at is not None:
            return False
        if now.value < self.valid_from.value:
            return False
        return self.valid_to is None or now.value < self.valid_to.value

    def revoke(self, now: AwareDatetime) -> None:
        """ロール付与を即時失効させる。"""
        if self.revoked_at is None:
            self.revoked_at = now


@dataclass(slots=True)
class RefreshSession:
    """リフレッシュトークン（480 分）のセッション状態とローテーション履歴。"""

    id: RefreshSessionId
    family_id: RefreshTokenFamilyId
    user_id: UserId
    scope: AuthScope
    token_hash: TokenHash
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    rotated_at: AwareDatetime | None = None
    revoked_at: AwareDatetime | None = None
    replaced_by_session_id: RefreshSessionId | None = None

    @classmethod
    def issue(
        cls,
        *,
        session_id: RefreshSessionId,
        family_id: RefreshTokenFamilyId,
        user_id: UserId,
        scope: AuthScope,
        token_hash: TokenHash,
        issued_at: AwareDatetime,
    ) -> RefreshSession:
        """480 分の有効期限を持つ新しいリフレッシュセッションを発行する。"""
        expires_at = AwareDatetime(issued_at.value + timedelta(minutes=REFRESH_TOKEN_TTL_MINUTES))
        return cls(
            id=session_id,
            family_id=family_id,
            user_id=user_id,
            scope=scope,
            token_hash=token_hash,
            issued_at=issued_at,
            expires_at=expires_at,
        )

    def is_expired(self, now: AwareDatetime) -> bool:
        """現在時刻で有効期限切れかどうかを返す。"""
        return now.value >= self.expires_at.value

    def is_reused(self) -> bool:
        """すでに別セッションへローテーション済みかどうかを返す。"""
        return self.rotated_at is not None

    def is_revoked(self) -> bool:
        """明示的に失効済みかどうかを返す。"""
        return self.revoked_at is not None

    def is_active(self, now: AwareDatetime) -> bool:
        """現在有効なリフレッシュセッションかどうかを返す。"""
        return not self.is_reused() and not self.is_revoked() and not self.is_expired(now)

    def rotate(self, *, replaced_by_session_id: RefreshSessionId, now: AwareDatetime) -> None:
        """新しいセッションへローテーション済みの印を付ける。"""
        self.rotated_at = now
        self.replaced_by_session_id = replaced_by_session_id

    def revoke(self, now: AwareDatetime) -> None:
        """セッションを即時失効させる。"""
        if self.revoked_at is None:
            self.revoked_at = now


def _validate_certificate_text(value: str | None, *, field_label: str) -> None:
    """証明書の任意注記テキスト（発行者・主体者・失効理由・備考）の形式を検証する。"""
    if value is None:
        return
    if not isinstance(value, str) or not value.strip():
        raise DomainValidationError(
            f"{field_label}は空文字や空白のみにできません。",
            code="INVALID_CERTIFICATE_TEXT",
        )
    if _CONTROL_CHAR_PATTERN.search(value):
        raise DomainValidationError(
            f"{field_label}に制御文字を含めることはできません。",
            code="INVALID_CERTIFICATE_TEXT",
        )
    if len(value) > _MAX_CERTIFICATE_TEXT_LENGTH:
        raise DomainValidationError(
            f"{field_label}は {_MAX_CERTIFICATE_TEXT_LENGTH} 文字以内で入力してください。",
            code="INVALID_CERTIFICATE_TEXT",
        )


@dataclass(slots=True)
class TerminalCertificate:
    """端末クライアント証明書の台帳レコード（秘密鍵は保持しない）。"""

    id: TerminalCertificateId
    tenant_id: TenantId
    terminal_label: TerminalLabel
    fingerprint: TerminalCertificateFingerprint
    serial: TerminalCertificateSerial
    valid_from: AwareDatetime
    valid_to: AwareDatetime
    status: TerminalCertificateStatus
    issued_at: AwareDatetime
    issued_by: UserId | None = None
    issuer: str | None = None
    subject: str | None = None
    revoked_at: AwareDatetime | None = None
    revoked_by: UserId | None = None
    revocation_reason: str | None = None
    replaced_by_certificate_id: TerminalCertificateId | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        if self.valid_from.value >= self.valid_to.value:
            raise DomainValidationError(
                "証明書の有効期間開始日時は終了日時より前である必要があります。",
                code="INVALID_CERTIFICATE_VALIDITY",
            )
        _validate_certificate_text(self.issuer, field_label="発行者")
        _validate_certificate_text(self.subject, field_label="主体者")
        _validate_certificate_text(self.revocation_reason, field_label="失効理由")
        _validate_certificate_text(self.notes, field_label="備考")
        if self.status == TerminalCertificateStatus.REVOKED and self.revoked_at is None:
            raise DomainValidationError(
                "失効済み証明書には失効日時が必要です。",
                code="INVALID_CERTIFICATE_STATUS",
            )
        if self.status == TerminalCertificateStatus.ACTIVE and self.revoked_at is not None:
            raise DomainValidationError(
                "有効な証明書に失効日時は設定できません。",
                code="INVALID_CERTIFICATE_STATUS",
            )

    @classmethod
    def issue(
        cls,
        *,
        certificate_id: TerminalCertificateId,
        tenant_id: TenantId,
        terminal_label: TerminalLabel,
        fingerprint: TerminalCertificateFingerprint,
        serial: TerminalCertificateSerial,
        valid_from: AwareDatetime,
        valid_to: AwareDatetime,
        issued_at: AwareDatetime,
        issued_by: UserId | None = None,
        issuer: str | None = None,
        subject: str | None = None,
        notes: str | None = None,
    ) -> TerminalCertificate:
        """プライベート CA で発行された証明書のメタデータを有効状態で台帳登録する。"""
        return cls(
            id=certificate_id,
            tenant_id=tenant_id,
            terminal_label=terminal_label,
            fingerprint=fingerprint,
            serial=serial,
            valid_from=valid_from,
            valid_to=valid_to,
            status=TerminalCertificateStatus.ACTIVE,
            issued_at=issued_at,
            issued_by=issued_by,
            issuer=issuer,
            subject=subject,
            notes=notes,
        )

    def is_usable_at(self, now: AwareDatetime) -> bool:
        """指定時点で認証に利用可能（有効かつ有効期間内）かどうかを返す。"""
        return (
            self.status == TerminalCertificateStatus.ACTIVE
            and self.valid_from.value <= now.value < self.valid_to.value
        )

    def ensure_active(self) -> None:
        """証明書が失効済みでないことを検証する。"""
        if self.status != TerminalCertificateStatus.ACTIVE:
            raise TerminalCertificateRevokedError(
                "失効済みの証明書は操作できません。",
                code="TERMINAL_CERTIFICATE_REVOKED",
            )

    def revoke(
        self,
        *,
        at: AwareDatetime,
        revoked_by: UserId | None,
        reason: str | None = None,
        replaced_by: TerminalCertificateId | None = None,
    ) -> None:
        """証明書を失効させ、更新切替時は切替先証明書を記録する。"""
        self.ensure_active()
        _validate_certificate_text(reason, field_label="失効理由")
        self.status = TerminalCertificateStatus.REVOKED
        self.revoked_at = at
        self.revoked_by = revoked_by
        self.revocation_reason = reason
        self.replaced_by_certificate_id = replaced_by


def ensure_other_active_corporation_admin_exists(
    other_admins: Sequence[User],
    *,
    as_of: AwareDatetime,
    message: str = "最後の有効な法人管理者は変更・停止できません。",
) -> None:
    """対象以外に指定時点で有効かつ期限内の法人管理者が1名以上存在することを検証する。"""
    if not any(admin.is_active_at(as_of) for admin in other_admins):
        raise LastCorporationAdminProtectedError(message)
