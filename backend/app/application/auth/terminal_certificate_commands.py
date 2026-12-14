"""端末クライアント証明書の発行・更新・失効ユースケース。"""

from app.application.auth.contracts import (
    IssueTerminalCertificateInput,
    RenewTerminalCertificateInput,
    RevokeTerminalCertificateInput,
    TerminalCertificateView,
)
from app.application.auth.mappers import extract_role_names, to_terminal_certificate_view
from app.application.auth.ports import (
    AuthUnitOfWork,
    AuthUnitOfWorkFactory,
    TenantKeyResolver,
)
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.entities import TerminalCertificate, User
from app.domain.auth.exceptions import (
    AuthUserNotFoundError,
    DuplicateTerminalCertificateFingerprintError,
    TerminalCertificateNotFoundError,
)
from app.domain.auth.identifiers import TenantId, TerminalCertificateId, UserId
from app.domain.auth.primitives import (
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
)
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime

_RENEW_REVOCATION_REASON = "更新による切替"


class TerminalCertificateCommandService:
    """端末クライアント証明書の台帳登録・更新切替・失効ユースケース。"""

    def __init__(
        self,
        *,
        uow_factory: AuthUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
        tenant_key_resolver: TenantKeyResolver,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator
        self._tenant_key_resolver = tenant_key_resolver

    def issue_certificate(
        self, actor_id: str, input_data: IssueTerminalCertificateInput
    ) -> TerminalCertificateView:
        """対象法人テナントの端末証明書メタデータを有効状態で台帳登録する。"""
        try:
            actor_user_id = UserId.parse(actor_id)
            tenant_id = TenantId.parse(input_data.tenant_id)
            terminal_label = TerminalLabel.parse(input_data.terminal_label)
            fingerprint = TerminalCertificateFingerprint.parse(input_data.fingerprint)
            serial = TerminalCertificateSerial.parse(input_data.serial)
            valid_to = AwareDatetime(input_data.valid_to)
            valid_from = (
                AwareDatetime(input_data.valid_from) if input_data.valid_from is not None else None
            )
            now = AwareDatetime(self._clock.now())

            with self._uow_factory() as uow:
                actor = self._require_certificate_manager(uow, actor_user_id, tenant_id, now)
                self._require_active_tenant(tenant_id)
                if uow.terminal_certificates.get_by_fingerprint(fingerprint) is not None:
                    raise DuplicateTerminalCertificateFingerprintError(
                        "このフィンガープリントの証明書は既に登録されています。",
                        code="DUPLICATE_CERTIFICATE_FINGERPRINT",
                    )
                certificate = TerminalCertificate.issue(
                    certificate_id=TerminalCertificateId(self._id_generator.new_id()),
                    tenant_id=tenant_id,
                    terminal_label=terminal_label,
                    fingerprint=fingerprint,
                    serial=serial,
                    valid_from=valid_from if valid_from is not None else now,
                    valid_to=valid_to,
                    issued_at=now,
                    issued_by=actor.id,
                    issuer=input_data.issuer,
                    subject=input_data.subject,
                    notes=input_data.notes,
                )
                uow.terminal_certificates.add(certificate)
                uow.record_tenant_audit_event(
                    audit_id=self._id_generator.new_id(),
                    tenant_id=tenant_id.value,
                    actor_user_id=actor.id.value,
                    operation_type="create",
                    resource_type="terminal_certificate",
                    resource_id=certificate.id.value,
                    outcome="success",
                    occurred_at=now.value,
                )
                uow.commit()
                return to_terminal_certificate_view(certificate)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def renew_certificate(
        self,
        actor_id: str,
        certificate_id: str,
        input_data: RenewTerminalCertificateInput,
    ) -> TerminalCertificateView:
        """新しい証明書を登録し旧証明書を失効させて切り替える（端末名は引き継ぐ）。"""
        try:
            actor_user_id = UserId.parse(actor_id)
            old_id = TerminalCertificateId.parse(certificate_id)
            fingerprint = TerminalCertificateFingerprint.parse(input_data.fingerprint)
            serial = TerminalCertificateSerial.parse(input_data.serial)
            valid_to = AwareDatetime(input_data.valid_to)
            valid_from = (
                AwareDatetime(input_data.valid_from) if input_data.valid_from is not None else None
            )
            now = AwareDatetime(self._clock.now())

            with self._uow_factory() as uow:
                old = uow.terminal_certificates.get_by_id(old_id)
                if old is None:
                    raise TerminalCertificateNotFoundError(
                        "対象の証明書が見つかりません。",
                        code="TERMINAL_CERTIFICATE_NOT_FOUND",
                    )
                actor = self._require_certificate_manager(uow, actor_user_id, old.tenant_id, now)
                self._require_active_tenant(old.tenant_id)
                old.ensure_active()
                if uow.terminal_certificates.get_by_fingerprint(fingerprint) is not None:
                    raise DuplicateTerminalCertificateFingerprintError(
                        "このフィンガープリントの証明書は既に登録されています。",
                        code="DUPLICATE_CERTIFICATE_FINGERPRINT",
                    )
                renewed = TerminalCertificate.issue(
                    certificate_id=TerminalCertificateId(self._id_generator.new_id()),
                    tenant_id=old.tenant_id,
                    terminal_label=old.terminal_label,
                    fingerprint=fingerprint,
                    serial=serial,
                    valid_from=valid_from if valid_from is not None else now,
                    valid_to=valid_to,
                    issued_at=now,
                    issued_by=actor.id,
                    issuer=input_data.issuer,
                    subject=input_data.subject,
                    notes=input_data.notes,
                )
                uow.terminal_certificates.add(renewed)
                revocation_reason = input_data.revocation_reason or _RENEW_REVOCATION_REASON
                old.revoke(
                    at=now,
                    revoked_by=actor.id,
                    reason=revocation_reason,
                    replaced_by=renewed.id,
                )
                uow.terminal_certificates.save(old)
                uow.record_tenant_audit_event(
                    audit_id=self._id_generator.new_id(),
                    tenant_id=old.tenant_id.value,
                    actor_user_id=actor.id.value,
                    operation_type="update",
                    resource_type="terminal_certificate",
                    resource_id=renewed.id.value,
                    outcome="success",
                    occurred_at=now.value,
                    after_summary={
                        "transition": "renew",
                        "revoked_certificate_id": old.id.value,
                        "replaced_by": renewed.id.value,
                        "revocation_reason": revocation_reason,
                    },
                )
                uow.commit()
                return to_terminal_certificate_view(renewed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def revoke_certificate(
        self,
        actor_id: str,
        certificate_id: str,
        input_data: RevokeTerminalCertificateInput,
    ) -> TerminalCertificateView:
        """端末証明書を失効させる。"""
        try:
            actor_user_id = UserId.parse(actor_id)
            target_id = TerminalCertificateId.parse(certificate_id)
            now = AwareDatetime(self._clock.now())

            with self._uow_factory() as uow:
                certificate = uow.terminal_certificates.get_by_id(target_id)
                if certificate is None:
                    raise TerminalCertificateNotFoundError(
                        "対象の証明書が見つかりません。",
                        code="TERMINAL_CERTIFICATE_NOT_FOUND",
                    )
                actor = self._require_certificate_manager(
                    uow, actor_user_id, certificate.tenant_id, now
                )
                certificate.revoke(at=now, revoked_by=actor.id, reason=input_data.reason)
                uow.terminal_certificates.save(certificate)
                uow.record_tenant_audit_event(
                    audit_id=self._id_generator.new_id(),
                    tenant_id=certificate.tenant_id.value,
                    actor_user_id=actor.id.value,
                    operation_type="update",
                    resource_type="terminal_certificate",
                    resource_id=certificate.id.value,
                    outcome="success",
                    occurred_at=now.value,
                    after_summary={
                        "transition": "revoke",
                        "revocation_reason": input_data.reason,
                    },
                )
                uow.commit()
                return to_terminal_certificate_view(certificate)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_certificate_manager(
        self,
        uow: AuthUnitOfWork,
        actor_user_id: UserId,
        tenant_id: TenantId,
        now: AwareDatetime,
    ) -> User:
        """対象法人の証明書管理権限（ベンダースタッフまたは自法人の法人管理者）を検証する。"""
        actor = uow.users.get_by_id(actor_user_id)
        if actor is None:
            raise AuthUserNotFoundError(
                "操作者アカウントが見つかりません。",
                code="AUTH_USER_NOT_FOUND",
            )
        role_names = extract_role_names(uow.role_assignments.list_active_for_user(actor.id, now))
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
        try:
            actor.ensure_can_authenticate(now)
        except DomainError as exc:
            raise ApplicationAuthorizationError(
                "この操作にはベンダースタッフまたは法人管理者の権限が必要です。",
                code="CERTIFICATE_MANAGER_REQUIRED",
            ) from exc
        return actor

    def _require_active_tenant(self, tenant_id: TenantId) -> None:
        """対象法人が利用中（存続かつシステム利用中）であることを検証する。"""
        if not self._tenant_key_resolver.is_tenant_active(tenant_id.value):
            raise ApplicationNotFoundError(
                "対象の法人は利用可能ではありません。",
                code="TENANT_NOT_FOUND",
            )
