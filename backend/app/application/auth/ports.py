"""共通認証コンテキストの Outbound Port 定義。"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from types import TracebackType
from typing import Protocol

from app.domain.auth.entities import RoleAssignment, TerminalCertificate, User
from app.domain.auth.identifiers import (
    RefreshSessionId,
    RefreshTokenFamilyId,
    UserId,
)
from app.domain.auth.primitives import PasswordHash, PlainPassword, TokenHash
from app.domain.auth.repositories import (
    AuthUserRepository,
    RefreshSessionRepository,
    RoleAssignmentRepository,
    TerminalCertificateRepository,
)
from app.domain.auth.value_objects import AffiliationType, AuthScope, RoleName, TokenType
from app.domain.store.identifiers import StoreId


class AuthUnitOfWork(Protocol):
    """共通認証コンテキストのトランザクション境界。"""

    @property
    def users(self) -> AuthUserRepository:
        """同一トランザクション内のユーザーリポジトリ。"""
        ...

    @property
    def role_assignments(self) -> RoleAssignmentRepository:
        """同一トランザクション内のロール付与リポジトリ。"""
        ...

    @property
    def refresh_sessions(self) -> RefreshSessionRepository:
        """同一トランザクション内のリフレッシュセッションリポジトリ。"""
        ...

    @property
    def terminal_certificates(self) -> TerminalCertificateRepository:
        """同一トランザクション内の端末証明書リポジトリ。"""
        ...

    def __enter__(self) -> AuthUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None:
        """トランザクションを確定する。"""
        ...

    def rollback(self) -> None:
        """トランザクションを破棄する。"""
        ...

    def record_tenant_audit_event(
        self,
        *,
        audit_id: str,
        tenant_id: str,
        actor_user_id: str,
        operation_type: str,
        resource_type: str,
        outcome: str,
        occurred_at: datetime,
        resource_id: str | None = None,
        anomaly_flags: Sequence[str] = (),
        after_summary: Mapping[str, object] | None = None,
    ) -> None:
        """法人テナントの包括的監査ログを同一トランザクションへ追記する。"""
        ...


class AuthUnitOfWorkFactory(Protocol):
    """操作ごとの AuthUnitOfWork を生成するファクトリ。"""

    def __call__(self) -> AuthUnitOfWork: ...


class AuthUserReadGateway(Protocol):
    """参照系クエリ用ゲートウェイ。"""

    def get_by_id(self, user_id: str) -> User | None:
        """ID でユーザーを取得する。"""
        ...

    def list_active_roles_for_user(self, user_id: str, now: datetime) -> Sequence[RoleAssignment]:
        """指定時点で有効なロール付与一覧を取得する。"""
        ...

    def list_by_affiliation(
        self,
        affiliation_type: AffiliationType,
        *,
        tenant_id: str | None = None,
    ) -> Sequence[User]:
        """指定所属のユーザー一覧を作成日時降順で取得する。"""
        ...

    def list_active_roles_for_users(
        self, user_ids: Sequence[str], now: datetime
    ) -> Sequence[RoleAssignment]:
        """複数ユーザーの指定時点で有効なロール付与一覧を取得する。"""
        ...

    def is_tenant_active(self, tenant_id: str) -> bool:
        """所属法人が存続中（active）かつ利用中（active）であるかを返す。"""
        ...


class AuthStoreAdminGrant(Protocol):
    """認可検証に必要な店舗管理者付与の最小契約。

    利用側は付与の有無（単件は None か否か、一覧は空か否か）だけを
    認可判定に使うため、対象店舗の識別子のみを公開する。
    tenant_access の Entity には直接依存しない。
    """

    @property
    def store_id(self) -> StoreId: ...


class AuthorizationReadGateway(Protocol):
    """参照系（GET）の認可検証専用の読取ゲートウェイ。

    書込用トランザクション（排他ロック）を取得せず、アカウントの有効性・
    ロール・店舗管理権限を検証する。書込操作の認可には使わない。
    """

    def get_user(self, user_id: str) -> User | None:
        """ID でユーザーを取得する。"""
        ...

    def list_active_roles_for_user(self, user_id: str, now: datetime) -> Sequence[RoleAssignment]:
        """指定時点で有効なロール付与一覧を取得する。"""
        ...

    def get_active_store_admin(
        self, tenant_id: str, user_id: str, store_id: str
    ) -> AuthStoreAdminGrant | None:
        """指定ユーザー・店舗の有効な店舗管理者権限を返す。"""
        ...

    def list_active_store_admins_for_user(
        self, tenant_id: str, user_id: str
    ) -> Sequence[AuthStoreAdminGrant]:
        """指定ユーザーの有効な店舗管理者権限一覧を返す。"""
        ...


class TerminalCertificateReadGateway(Protocol):
    """端末証明書参照系クエリ用ゲートウェイ。"""

    def get_by_id(self, certificate_id: str) -> TerminalCertificate | None:
        """ID で端末証明書を取得する。"""
        ...

    def list_for_tenant(self, tenant_id: str) -> Sequence[TerminalCertificate]:
        """指定法人テナントの端末証明書一覧を発行日時の降順で取得する。"""
        ...


class PasswordHasher(Protocol):
    """パスワードのハッシュ化と検証ポート。"""

    def hash(self, password: PlainPassword) -> PasswordHash:
        """平文パスワードをハッシュ化する。"""
        ...

    def verify(self, password: PlainPassword | str, password_hash: PasswordHash) -> bool:
        """平文パスワードとハッシュを定数時間で照合する。"""
        ...

    def dummy_verify(self) -> None:
        """ユーザー不在時のタイミング差を抑えるダミー検証を行う。"""
        ...


class TokenHasher(Protocol):
    """リフレッシュトークン文字列の SHA-256 ハッシュ化ポート。"""

    def hash_token(self, raw_token: str) -> TokenHash:
        """生のトークン文字列を TokenHash へ変換する。"""
        ...


class TenantKeyResolver(Protocol):
    """法人 Key と内部テナント ID を相互解決する読み取り専用ポート。"""

    def resolve_tenant_id_by_corporation_key(self, normalized_corporation_key: str) -> str | None:
        """正規化済み法人 Key（英数字 6 文字大文字）から内部テナント ID を解決する。"""
        ...

    def get_corporation_key_by_tenant_id(self, tenant_id: str) -> str | None:
        """内部テナント ID から正規化済み法人 Key を取得する。"""
        ...

    def is_tenant_active(self, tenant_id: str) -> bool:
        """所属法人が存続中（active）かつ利用中（active）であるかを返す。"""
        ...


@dataclass(frozen=True, slots=True)
class VerifiedTokenClaims:
    """検証済み JWT クレーム。"""

    subject: str
    token_id: str
    token_type: TokenType
    scope: AuthScope
    roles: tuple[RoleName, ...]
    family_id: str | None
    issued_at: datetime
    expires_at: datetime
    token_version: int = 0


class JwtTokenIssuer(Protocol):
    """JWT トークンの発行と検証ポート。"""

    def issue_access_token(
        self,
        *,
        user_id: UserId,
        scope: AuthScope,
        roles: Sequence[RoleName],
        token_id: str,
        now: datetime,
        token_version: int = 0,
    ) -> str:
        """有効期限 30 分のアクセストークンを発行する。"""
        ...

    def issue_refresh_token(
        self,
        *,
        user_id: UserId,
        scope: AuthScope,
        roles: Sequence[RoleName],
        session_id: RefreshSessionId,
        family_id: RefreshTokenFamilyId,
        now: datetime,
    ) -> str:
        """有効期限 480 分のリフレッシュトークンを発行する。"""
        ...

    def verify_token(
        self,
        raw_token: str,
        *,
        expected_type: TokenType,
        now: datetime,
    ) -> VerifiedTokenClaims:
        """JWT の署名・発行者・種別・有効期限を検証してクレームを返す。"""
        ...
