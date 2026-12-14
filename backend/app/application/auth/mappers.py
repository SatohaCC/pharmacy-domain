"""共通認証ドメインモデルと公開契約 DTO の変換マッパー。"""

from collections.abc import Sequence
from datetime import UTC, datetime

from app.application.auth.contracts import (
    AuthPrincipal,
    AuthUserView,
    RoleNameLiteral,
    TerminalCertificateView,
)
from app.domain.auth.entities import RoleAssignment, TerminalCertificate, User
from app.domain.auth.value_objects import RoleName


def _to_role_literals(assignments: Sequence[RoleAssignment]) -> tuple[RoleNameLiteral, ...]:
    seen: list[RoleNameLiteral] = []
    for assignment in assignments:
        role_val: RoleNameLiteral = assignment.role.value  # type: ignore[assignment]
        if role_val not in seen:
            seen.append(role_val)
    return tuple(seen)


def to_auth_user_view(user: User, assignments: Sequence[RoleAssignment]) -> AuthUserView:
    """User と有効ロール付与一覧を公開用 AuthUserView へ変換する。"""
    return AuthUserView(
        id=user.id.value,
        email=user.email.value if user.email is not None else None,
        login_id=user.login_id.value if user.login_id is not None else None,
        display_name=user.display_name.value,
        affiliation_type=user.affiliation.scope_type.value,  # type: ignore[arg-type]
        tenant_id=user.affiliation.tenant_id.value if user.affiliation.tenant_id else None,
        roles=_to_role_literals(assignments),
        status=user.status.value,  # type: ignore[arg-type]
        created_at=user.created_at.value,
        updated_at=user.updated_at.value,
        valid_until=user.valid_until,
        must_change_password=user.must_change_password,
    )


def to_auth_principal(user: User, assignments: Sequence[RoleAssignment]) -> AuthPrincipal:
    """User と最新有効ロール一覧を認証主体 AuthPrincipal へ変換する。"""
    return AuthPrincipal(
        user_id=user.id.value,
        email=user.email.value if user.email is not None else None,
        login_id=user.login_id.value if user.login_id is not None else None,
        display_name=user.display_name.value,
        scope_type=user.affiliation.scope_type.value,  # type: ignore[arg-type]
        tenant_id=user.affiliation.tenant_id.value if user.affiliation.tenant_id else None,
        roles=_to_role_literals(assignments),
        must_change_password=user.must_change_password,
    )


def extract_role_names(assignments: Sequence[RoleAssignment]) -> tuple[RoleName, ...]:
    """有効ロール付与一覧から重複なしの RoleName タプルを抽出する。"""
    seen: list[RoleName] = []
    for assignment in assignments:
        if assignment.role not in seen:
            seen.append(assignment.role)
    return tuple(seen)


def _to_utc(value: datetime) -> datetime:
    """日時を UTC へ正規化する。"""
    return value.astimezone(UTC)


def to_terminal_certificate_view(certificate: TerminalCertificate) -> TerminalCertificateView:
    """TerminalCertificate を公開用 TerminalCertificateView へ変換する。"""
    return TerminalCertificateView(
        id=certificate.id.value,
        tenant_id=certificate.tenant_id.value,
        terminal_label=certificate.terminal_label.value,
        fingerprint=certificate.fingerprint.value,
        serial=certificate.serial.value,
        valid_from=_to_utc(certificate.valid_from.value),
        valid_to=_to_utc(certificate.valid_to.value),
        status=certificate.status.value,  # type: ignore[arg-type]
        issued_at=_to_utc(certificate.issued_at.value),
        issuer=certificate.issuer,
        subject=certificate.subject,
        issued_by=certificate.issued_by.value if certificate.issued_by else None,
        revoked_at=_to_utc(certificate.revoked_at.value) if certificate.revoked_at else None,
        revoked_by=certificate.revoked_by.value if certificate.revoked_by else None,
        revocation_reason=certificate.revocation_reason,
        replaced_by_certificate_id=(
            certificate.replaced_by_certificate_id.value
            if certificate.replaced_by_certificate_id
            else None
        ),
        notes=certificate.notes,
    )
