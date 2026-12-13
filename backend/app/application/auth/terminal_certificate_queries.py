"""端末クライアント証明書の参照系ユースケース。"""

from datetime import datetime

from app.application.auth.contracts import (
    TerminalCertificateListResult,
    TerminalCertificateView,
)
from app.application.auth.mappers import extract_role_names, to_terminal_certificate_view
from app.application.auth.ports import (
    AuthUserReadGateway,
    TerminalCertificateReadGateway,
)
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
)
from app.application.foundation.ports import Clock
from app.domain.auth.entities import User
from app.domain.auth.exceptions import TerminalCertificateNotFoundError
from app.domain.auth.identifiers import TenantId, TerminalCertificateId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime


class TerminalCertificateQueryService:
    """端末クライアント証明書の参照系ユースケース。"""

    def __init__(
        self,
        *,
        read_gateway: TerminalCertificateReadGateway,
        auth_gateway: AuthUserReadGateway,
        clock: Clock,
    ) -> None:
        self._read_gateway = read_gateway
        self._auth_gateway = auth_gateway
        self._clock = clock

    def list_certificates(self, actor_id: str, tenant_id: str) -> TerminalCertificateListResult:
        """対象法人テナントの端末証明書一覧（失効済みを含む切替履歴）を返す。"""
        try:
            actor = self._require_actor(actor_id)
            target_tenant_id = TenantId.parse(tenant_id)
            now_dt = self._clock.now()
            self._require_certificate_reader(actor, target_tenant_id, now_dt)
            certificates = self._read_gateway.list_for_tenant(target_tenant_id.value)
            views = tuple(to_terminal_certificate_view(item) for item in certificates)
            return TerminalCertificateListResult(items=views, total=len(views))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get_certificate(self, actor_id: str, certificate_id: str) -> TerminalCertificateView:
        """ID で端末証明書を1件取得する。"""
        try:
            actor = self._require_actor(actor_id)
            parsed_id = TerminalCertificateId.parse(certificate_id)
            certificate = self._read_gateway.get_by_id(parsed_id.value)
            if certificate is None:
                raise TerminalCertificateNotFoundError(
                    "対象の証明書が見つかりません。",
                    code="TERMINAL_CERTIFICATE_NOT_FOUND",
                )
            self._require_certificate_reader(actor, certificate.tenant_id, self._clock.now())
            return to_terminal_certificate_view(certificate)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_actor(self, actor_id: str) -> User:
        """操作者アカウントを取得し、存在しない場合は認証エラーにする。"""
        actor = self._auth_gateway.get_by_id(UserId.parse(actor_id).value)
        if actor is None:
            raise ApplicationAuthenticationError(
                "認証情報が無効です。",
                code="UNAUTHORIZED",
            )
        return actor

    def _require_certificate_reader(
        self, actor: User, tenant_id: TenantId, now_dt: datetime
    ) -> None:
        """対象法人の証明書参照権限（ベンダースタッフまたは自法人の法人管理者）を検証する。"""
        now = AwareDatetime(now_dt)
        try:
            actor.ensure_can_authenticate(now)
        except DomainError as exc:
            raise ApplicationAuthorizationError(
                "この操作にはベンダースタッフまたは法人管理者の権限が必要です。",
                code="CERTIFICATE_MANAGER_REQUIRED",
            ) from exc
        role_names = extract_role_names(
            self._auth_gateway.list_active_roles_for_user(actor.id.value, now_dt)
        )
        is_vendor_staff = actor.affiliation == AuthScope.vendor() and (
            RoleName.VENDOR_ADMIN in role_names or RoleName.VENDOR_MEMBER in role_names
        )
        is_tenant_admin = (
            actor.affiliation == AuthScope.tenant(tenant_id) and RoleName.TENANT_ADMIN in role_names
        )
        if not (is_vendor_staff or is_tenant_admin):
            raise ApplicationAuthorizationError(
                "この操作にはベンダースタッフまたは法人管理者の権限が必要です。",
                code="CERTIFICATE_MANAGER_REQUIRED",
            )
