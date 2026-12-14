"""共通認証アプリケーションユースケースの単体テスト（Fake ポート）。"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from types import TracebackType

import pytest

from app.application.auth.commands import (
    AuthCommandService,
    AuthTokenVerifierService,
    VendorUserCommandService,
)
from app.application.auth.contracts import (
    AuthLoginInput,
    BootstrapVendorAdminInput,
    CreateVendorUserInput,
    LogoutAuthSessionInput,
    RefreshAuthSessionInput,
)
from app.application.auth.queries import AuthUserQueryService
from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
    ApplicationConflictError,
)
from app.domain.auth.entities import (
    RefreshSession,
    RoleAssignment,
    TerminalCertificate,
    User,
)
from app.domain.auth.exceptions import DuplicateUserEmailError, DuplicateUserLoginIdError
from app.domain.auth.identifiers import (
    RefreshSessionId,
    RefreshTokenFamilyId,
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
from app.domain.auth.value_objects import AffiliationType, AuthScope
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.security.jwt_codec import Hs256JwtTokenIssuer, Sha256TokenHasher
from app.infrastructure.security.password_hasher import ScryptPasswordHasher


class _FakeClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current

    def advance(self, *, minutes: int) -> None:
        self.current += timedelta(minutes=minutes)


class _SequentialIdGenerator:
    def __init__(self) -> None:
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"id-{self._counter}"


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
        if user.affiliation.scope_type == AffiliationType.VENDOR:
            assert user.email is not None
            if self.get_by_email_in_scope(user.email, user.affiliation) is not None:
                raise DuplicateUserEmailError("重複", code="DUPLICATE_VENDOR_EMAIL")
        else:
            assert user.affiliation.tenant_id is not None and user.login_id is not None
            if (
                self.get_by_login_id_in_tenant(user.login_id, user.affiliation.tenant_id)
                is not None
            ):
                raise DuplicateUserLoginIdError("重複", code="DUPLICATE_USER_LOGIN_ID")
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
        self, role: object, scope: AuthScope, now: AwareDatetime
    ) -> tuple[UserId, ...]:
        seen: list[UserId] = []
        for item in self._store.values():
            if (
                item.role == role
                and item.scope == scope
                and item.is_active_at(now)
                and item.user_id not in seen
            ):
                seen.append(item.user_id)
        return tuple(seen)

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
        return tuple(
            sorted(
                (c for c in self._store.values() if c.tenant_id == tenant_id),
                key=lambda c: c.issued_at.value,
                reverse=True,
            )
        )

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
        certificates: dict[str, TerminalCertificate] | None = None,
    ) -> None:
        self.users = _InMemoryUserRepo(users)
        self.role_assignments = _InMemoryRoleRepo(roles)
        self.refresh_sessions = _InMemorySessionRepo(sessions)
        self.terminal_certificates = _InMemoryCertificateRepo(
            certificates if certificates is not None else {}
        )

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
        return None


class _FakeReadGateway:
    def __init__(self, users: dict[str, User], roles: dict[str, RoleAssignment]) -> None:
        self._users = users
        self._roles = roles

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


def _setup_services():
    users: dict[str, User] = {}
    roles: dict[str, RoleAssignment] = {}
    sessions: dict[str, RefreshSession] = {}
    clock = _FakeClock(datetime(2026, 11, 26, 9, 0, tzinfo=UTC))
    id_gen = _SequentialIdGenerator()
    pw_hasher = ScryptPasswordHasher()
    token_hasher = Sha256TokenHasher()
    jwt_issuer = Hs256JwtTokenIssuer(
        secret_key="test-secret-key-at-least-32-characters-long",
        issuer="pharmacy-domain",
    )

    def uow_factory() -> _FakeUoW:
        return _FakeUoW(users, roles, sessions)

    read_gateway = _FakeReadGateway(users, roles)

    auth_cmd = AuthCommandService(
        uow_factory=uow_factory,
        clock=clock,
        id_generator=id_gen,
        password_hasher=pw_hasher,
        token_hasher=token_hasher,
        jwt_issuer=jwt_issuer,
    )
    vendor_cmd = VendorUserCommandService(
        uow_factory=uow_factory,
        clock=clock,
        id_generator=id_gen,
        password_hasher=pw_hasher,
    )
    user_qry = AuthUserQueryService(read_gateway=read_gateway, clock=clock)
    verifier = AuthTokenVerifierService(
        jwt_issuer=jwt_issuer,
        read_gateway=read_gateway,
        clock=clock,
    )
    return clock, auth_cmd, vendor_cmd, user_qry, verifier, roles


def test_unified_auth_bootstrap_login_refresh_role_check_and_revocation() -> None:
    clock, auth_cmd, vendor_cmd, user_qry, verifier, roles = _setup_services()

    admin = auth_cmd.bootstrap_initial_vendor_admin(
        BootstrapVendorAdminInput(
            email="Admin@Example.COM",
            display_name="初期管理者",
            password="AdminPassword123!",
        )
    )
    assert admin.email == "admin@example.com"
    assert admin.affiliation_type == "vendor"
    assert admin.roles == ("vendor_admin",)

    with pytest.raises(ApplicationConflictError) as dup_boot:
        auth_cmd.bootstrap_initial_vendor_admin(
            BootstrapVendorAdminInput(
                email="admin2@example.com",
                display_name="2人目",
                password="AdminPassword123!",
            )
        )
    assert dup_boot.value.code == "BOOTSTRAP_ADMIN_ALREADY_EXISTS"

    session1 = auth_cmd.login(
        AuthLoginInput(email="admin@example.com", password="AdminPassword123!")
    )
    assert session1.access_token_expires_in_seconds == 1800
    assert session1.refresh_token_expires_in_seconds == 28800

    principal = verifier.verify_access_token(session1.access_token)
    assert principal.roles == ("vendor_admin",)

    # 30分経過後は期限切れ、480分以内ならリフレッシュ可。
    clock.advance(minutes=30)
    with pytest.raises(ApplicationAuthenticationError) as expired:
        verifier.verify_access_token(session1.access_token)
    assert expired.value.code == "AUTH_TOKEN_EXPIRED"

    session2 = auth_cmd.refresh(RefreshAuthSessionInput(refresh_token=session1.refresh_token))
    # 再利用検知でファミリー全失効。
    with pytest.raises(ApplicationAuthenticationError) as reuse:
        auth_cmd.refresh(RefreshAuthSessionInput(refresh_token=session1.refresh_token))
    assert reuse.value.code == "REFRESH_TOKEN_REVOKED"
    with pytest.raises(ApplicationAuthenticationError):
        auth_cmd.refresh(RefreshAuthSessionInput(refresh_token=session2.refresh_token))

    # 社員発行・権限チェック・ロール剥奪の即時反映。
    session3 = auth_cmd.login(
        AuthLoginInput(email="admin@example.com", password="AdminPassword123!")
    )
    member = vendor_cmd.create_vendor_user(
        admin.id,
        CreateVendorUserInput(
            email="member@example.com",
            display_name="運用社員",
            roles=("vendor_member",),
            password="MemberPassword123!",
        ),
    )
    assert member.roles == ("vendor_member",)
    assert user_qry.list_vendor_users(admin.id).total == 2

    with pytest.raises(ApplicationAuthorizationError) as forbidden:
        user_qry.list_vendor_users(member.id)
    assert forbidden.value.code == "VENDOR_ADMIN_REQUIRED"

    # ロールを剥奪すると、既存アクセストークン検証時にも即時ロールが落ちる。
    for assignment in roles.values():
        if assignment.user_id.value == admin.id:
            assignment.revoke(AwareDatetime(clock.now()))
    revoked_principal = verifier.verify_access_token(session3.access_token)
    assert revoked_principal.roles == ()

    auth_cmd.logout(LogoutAuthSessionInput(refresh_token=session3.refresh_token))
    with pytest.raises(ApplicationAuthenticationError):
        auth_cmd.refresh(RefreshAuthSessionInput(refresh_token=session3.refresh_token))


def test_tenant_login_id_and_scope_mismatch_rejection(tmp_path: object) -> None:
    clock = _FakeClock(datetime(2026, 11, 26, 9, 0, tzinfo=UTC))
    ids = _SequentialIdGenerator()
    hasher = ScryptPasswordHasher()
    token_hasher = Sha256TokenHasher()
    jwt_issuer = Hs256JwtTokenIssuer(
        secret_key="test-secret-key-at-least-32-characters-long",
        issuer="pharmacy-domain-test",
    )

    users: dict[str, User] = {}
    roles: dict[str, RoleAssignment] = {}
    sessions: dict[str, RefreshSession] = {}
    uow_factory = lambda: _FakeUoW(users, roles, sessions)  # noqa: E731
    auth_cmd = AuthCommandService(
        uow_factory=uow_factory,
        clock=clock,
        id_generator=ids,
        password_hasher=hasher,
        token_hasher=token_hasher,
        jwt_issuer=jwt_issuer,
    )

    now = AwareDatetime(clock.now())
    pw_hash = hasher.hash(PlainPassword.parse("TenantPass123!"))
    tenant_user = User.create_tenant_user(
        actor_id=None,
        user_id=UserId("t-1"),
        tenant_id=TenantId("corp-1"),
        login_id=UserLoginId.parse("Staff-01"),
        email=None,
        display_name=UserDisplayName.parse("法人太郎"),
        password_hash=pw_hash,
        now=now,
    )
    tenant_with_email = User.create_tenant_user(
        actor_id=None,
        user_id=UserId("t-2"),
        tenant_id=TenantId("corp-1"),
        login_id=UserLoginId.parse("staff-02"),
        email=UserEmail.parse("tenant-only@example.com"),
        display_name=UserDisplayName.parse("法人花子"),
        password_hash=pw_hash,
        now=now,
    )
    vendor_user = User.create_bootstrap_vendor_admin(
        user_id=UserId("v-1"),
        email=UserEmail.parse("vendor@example.com"),
        display_name=UserDisplayName.parse("ベンダー"),
        password_hash=pw_hash,
        now=now,
    )
    users[tenant_user.id.value] = tenant_user
    users[tenant_with_email.id.value] = tenant_with_email
    users[vendor_user.id.value] = vendor_user

    # 大文字混在 login_id かつ email 未設定で法人ログイン成功。
    session = auth_cmd.login(
        AuthLoginInput(
            scope_type="tenant",
            tenant_id="corp-1",
            login_id="  STAFF-01 ",
            password="TenantPass123!",
        )
    )
    assert session.user.id == "t-1"
    assert session.user.login_id == "staff-01"
    assert session.user.email is None

    # 法人側で email を渡したり、ベンダー側で login_id や法人IDを渡すなどスコープ混在は拒否。
    invalid_inputs = [
        AuthLoginInput(
            scope_type="tenant",
            tenant_id="corp-1",
            email="staff@example.com",
            login_id="staff-01",
            password="TenantPass123!",
        ),
        AuthLoginInput(
            scope_type="tenant",
            tenant_id="corp-2",
            login_id="staff-01",
            password="TenantPass123!",
        ),
        AuthLoginInput(
            scope_type="vendor",
            login_id="staff-01",
            password="TenantPass123!",
        ),
        AuthLoginInput(
            scope_type="vendor",
            email="tenant-only@example.com",
            password="TenantPass123!",
        ),
        AuthLoginInput(
            scope_type="vendor",
            email="vendor@example.com",
            tenant_id="corp-1",
            password="TenantPass123!",
        ),
        AuthLoginInput(
            scope_type="tenant",
            tenant_id="corp-1",
            login_id="vendor@example.com",
            password="TenantPass123!",
        ),
    ]
    for bad_input in invalid_inputs:
        with pytest.raises(ApplicationAuthenticationError) as err:
            auth_cmd.login(bad_input)
        assert err.value.code == "INVALID_CREDENTIALS"
