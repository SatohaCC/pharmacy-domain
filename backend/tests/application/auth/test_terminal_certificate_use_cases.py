"""端末クライアント証明書ユースケースの単体テスト（Fake ポート）。"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from types import TracebackType

import pytest

from app.application.auth.commands import AuthCommandService
from app.application.auth.contracts import (
    AuthLoginInput,
    AuthSessionView,
    IssueTerminalCertificateInput,
    RenewTerminalCertificateInput,
    RevokeTerminalCertificateInput,
)
from app.application.auth.terminal_certificate_commands import TerminalCertificateCommandService
from app.application.auth.terminal_certificate_queries import TerminalCertificateQueryService
from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.domain.auth.entities import RefreshSession, RoleAssignment, TerminalCertificate, User
from app.domain.auth.identifiers import (
    RefreshSessionId,
    RefreshTokenFamilyId,
    RoleAssignmentId,
    TenantId,
    TerminalCertificateId,
    UserId,
)
from app.domain.auth.primitives import (
    PlainPassword,
    TerminalCertificateFingerprint,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import AffiliationType, AuthScope, RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.security.jwt_codec import Hs256JwtTokenIssuer, Sha256TokenHasher
from app.infrastructure.security.password_hasher import ScryptPasswordHasher

_NOW = datetime(2026, 6, 15, 9, 0, tzinfo=UTC)
_VALID_TO = datetime(2027, 6, 15, 9, 0, tzinfo=UTC)
_FP_A = "a" * 64
_FP_B = "b" * 64
_FP_C = "c" * 64
_FP_D = "d" * 64


class _FakeClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


class _SequentialIdGenerator:
    def __init__(self) -> None:
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"cert-{self._counter}"


class _InMemoryUserRepo:
    def __init__(self, store: dict[str, User]) -> None:
        self._store = store

    def count_by_affiliation(self, affiliation_type: AffiliationType) -> int:
        return sum(1 for u in self._store.values() if u.affiliation.scope_type == affiliation_type)

    def get_by_id(self, user_id: UserId) -> User | None:
        return self._store.get(user_id.value)

    def list_by_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, User]:
        return {uid: self._store[uid.value] for uid in user_ids if uid.value in self._store}

    def get_by_email_in_scope(self, email: UserEmail, scope: AuthScope) -> User | None:
        for user in self._store.values():
            if user.affiliation == scope and user.email == email:
                return user
        return None

    def get_by_login_id_in_tenant(self, login_id: UserLoginId, tenant_id: TenantId) -> User | None:
        scope = AuthScope.tenant(tenant_id)
        for user in self._store.values():
            if user.affiliation == scope and user.login_id == login_id:
                return user
        return None

    def add(self, user: User) -> None:
        self._store[user.id.value] = user

    def save(self, user: User) -> None:
        self._store[user.id.value] = user


class _InMemoryRoleRepo:
    def __init__(self, store: dict[str, RoleAssignment]) -> None:
        self._store = store

    def list_active_for_user(self, user_id: UserId, now: AwareDatetime) -> Sequence[RoleAssignment]:
        return tuple(
            item
            for item in self._store.values()
            if item.user_id == user_id and item.is_active_at(now)
        )

    def list_active_for_users(
        self, user_ids: Sequence[UserId], now: AwareDatetime
    ) -> Sequence[RoleAssignment]:
        id_set = set(user_ids)
        return tuple(
            item
            for item in self._store.values()
            if item.user_id in id_set and item.is_active_at(now)
        )

    def list_active_user_ids_for_role(
        self, role: RoleName, scope: AuthScope, now: AwareDatetime
    ) -> tuple[UserId, ...]:
        return tuple(
            item.user_id
            for item in self._store.values()
            if item.role == role and item.scope == scope and item.is_active_at(now)
        )

    def add(self, assignment: RoleAssignment) -> None:
        self._store[assignment.id.value] = assignment

    def save(self, assignment: RoleAssignment) -> None:
        self._store[assignment.id.value] = assignment

    def revoke_all_for_user(self, user_id: UserId, now: AwareDatetime) -> None:
        for item in self._store.values():
            if item.user_id == user_id:
                item.revoke(now)


class _InMemorySessionRepo:
    def __init__(self, store: dict[str, RefreshSession]) -> None:
        self._store = store

    def get_by_id(self, session_id: RefreshSessionId) -> RefreshSession | None:
        return self._store.get(session_id.value)

    def add(self, session: RefreshSession) -> None:
        self._store[session.id.value] = session

    def save(self, session: RefreshSession) -> None:
        self._store[session.id.value] = session

    def revoke_family(self, family_id: RefreshTokenFamilyId, now: AwareDatetime) -> None:
        for session in self._store.values():
            if session.family_id == family_id:
                session.revoke(now)

    def revoke_all_for_user(self, user_id: UserId, now: AwareDatetime) -> None:
        for session in self._store.values():
            if session.user_id == user_id:
                session.revoke(now)


class _InMemoryCertificateRepo:
    def __init__(self, store: dict[str, TerminalCertificate]) -> None:
        self._store = store

    def get_by_id(self, certificate_id: TerminalCertificateId) -> TerminalCertificate | None:
        return self._store.get(certificate_id.value)

    def get_by_fingerprint(
        self, fingerprint: TerminalCertificateFingerprint
    ) -> TerminalCertificate | None:
        for certificate in self._store.values():
            if certificate.fingerprint == fingerprint:
                return certificate
        return None

    def list_for_tenant(self, tenant_id: TenantId) -> tuple[TerminalCertificate, ...]:
        return tuple(c for c in self._store.values() if c.tenant_id == tenant_id)

    def add(self, certificate: TerminalCertificate) -> None:
        self._store[certificate.id.value] = certificate

    def save(self, certificate: TerminalCertificate) -> None:
        self._store[certificate.id.value] = certificate


class _FakeUoW:
    def __init__(
        self,
        users: dict[str, User],
        roles: dict[str, RoleAssignment],
        sessions: dict[str, RefreshSession],
        certificates: dict[str, TerminalCertificate],
    ) -> None:
        self.users = _InMemoryUserRepo(users)
        self.role_assignments = _InMemoryRoleRepo(roles)
        self.refresh_sessions = _InMemorySessionRepo(sessions)
        self.terminal_certificates = _InMemoryCertificateRepo(certificates)
        self.audit_events: list[dict[str, object | None]] = []

    def __enter__(self) -> _FakeUoW:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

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
        self.audit_events.append(
            {
                "operation_type": operation_type,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "after_summary": after_summary,
            }
        )
        return None


class _FakeTenantResolver:
    def __init__(self, active_tenants: dict[str, str]) -> None:
        self._active = active_tenants

    def resolve_tenant_id_by_corporation_key(self, normalized_corporation_key: str) -> str | None:
        for tenant_id, corp_key in self._active.items():
            if corp_key == normalized_corporation_key:
                return tenant_id
        return None

    def get_corporation_key_by_tenant_id(self, tenant_id: str) -> str | None:
        return self._active.get(tenant_id)

    def is_tenant_active(self, tenant_id: str) -> bool:
        return tenant_id in self._active


class _FakeAuthReadGateway:
    def __init__(
        self,
        users: dict[str, User],
        roles: dict[str, RoleAssignment],
        active_tenants: set[str],
    ) -> None:
        self._users = users
        self._roles = roles
        self._active_tenants = active_tenants

    def get_by_id(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    def list_active_roles_for_user(self, user_id: str, now: datetime) -> Sequence[RoleAssignment]:
        now_vo = AwareDatetime(now)
        return tuple(
            r for r in self._roles.values() if r.user_id.value == user_id and r.is_active_at(now_vo)
        )

    def list_by_affiliation(
        self, affiliation_type: AffiliationType, *, tenant_id: str | None = None
    ) -> Sequence[User]:
        return tuple(
            u
            for u in self._users.values()
            if u.affiliation.scope_type == affiliation_type
            and (
                tenant_id is None
                or (u.affiliation.tenant_id and u.affiliation.tenant_id.value == tenant_id)
            )
        )

    def list_active_roles_for_users(
        self, user_ids: Sequence[str], now: datetime
    ) -> Sequence[RoleAssignment]:
        now_vo = AwareDatetime(now)
        id_set = set(user_ids)
        return tuple(
            r for r in self._roles.values() if r.user_id.value in id_set and r.is_active_at(now_vo)
        )

    def is_tenant_active(self, tenant_id: str) -> bool:
        return tenant_id in self._active_tenants


class _FakeCertificateReadGateway:
    def __init__(self, store: dict[str, TerminalCertificate]) -> None:
        self._store = store

    def get_by_id(self, certificate_id: str) -> TerminalCertificate | None:
        return self._store.get(certificate_id)

    def list_for_tenant(self, tenant_id: str) -> Sequence[TerminalCertificate]:
        return tuple(c for c in self._store.values() if c.tenant_id.value == tenant_id)


def _seed_actor(
    users: dict[str, User],
    roles: dict[str, RoleAssignment],
    *,
    user_id: str,
    tenant_id: str | None,
    login_id: str | None,
    role: RoleName,
    now: AwareDatetime,
    password_hash: object,
    disabled: bool = False,
) -> User:
    if tenant_id is None:
        user = User.create_vendor_user(
            actor_id=UserId("seed"),
            user_id=UserId(user_id),
            email=UserEmail.parse(f"{user_id}@example.com"),
            display_name=UserDisplayName.parse(user_id),
            password_hash=password_hash,  # type: ignore[arg-type]
            now=now,
        )
    else:
        assert login_id is not None
        user = User.create_tenant_user(
            actor_id=None,
            user_id=UserId(user_id),
            tenant_id=TenantId(tenant_id),
            login_id=UserLoginId.parse(login_id),
            display_name=UserDisplayName.parse(user_id),
            password_hash=password_hash,  # type: ignore[arg-type]
            now=now,
        )
    if disabled:
        user.disable(now)
    users[user.id.value] = user
    assignment = RoleAssignment.grant_to_user(
        assignment_id=RoleAssignmentId(f"role-{user_id}"),
        user=user,
        role=role,
        scope=user.affiliation,
        valid_from=now,
        valid_to=None,
        granted_at=now,
        granted_by=None,
    )
    roles[assignment.id.value] = assignment
    return user


def _setup_services(
    *,
    require_client_cert: bool = False,
    created_uows: list[_FakeUoW] | None = None,
) -> tuple[TerminalCertificateCommandService, TerminalCertificateQueryService, AuthCommandService]:
    users: dict[str, User] = {}
    roles: dict[str, RoleAssignment] = {}
    sessions: dict[str, RefreshSession] = {}
    certificates: dict[str, TerminalCertificate] = {}
    clock = _FakeClock(_NOW)
    id_gen = _SequentialIdGenerator()
    hasher = ScryptPasswordHasher()
    now = AwareDatetime(_NOW)
    password_hash = hasher.hash(PlainPassword.parse("TenantExample123!"))
    _seed_actor(
        users,
        roles,
        user_id="v-admin",
        tenant_id=None,
        login_id=None,
        role=RoleName.VENDOR_ADMIN,
        now=now,
        password_hash=password_hash,
    )
    _seed_actor(
        users,
        roles,
        user_id="v-member",
        tenant_id=None,
        login_id=None,
        role=RoleName.VENDOR_MEMBER,
        now=now,
        password_hash=password_hash,
    )
    _seed_actor(
        users,
        roles,
        user_id="t-admin-a",
        tenant_id="corp-a",
        login_id="admin",
        role=RoleName.TENANT_ADMIN,
        now=now,
        password_hash=password_hash,
    )
    _seed_actor(
        users,
        roles,
        user_id="t-admin-b",
        tenant_id="corp-b",
        login_id="admin",
        role=RoleName.TENANT_ADMIN,
        now=now,
        password_hash=password_hash,
    )
    _seed_actor(
        users,
        roles,
        user_id="t-viewer-a",
        tenant_id="corp-a",
        login_id="viewer",
        role=RoleName.TENANT_VIEWER,
        now=now,
        password_hash=password_hash,
    )
    _seed_actor(
        users,
        roles,
        user_id="t-disabled-a",
        tenant_id="corp-a",
        login_id="disabled",
        role=RoleName.TENANT_ADMIN,
        now=now,
        password_hash=password_hash,
        disabled=True,
    )
    resolver = _FakeTenantResolver({"corp-a": "KEYAAA", "corp-b": "KEYBBB"})

    def uow_factory() -> _FakeUoW:
        fake = _FakeUoW(users, roles, sessions, certificates)
        if created_uows is not None:
            created_uows.append(fake)
        return fake

    commands = TerminalCertificateCommandService(
        uow_factory=uow_factory,
        clock=clock,
        id_generator=id_gen,
        tenant_key_resolver=resolver,
    )
    queries = TerminalCertificateQueryService(
        read_gateway=_FakeCertificateReadGateway(certificates),
        auth_gateway=_FakeAuthReadGateway(users, roles, {"corp-a", "corp-b"}),
        clock=clock,
    )
    auth = AuthCommandService(
        uow_factory=uow_factory,
        clock=clock,
        id_generator=id_gen,
        password_hasher=hasher,
        token_hasher=Sha256TokenHasher(),
        jwt_issuer=Hs256JwtTokenIssuer(
            secret_key="test-secret-key-at-least-32-characters-long",
            issuer="pharmacy-domain-test",
        ),
        tenant_key_resolver=resolver,
        require_client_cert=require_client_cert,
    )
    return commands, queries, auth


def _issue_input(fingerprint: str, **overrides: object) -> IssueTerminalCertificateInput:
    params: dict[str, object] = {
        "tenant_id": "corp-a",
        "terminal_label": "受付端末1",
        "fingerprint": fingerprint,
        "serial": "00:11:22",
        "valid_to": _VALID_TO,
    }
    params.update(overrides)
    return IssueTerminalCertificateInput(**params)  # type: ignore[arg-type]


def test_vendor_admin_can_issue_certificate() -> None:
    """ベンダー管理者は対象法人の証明書を台帳登録できること。"""
    commands, _, _ = _setup_services()

    created = commands.issue_certificate("v-admin", _issue_input(_FP_A))

    assert created.tenant_id == "corp-a"
    assert created.status == "active"
    assert created.fingerprint == _FP_A
    assert created.issued_by == "v-admin"
    assert created.valid_from == _NOW


def test_tenant_admin_can_issue_for_own_tenant_with_defaults() -> None:
    """法人管理者は自法人の証明書を登録でき、有効期間開始は省略時に現在時刻になること。"""
    commands, queries, _ = _setup_services()

    created = commands.issue_certificate(
        "t-admin-a",
        _issue_input(_FP_A, issuer="CN=Test CA", subject="CN=terminal-1", notes="受付用"),
    )

    assert created.issuer == "CN=Test CA"
    assert created.subject == "CN=terminal-1"
    assert created.notes == "受付用"
    listed = queries.list_certificates("t-admin-a", "corp-a")
    assert listed.total == 1
    assert listed.items[0].id == created.id


def test_vendor_member_can_issue_but_viewer_and_disabled_cannot() -> None:
    """ベンダー担当者は登録でき、法人一般者・無効化済み管理者は拒否されること。"""
    commands, _, _ = _setup_services()

    created = commands.issue_certificate("v-member", _issue_input(_FP_A))
    assert created.issued_by == "v-member"

    for actor_id in ("t-viewer-a", "t-disabled-a"):
        with pytest.raises(ApplicationAuthorizationError) as exc:
            commands.issue_certificate(actor_id, _issue_input(_FP_B))
        assert exc.value.code == "CERTIFICATE_MANAGER_REQUIRED"


def test_issue_rejects_cross_tenant_and_inactive_tenant() -> None:
    """他法人管理者と利用不可法人への登録が拒否されること。"""
    commands, _, _ = _setup_services()

    with pytest.raises(ApplicationAuthorizationError) as forbidden:
        commands.issue_certificate("t-admin-b", _issue_input(_FP_A))
    assert forbidden.value.code == "CERTIFICATE_MANAGER_REQUIRED"

    with pytest.raises(ApplicationNotFoundError) as missing:
        commands.issue_certificate("v-admin", _issue_input(_FP_A, tenant_id="corp-x"))
    assert missing.value.code == "TENANT_NOT_FOUND"


def test_issue_rejects_duplicate_fingerprint_and_invalid_validity() -> None:
    """フィンガープリント重複と不正な有効期間が拒否されること。"""
    commands, _, _ = _setup_services()
    commands.issue_certificate("v-admin", _issue_input(_FP_A))

    with pytest.raises(ApplicationConflictError) as dup:
        commands.issue_certificate("v-admin", _issue_input(_FP_A, tenant_id="corp-b"))
    assert dup.value.code == "DUPLICATE_CERTIFICATE_FINGERPRINT"

    with pytest.raises(ApplicationValidationError) as invalid:
        commands.issue_certificate(
            "v-admin",
            _issue_input(_FP_B, valid_from=_VALID_TO, valid_to=_VALID_TO),
        )
    assert invalid.value.code == "INVALID_CERTIFICATE_VALIDITY"


def test_renew_switches_to_new_certificate_and_revokes_old() -> None:
    """更新では新証明書が発行され、旧証明書は切替先付きで失効すること。"""
    commands, queries, _ = _setup_services()
    old = commands.issue_certificate("t-admin-a", _issue_input(_FP_A))

    renewed = commands.renew_certificate(
        "t-admin-a",
        old.id,
        RenewTerminalCertificateInput(
            fingerprint=_FP_B, serial="00:11:33", valid_to=_VALID_TO + timedelta(days=365)
        ),
    )

    assert renewed.id != old.id
    assert renewed.status == "active"
    assert renewed.terminal_label == old.terminal_label
    assert renewed.tenant_id == old.tenant_id
    fetched_old = queries.get_certificate("t-admin-a", old.id)
    assert fetched_old.status == "revoked"
    assert fetched_old.revocation_reason == "更新による切替"
    assert fetched_old.replaced_by_certificate_id == renewed.id
    listed = queries.list_certificates("t-admin-a", "corp-a")
    assert listed.total == 2


def test_renew_and_revoke_audit_summaries_distinguish_transitions() -> None:
    """更新と失効の監査要約で切替先・理由が識別できること。"""
    created_uows: list[_FakeUoW] = []
    commands, _, _ = _setup_services(created_uows=created_uows)
    old = commands.issue_certificate("t-admin-a", _issue_input(_FP_A))
    renewed = commands.renew_certificate(
        "t-admin-a",
        old.id,
        RenewTerminalCertificateInput(
            fingerprint=_FP_B, serial="00:11:33", valid_to=_VALID_TO + timedelta(days=365)
        ),
    )
    commands.revoke_certificate(
        "t-admin-a", renewed.id, RevokeTerminalCertificateInput(reason="漏洩の疑い")
    )

    summaries = [
        event["after_summary"]
        for uow in created_uows
        for event in uow.audit_events
        if event["resource_type"] == "terminal_certificate"
    ]
    assert summaries[0] is None
    renew_summary = summaries[1]
    assert isinstance(renew_summary, dict)
    assert renew_summary["transition"] == "renew"
    assert renew_summary["revoked_certificate_id"] == old.id
    assert renew_summary["replaced_by"] == renewed.id
    assert renew_summary["revocation_reason"] == "更新による切替"
    revoke_summary = summaries[2]
    assert isinstance(revoke_summary, dict)
    assert revoke_summary["transition"] == "revoke"
    assert revoke_summary["revocation_reason"] == "漏洩の疑い"


def test_renew_rejects_revoked_unknown_and_cross_tenant() -> None:
    """失効済み・存在しない・他法人の証明書の更新が拒否されること。"""
    commands, _, _ = _setup_services()
    old = commands.issue_certificate("v-admin", _issue_input(_FP_A))
    commands.revoke_certificate("v-admin", old.id, RevokeTerminalCertificateInput(reason="紛失"))
    other = commands.issue_certificate("v-admin", _issue_input(_FP_B, tenant_id="corp-b"))

    def _renew_input() -> RenewTerminalCertificateInput:
        return RenewTerminalCertificateInput(
            fingerprint=_FP_C, serial="00:11:44", valid_to=_VALID_TO
        )

    with pytest.raises(ApplicationConflictError) as revoked:
        commands.renew_certificate("v-admin", old.id, _renew_input())
    assert revoked.value.code == "TERMINAL_CERTIFICATE_REVOKED"

    with pytest.raises(ApplicationNotFoundError) as missing:
        commands.renew_certificate("v-admin", "cert-999", _renew_input())
    assert missing.value.code == "TERMINAL_CERTIFICATE_NOT_FOUND"

    with pytest.raises(ApplicationAuthorizationError) as forbidden:
        commands.renew_certificate("t-admin-a", other.id, _renew_input())
    assert forbidden.value.code == "CERTIFICATE_MANAGER_REQUIRED"


def test_revoke_and_double_revoke() -> None:
    """失効は理由付きで記録され、二重失効は拒否されること。"""
    commands, queries, _ = _setup_services()
    created = commands.issue_certificate("t-admin-a", _issue_input(_FP_A))

    revoked = commands.revoke_certificate(
        "v-member", created.id, RevokeTerminalCertificateInput(reason="漏洩の疑い")
    )

    assert revoked.status == "revoked"
    assert revoked.revocation_reason == "漏洩の疑い"
    assert revoked.revoked_by == "v-member"
    assert revoked.revoked_at == _NOW
    assert queries.get_certificate("v-admin", created.id).status == "revoked"

    with pytest.raises(ApplicationConflictError) as twice:
        commands.revoke_certificate("v-admin", created.id, RevokeTerminalCertificateInput())
    assert twice.value.code == "TERMINAL_CERTIFICATE_REVOKED"


def test_list_and_get_authorization() -> None:
    """参照はベンダースタッフと自法人の法人管理者に限定されること。"""
    commands, queries, _ = _setup_services()
    created = commands.issue_certificate("v-admin", _issue_input(_FP_A))

    assert queries.list_certificates("v-member", "corp-a").total == 1
    assert queries.get_certificate("v-admin", created.id).id == created.id

    with pytest.raises(ApplicationAuthorizationError):
        queries.list_certificates("t-admin-b", "corp-a")
    with pytest.raises(ApplicationAuthorizationError):
        queries.get_certificate("t-admin-b", created.id)
    with pytest.raises(ApplicationAuthorizationError):
        queries.list_certificates("t-viewer-a", "corp-a")
    with pytest.raises(ApplicationNotFoundError) as missing:
        queries.get_certificate("v-admin", "cert-999")
    assert missing.value.code == "TERMINAL_CERTIFICATE_NOT_FOUND"
    with pytest.raises(ApplicationAuthenticationError) as unauthenticated:
        queries.list_certificates("unknown-user", "corp-a")
    assert unauthenticated.value.code == "UNAUTHORIZED"


def test_login_requires_usable_client_certificate_when_enabled() -> None:
    """証明書認証の有効時は利用可能な証明書の提示がなければログインできないこと。AC-01相当。"""
    commands, _, auth = _setup_services(require_client_cert=True)
    commands.issue_certificate("v-admin", _issue_input(_FP_A))
    old = commands.issue_certificate("v-admin", _issue_input(_FP_B, terminal_label="裏口端末"))
    commands.revoke_certificate("v-admin", old.id, RevokeTerminalCertificateInput(reason="切替"))
    commands.issue_certificate(
        "v-admin",
        _issue_input(
            _FP_C,
            terminal_label="期限切れ端末",
            valid_from=_NOW - timedelta(days=60),
            valid_to=_NOW - timedelta(days=1),
        ),
    )
    commands.issue_certificate("v-admin", _issue_input(_FP_D, tenant_id="corp-b"))

    def _login(fingerprint: str | None) -> AuthSessionView:
        return auth.login(
            AuthLoginInput(
                password="TenantExample123!",
                login_id="admin",
                scope_type="tenant",
                corporation_key="keyaaa",
                client_cert_corporation_key="KEYAAA",
                client_cert_fingerprint=fingerprint,
            )
        )

    assert _login(_FP_A).user.login_id == "admin"

    for rejected in (None, "9" * 64, _FP_B, _FP_C, _FP_D, "not-a-fingerprint"):
        with pytest.raises(ApplicationAuthenticationError) as exc:
            _login(rejected)
        assert exc.value.code == "INVALID_CREDENTIALS"


def test_login_without_client_certificate_still_works_when_disabled() -> None:
    """証明書認証の無効時は従来どおり証明書なしでログインできること。"""
    _, _, auth = _setup_services(require_client_cert=False)

    session = auth.login(
        AuthLoginInput(
            password="TenantExample123!",
            login_id="admin",
            scope_type="tenant",
            tenant_id="corp-a",
        )
    )

    assert session.user.login_id == "admin"
