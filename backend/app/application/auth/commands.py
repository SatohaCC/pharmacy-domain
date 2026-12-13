"""共通認証・スコープ付きロール管理のコマンドユースケース。"""

import hmac
import re
from datetime import datetime

from app.application.auth.contracts import (
    AuthLoginInput,
    AuthPrincipal,
    AuthSessionView,
    AuthUserView,
    BootstrapVendorAdminInput,
    ChangePasswordInput,
    CreateVendorUserInput,
    LogoutAuthSessionInput,
    RefreshAuthSessionInput,
    ResetVendorUserPasswordInput,
    UpdateVendorUserInput,
)
from app.application.auth.mappers import (
    extract_role_names,
    to_auth_principal,
    to_auth_user_view,
)
from app.application.auth.ports import (
    AuthUnitOfWork,
    AuthUnitOfWorkFactory,
    AuthUserReadGateway,
    JwtTokenIssuer,
    PasswordHasher,
    TenantKeyResolver,
    TokenHasher,
)
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.entities import (
    ACCESS_TOKEN_TTL_MINUTES,
    REFRESH_TOKEN_TTL_MINUTES,
    RefreshSession,
    RoleAssignment,
    User,
)
from app.domain.auth.exceptions import (
    AuthUserNotFoundError,
    BootstrapAdminAlreadyExistsError,
    DuplicateUserEmailError,
)
from app.domain.auth.identifiers import (
    RefreshSessionId,
    RefreshTokenFamilyId,
    RoleAssignmentId,
    TenantId,
    UserId,
)
from app.domain.auth.primitives import (
    PlainPassword,
    TerminalCertificateFingerprint,
    UserDisplayName,
    UserEmail,
    UserLoginId,
)
from app.domain.auth.value_objects import (
    AffiliationType,
    AuthScope,
    RoleName,
    TokenType,
    UserStatus,
)
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime

_ACCESS_TOKEN_TTL_SECONDS = ACCESS_TOKEN_TTL_MINUTES * 60
_REFRESH_TOKEN_TTL_SECONDS = REFRESH_TOKEN_TTL_MINUTES * 60
_INVALID_CREDENTIALS_MESSAGE = "認証情報が正しくありません。"
_CORPORATION_KEY_PATTERN = re.compile(r"^[A-Z0-9]{6}$")


def _normalize_corporation_key(raw: str | None) -> str | None:
    if raw is None:
        return None
    normalized = raw.strip().upper()
    if not _CORPORATION_KEY_PATTERN.fullmatch(normalized):
        raise ApplicationValidationError(
            _INVALID_CREDENTIALS_MESSAGE,
            code="INVALID_CREDENTIALS",
        )
    return normalized


def _build_scope(scope_type: str, tenant_id: str | None) -> AuthScope:
    if scope_type == AffiliationType.VENDOR.value:
        if tenant_id is not None:
            raise ApplicationValidationError(
                "ベンダースコープでは tenant_id を指定できません。",
                code="INVALID_ROLE_SCOPE",
            )
        return AuthScope.vendor()
    if scope_type == AffiliationType.TENANT.value:
        if not tenant_id:
            raise ApplicationValidationError(
                "テナントスコープでは tenant_id が必須です。",
                code="INVALID_ROLE_SCOPE",
            )
        return AuthScope.tenant(TenantId.parse(tenant_id))
    raise ApplicationValidationError(
        "不正なスコープ種別です。",
        code="INVALID_ROLE_SCOPE",
    )


class AuthCommandService:
    """初期ベンダー管理者発行・ログイン・トークン更新・ログアウトのコマンドユースケース。"""

    def __init__(
        self,
        *,
        uow_factory: AuthUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
        password_hasher: PasswordHasher,
        token_hasher: TokenHasher,
        jwt_issuer: JwtTokenIssuer,
        tenant_key_resolver: TenantKeyResolver | None = None,
        require_client_cert: bool = False,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator
        self._password_hasher = password_hasher
        self._token_hasher = token_hasher
        self._jwt_issuer = jwt_issuer
        self._tenant_key_resolver = tenant_key_resolver
        self._require_client_cert = require_client_cert

    def bootstrap_initial_vendor_admin(self, input_data: BootstrapVendorAdminInput) -> AuthUserView:
        """最初のシステムベンダー管理アカウントを発行する（既登録時は拒否）。"""
        try:
            email = UserEmail.parse(input_data.email)
            display_name = UserDisplayName.parse(input_data.display_name)
            password = PlainPassword.parse(input_data.password)
            password_hash = self._password_hasher.hash(password)
            now = AwareDatetime(self._clock.now())
            user_id = UserId(self._id_generator.new_id())
            user = User.create_bootstrap_vendor_admin(
                user_id=user_id,
                email=email,
                display_name=display_name,
                password_hash=password_hash,
                now=now,
            )
            assignment = RoleAssignment.grant_to_user(
                assignment_id=RoleAssignmentId(self._id_generator.new_id()),
                user=user,
                role=RoleName.VENDOR_ADMIN,
                scope=AuthScope.vendor(),
                valid_from=now,
                valid_to=None,
                granted_at=now,
                granted_by=None,
            )

            with self._uow_factory() as uow:
                if uow.users.count_by_affiliation(AffiliationType.VENDOR) > 0:
                    raise BootstrapAdminAlreadyExistsError(
                        "既にシステムベンダーユーザーが登録されているため、"
                        "コンソールからの初期管理者発行は実行できません。",
                        code="BOOTSTRAP_ADMIN_ALREADY_EXISTS",
                    )
                uow.users.add(user)
                uow.role_assignments.add(assignment)
                uow.commit()
            return to_auth_user_view(user, (assignment,))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def login(self, input_data: AuthLoginInput) -> AuthSessionView:
        """スコープ別の認証識別子（ベンダーはメール、法人はユーザーID）で認証する。"""
        if not input_data.password:
            self._password_hasher.dummy_verify()
            raise ApplicationAuthenticationError(
                _INVALID_CREDENTIALS_MESSAGE,
                code="INVALID_CREDENTIALS",
            )

        try:
            if input_data.scope_type == AffiliationType.VENDOR.value:
                if input_data.corporation_key is not None:
                    raise ApplicationValidationError(
                        _INVALID_CREDENTIALS_MESSAGE,
                        code="INVALID_CREDENTIALS",
                    )
                scope = _build_scope(input_data.scope_type, input_data.tenant_id)
                if input_data.login_id is not None or not input_data.email:
                    raise ApplicationValidationError(
                        _INVALID_CREDENTIALS_MESSAGE,
                        code="INVALID_CREDENTIALS",
                    )
                email = UserEmail.parse(input_data.email)
                login_id: UserLoginId | None = None
            elif input_data.scope_type == AffiliationType.TENANT.value:
                if input_data.email is not None or not input_data.login_id:
                    raise ApplicationValidationError(
                        _INVALID_CREDENTIALS_MESSAGE,
                        code="INVALID_CREDENTIALS",
                    )
                has_corp_key = input_data.corporation_key is not None
                has_tenant_id = input_data.tenant_id is not None
                if has_corp_key == has_tenant_id:
                    raise ApplicationValidationError(
                        _INVALID_CREDENTIALS_MESSAGE,
                        code="INVALID_CREDENTIALS",
                    )
                normalized_corp_key = _normalize_corporation_key(input_data.corporation_key)
                resolved_tenant_id = input_data.tenant_id
                if normalized_corp_key is not None:
                    if self._tenant_key_resolver is None:
                        raise ApplicationValidationError(
                            _INVALID_CREDENTIALS_MESSAGE,
                            code="INVALID_CREDENTIALS",
                        )
                    resolved_tenant_id = (
                        self._tenant_key_resolver.resolve_tenant_id_by_corporation_key(
                            normalized_corp_key
                        )
                    )
                    if not resolved_tenant_id:
                        raise ApplicationValidationError(
                            _INVALID_CREDENTIALS_MESSAGE,
                            code="INVALID_CREDENTIALS",
                        )
                if self._require_client_cert:
                    cert_key = _normalize_corporation_key(input_data.client_cert_corporation_key)
                    expected_key = normalized_corp_key
                    if (
                        expected_key is None
                        and self._tenant_key_resolver is not None
                        and resolved_tenant_id
                    ):
                        expected_key = self._tenant_key_resolver.get_corporation_key_by_tenant_id(
                            resolved_tenant_id
                        )
                    if (
                        cert_key is None
                        or expected_key is None
                        or not hmac.compare_digest(cert_key, expected_key)
                    ):
                        raise ApplicationValidationError(
                            _INVALID_CREDENTIALS_MESSAGE,
                            code="INVALID_CREDENTIALS",
                        )
                scope = _build_scope(input_data.scope_type, resolved_tenant_id)
                email = None
                login_id = UserLoginId.parse(input_data.login_id)
            else:
                raise ApplicationValidationError(
                    _INVALID_CREDENTIALS_MESSAGE,
                    code="INVALID_CREDENTIALS",
                )
        except (DomainValidationError, ApplicationValidationError) as exc:
            self._password_hasher.dummy_verify()
            raise ApplicationAuthenticationError(
                _INVALID_CREDENTIALS_MESSAGE,
                code="INVALID_CREDENTIALS",
            ) from exc

        now_dt = self._clock.now()
        now = AwareDatetime(now_dt)

        with self._uow_factory() as uow:
            if scope.scope_type == AffiliationType.VENDOR:
                assert email is not None
                user = uow.users.get_by_email_in_scope(email, scope)
            else:
                assert scope.tenant_id is not None and login_id is not None
                user = uow.users.get_by_login_id_in_tenant(login_id, scope.tenant_id)
            if user is None or user.affiliation != scope:
                self._password_hasher.dummy_verify()
                raise ApplicationAuthenticationError(
                    _INVALID_CREDENTIALS_MESSAGE,
                    code="INVALID_CREDENTIALS",
                )

            if not self._password_hasher.verify(input_data.password, user.password_hash):
                raise ApplicationAuthenticationError(
                    _INVALID_CREDENTIALS_MESSAGE,
                    code="INVALID_CREDENTIALS",
                )

            if (
                scope.scope_type == AffiliationType.TENANT
                and scope.tenant_id is not None
                and self._tenant_key_resolver is not None
                and not self._tenant_key_resolver.is_tenant_active(scope.tenant_id.value)
            ):
                raise ApplicationAuthenticationError(
                    _INVALID_CREDENTIALS_MESSAGE,
                    code="INVALID_CREDENTIALS",
                )

            if scope.scope_type == AffiliationType.TENANT and self._require_client_cert:
                assert scope.tenant_id is not None
                if not self._is_presented_certificate_usable(
                    uow, input_data.client_cert_fingerprint, scope.tenant_id, now
                ):
                    self._password_hasher.dummy_verify()
                    raise ApplicationAuthenticationError(
                        _INVALID_CREDENTIALS_MESSAGE,
                        code="INVALID_CREDENTIALS",
                    )

            try:
                user.ensure_can_authenticate(now)
            except DomainError as exc:
                uow.refresh_sessions.revoke_all_for_user(user.id, now)
                if user.affiliation.tenant_id is not None:
                    uow.record_tenant_audit_event(
                        audit_id=self._id_generator.new_id(),
                        tenant_id=user.affiliation.tenant_id.value,
                        actor_user_id=user.id.value,
                        operation_type="login",
                        resource_type="auth",
                        outcome="denied",
                        occurred_at=now_dt,
                        anomaly_flags=("inactive_account_access",),
                    )
                uow.commit()
                raise from_domain_error(exc) from exc

            session_view = self._issue_session(uow, user=user, now_dt=now_dt, now=now)
            if user.affiliation.tenant_id is not None:
                uow.record_tenant_audit_event(
                    audit_id=self._id_generator.new_id(),
                    tenant_id=user.affiliation.tenant_id.value,
                    actor_user_id=user.id.value,
                    operation_type="login",
                    resource_type="auth",
                    outcome="success",
                    occurred_at=now_dt,
                )
            uow.commit()
            return session_view

    @staticmethod
    def _is_presented_certificate_usable(
        uow: AuthUnitOfWork,
        raw_fingerprint: str | None,
        tenant_id: TenantId,
        now: AwareDatetime,
    ) -> bool:
        """提示された証明書が対象法人テナントで認証利用可能かを返す。"""
        if not raw_fingerprint:
            return False
        try:
            fingerprint = TerminalCertificateFingerprint.parse(raw_fingerprint)
        except DomainValidationError:
            return False
        certificate = uow.terminal_certificates.get_by_fingerprint(fingerprint)
        return (
            certificate is not None
            and certificate.tenant_id == tenant_id
            and certificate.is_usable_at(now)
        )

    def _issue_session(
        self,
        uow: AuthUnitOfWork,
        *,
        user: User,
        now_dt: datetime,
        now: AwareDatetime,
    ) -> AuthSessionView:
        assignments = uow.role_assignments.list_active_for_user(user.id, now)
        role_names = extract_role_names(assignments)

        family_id = RefreshTokenFamilyId(self._id_generator.new_id())
        session_id = RefreshSessionId(self._id_generator.new_id())
        access_token = self._jwt_issuer.issue_access_token(
            user_id=user.id,
            scope=user.affiliation,
            roles=role_names,
            token_id=self._id_generator.new_id(),
            now=now_dt,
            token_version=user.token_version,
        )
        refresh_token = self._jwt_issuer.issue_refresh_token(
            user_id=user.id,
            scope=user.affiliation,
            roles=role_names,
            session_id=session_id,
            family_id=family_id,
            now=now_dt,
        )
        session = RefreshSession.issue(
            session_id=session_id,
            family_id=family_id,
            user_id=user.id,
            scope=user.affiliation,
            token_hash=self._token_hasher.hash_token(refresh_token),
            issued_at=now,
        )
        uow.refresh_sessions.add(session)

        return AuthSessionView(
            user=to_auth_user_view(user, assignments),
            access_token=access_token,
            refresh_token=refresh_token,
            access_token_expires_in_seconds=_ACCESS_TOKEN_TTL_SECONDS,
            refresh_token_expires_in_seconds=_REFRESH_TOKEN_TTL_SECONDS,
        )

    def refresh(self, input_data: RefreshAuthSessionInput) -> AuthSessionView:
        """リフレッシュトークンを検証・ローテーションし、再利用時はファミリー全体を失効させる。"""
        if not input_data.refresh_token.strip():
            raise ApplicationAuthenticationError(
                "リフレッシュトークンがありません。",
                code="REFRESH_TOKEN_INVALID",
            )

        now_dt = self._clock.now()
        now = AwareDatetime(now_dt)
        claims = self._jwt_issuer.verify_token(
            input_data.refresh_token,
            expected_type=TokenType.REFRESH,
            now=now_dt,
        )
        session_id = RefreshSessionId(claims.token_id)
        presented_hash = self._token_hasher.hash_token(input_data.refresh_token)

        with self._uow_factory() as uow:
            session = uow.refresh_sessions.get_by_id(session_id)
            if session is None or session.token_hash != presented_hash:
                raise ApplicationAuthenticationError(
                    "リフレッシュトークンが無効です。",
                    code="REFRESH_TOKEN_INVALID",
                )

            if session.is_reused() or session.is_revoked():
                # 再利用を検知したためファミリー全体を失効させる。
                uow.refresh_sessions.revoke_family(session.family_id, now)
                uow.commit()
                raise ApplicationAuthenticationError(
                    "セッションが無効化されました。再度ログインしてください。",
                    code="REFRESH_TOKEN_REVOKED",
                )

            if session.is_expired(now):
                session.revoke(now)
                uow.refresh_sessions.save(session)
                uow.commit()
                raise ApplicationAuthenticationError(
                    "セッションの有効期限が切れました。再度ログインしてください。",
                    code="AUTH_TOKEN_EXPIRED",
                )

            user = uow.users.get_by_id(session.user_id)
            if user is None:
                uow.refresh_sessions.revoke_family(session.family_id, now)
                uow.commit()
                raise ApplicationAuthenticationError(
                    "セッションが無効です。",
                    code="REFRESH_TOKEN_INVALID",
                )

            try:
                user.ensure_can_authenticate(now)
            except DomainError as exc:
                uow.refresh_sessions.revoke_all_for_user(user.id, now)
                uow.commit()
                raise ApplicationAuthenticationError(
                    "アカウントが無効または有効期限切れのためセッションを継続できません。",
                    code="REFRESH_TOKEN_REVOKED",
                ) from exc

            if (
                user.affiliation.scope_type == AffiliationType.TENANT
                and user.affiliation.tenant_id is not None
                and self._tenant_key_resolver is not None
                and not self._tenant_key_resolver.is_tenant_active(user.affiliation.tenant_id.value)
            ):
                raise ApplicationAuthenticationError(
                    "所属法人が利用可能ではありません。再度ログインしてください。",
                    code="REFRESH_TOKEN_REVOKED",
                )

            assignments = uow.role_assignments.list_active_for_user(user.id, now)
            role_names = extract_role_names(assignments)

            next_session_id = RefreshSessionId(self._id_generator.new_id())
            access_token = self._jwt_issuer.issue_access_token(
                user_id=user.id,
                scope=session.scope,
                roles=role_names,
                token_id=self._id_generator.new_id(),
                now=now_dt,
                token_version=user.token_version,
            )
            next_refresh_token = self._jwt_issuer.issue_refresh_token(
                user_id=user.id,
                scope=session.scope,
                roles=role_names,
                session_id=next_session_id,
                family_id=session.family_id,
                now=now_dt,
            )
            next_session = RefreshSession.issue(
                session_id=next_session_id,
                family_id=session.family_id,
                user_id=user.id,
                scope=session.scope,
                token_hash=self._token_hasher.hash_token(next_refresh_token),
                issued_at=now,
            )
            session.rotate(replaced_by_session_id=next_session_id, now=now)
            uow.refresh_sessions.save(session)
            uow.refresh_sessions.add(next_session)
            uow.commit()

            return AuthSessionView(
                user=to_auth_user_view(user, assignments),
                access_token=access_token,
                refresh_token=next_refresh_token,
                access_token_expires_in_seconds=_ACCESS_TOKEN_TTL_SECONDS,
                refresh_token_expires_in_seconds=_REFRESH_TOKEN_TTL_SECONDS,
            )

    def logout(self, input_data: LogoutAuthSessionInput) -> None:
        """ログアウト時に該当セッションファミリーを即時失効させる。"""
        raw_token = (input_data.refresh_token or "").strip()
        if not raw_token:
            return

        now_dt = self._clock.now()
        now = AwareDatetime(now_dt)
        try:
            claims = self._jwt_issuer.verify_token(
                raw_token,
                expected_type=TokenType.REFRESH,
                now=now_dt,
            )
        except ApplicationAuthenticationError:
            return

        session_id = RefreshSessionId(claims.token_id)
        with self._uow_factory() as uow:
            session = uow.refresh_sessions.get_by_id(session_id)
            if session is not None:
                uow.refresh_sessions.revoke_family(session.family_id, now)
                if claims.scope.tenant_id is not None:
                    uow.record_tenant_audit_event(
                        audit_id=self._id_generator.new_id(),
                        tenant_id=claims.scope.tenant_id.value,
                        actor_user_id=session.user_id.value,
                        operation_type="logout",
                        resource_type="auth",
                        outcome="success",
                        occurred_at=now_dt,
                    )
                uow.commit()

    def change_password(self, user_id: str, input_data: ChangePasswordInput) -> AuthSessionView:
        """現在のパスワードを検証して新しいパスワードへ変更し、既存セッションを刷新する。"""
        try:
            parsed_user_id = UserId.parse(user_id)
            new_password = PlainPassword.parse(input_data.new_password)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

        now_dt = self._clock.now()
        now = AwareDatetime(now_dt)

        with self._uow_factory() as uow:
            user = uow.users.get_by_id(parsed_user_id)
            if user is None:
                raise ApplicationAuthenticationError(
                    "認証情報が無効です。",
                    code="UNAUTHORIZED",
                )
            try:
                user.ensure_can_authenticate(now)
            except DomainError as exc:
                raise from_domain_error(exc) from exc

            if not self._password_hasher.verify(input_data.current_password, user.password_hash):
                raise ApplicationValidationError(
                    "現在のパスワードが正しくありません。",
                    code="INVALID_CURRENT_PASSWORD",
                    details={"field": "current_password"},
                )

            if input_data.new_password == input_data.current_password:
                raise ApplicationValidationError(
                    "新しいパスワードは現在のパスワードと異なるものを指定してください。",
                    code="PASSWORD_REUSE_NOT_ALLOWED",
                    details={"field": "new_password"},
                )

            new_hash = self._password_hasher.hash(new_password)
            user.change_password(new_hash, now)
            uow.users.save(user)
            uow.refresh_sessions.revoke_all_for_user(user.id, now)
            session_view = self._issue_session(uow, user=user, now_dt=now_dt, now=now)
            uow.commit()
            return session_view


class VendorUserCommandService:
    """ベンダー社員アカウント管理のコマンドユースケース。"""

    def __init__(
        self,
        *,
        uow_factory: AuthUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
        password_hasher: PasswordHasher,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator
        self._password_hasher = password_hasher

    def create_vendor_user(self, actor_id: str, input_data: CreateVendorUserInput) -> AuthUserView:
        """ベンダー管理者が新しいベンダー社員アカウントを発行しロールを付与する。"""
        try:
            actor_user_id = UserId.parse(actor_id)
            email = UserEmail.parse(input_data.email)
            display_name = UserDisplayName.parse(input_data.display_name)
            password = PlainPassword.parse(input_data.password)

            if not input_data.roles:
                raise ApplicationValidationError(
                    "付与するロールを 1 つ以上指定してください。",
                    code="INVALID_VENDOR_ROLE",
                )

            parsed_roles: list[RoleName] = []
            for raw_role in input_data.roles:
                try:
                    role_name = RoleName(raw_role)
                except ValueError as exc:
                    raise ApplicationValidationError(
                        "不正なロールが指定されました。",
                        code="INVALID_VENDOR_ROLE",
                    ) from exc
                if role_name.allowed_scope_type() != AffiliationType.VENDOR:
                    raise ApplicationValidationError(
                        "ベンダー社員にはベンダー用ロールのみ指定できます。",
                        code="INVALID_ROLE_SCOPE",
                    )
                if role_name not in parsed_roles:
                    parsed_roles.append(role_name)

            password_hash = self._password_hasher.hash(password)
            now = AwareDatetime(self._clock.now())
            new_user_id = UserId(self._id_generator.new_id())
            vendor_scope = AuthScope.vendor()

            with self._uow_factory() as uow:
                actor = uow.users.get_by_id(actor_user_id)
                if actor is None:
                    raise AuthUserNotFoundError(
                        "操作者アカウントが見つかりません。",
                        code="AUTH_USER_NOT_FOUND",
                    )
                actor_roles = uow.role_assignments.list_active_for_user(actor.id, now)
                if (
                    actor.affiliation != vendor_scope
                    or RoleName.VENDOR_ADMIN not in extract_role_names(actor_roles)
                ):
                    raise ApplicationAuthorizationError(
                        "この操作にはシステムベンダー管理者権限が必要です。",
                        code="VENDOR_ADMIN_REQUIRED",
                    )
                try:
                    actor.ensure_can_authenticate(now)
                except DomainError as exc:
                    raise ApplicationAuthorizationError(
                        "この操作にはシステムベンダー管理者権限が必要です。",
                        code="VENDOR_ADMIN_REQUIRED",
                    ) from exc

                if uow.users.get_by_email_in_scope(email, vendor_scope) is not None:
                    raise DuplicateUserEmailError(
                        "このメールアドレスのベンダーユーザーは既に登録されています。",
                        code="DUPLICATE_VENDOR_EMAIL",
                        details={"field": "email"},
                    )

                new_user = User.create_vendor_user(
                    actor_id=actor.id,
                    user_id=new_user_id,
                    email=email,
                    display_name=display_name,
                    password_hash=password_hash,
                    now=now,
                    valid_until=input_data.valid_until,
                    must_change_password=True,
                )
                assignments = tuple(
                    RoleAssignment.grant_to_user(
                        assignment_id=RoleAssignmentId(self._id_generator.new_id()),
                        user=new_user,
                        role=role_name,
                        scope=vendor_scope,
                        valid_from=now,
                        valid_to=None,
                        granted_at=now,
                        granted_by=actor.id,
                    )
                    for role_name in parsed_roles
                )
                uow.users.add(new_user)
                for assignment in assignments:
                    uow.role_assignments.add(assignment)
                uow.commit()

            return to_auth_user_view(new_user, assignments)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_vendor_admin_actor(
        self, uow: AuthUnitOfWork, actor_user_id: UserId, now: AwareDatetime
    ) -> User:
        actor = uow.users.get_by_id(actor_user_id)
        if actor is None:
            raise AuthUserNotFoundError(
                "操作者アカウントが見つかりません。",
                code="AUTH_USER_NOT_FOUND",
            )
        vendor_scope = AuthScope.vendor()
        actor_roles = uow.role_assignments.list_active_for_user(actor.id, now)
        if actor.affiliation != vendor_scope or RoleName.VENDOR_ADMIN not in extract_role_names(
            actor_roles
        ):
            raise ApplicationAuthorizationError(
                "この操作にはシステムベンダー管理者権限が必要です。",
                code="VENDOR_ADMIN_REQUIRED",
            )
        try:
            actor.ensure_can_authenticate(now)
        except DomainError as exc:
            raise ApplicationAuthorizationError(
                "この操作にはシステムベンダー管理者権限が必要です。",
                code="VENDOR_ADMIN_REQUIRED",
            ) from exc
        return actor

    def _require_vendor_target(self, uow: AuthUnitOfWork, target_user_id: UserId) -> User:
        target = uow.users.get_by_id(target_user_id)
        if target is None or target.affiliation != AuthScope.vendor():
            raise AuthUserNotFoundError(
                "対象のベンダー社員アカウントが見つかりません。",
                code="AUTH_USER_NOT_FOUND",
            )
        return target

    def _has_other_active_vendor_admin(
        self, uow: AuthUnitOfWork, target_user_id: UserId, now: AwareDatetime
    ) -> bool:
        admin_ids = uow.role_assignments.list_active_user_ids_for_role(
            RoleName.VENDOR_ADMIN, AuthScope.vendor(), now
        )
        other_ids = [uid for uid in admin_ids if uid != target_user_id]
        if not other_ids:
            return False
        other_users = uow.users.list_by_ids(other_ids)
        return any(user.is_active_at(now) for user in other_users.values())

    def _parse_vendor_roles(self, raw_roles: tuple[str, ...]) -> tuple[RoleName, ...]:
        if not raw_roles:
            raise ApplicationValidationError(
                "付与するロールを 1 つ以上指定してください。",
                code="INVALID_VENDOR_ROLE",
            )
        parsed_roles: list[RoleName] = []
        for raw_role in raw_roles:
            try:
                role_name = RoleName(raw_role)
            except ValueError as exc:
                raise ApplicationValidationError(
                    "不正なロールが指定されました。",
                    code="INVALID_VENDOR_ROLE",
                ) from exc
            if role_name.allowed_scope_type() != AffiliationType.VENDOR:
                raise ApplicationValidationError(
                    "ベンダー社員にはベンダー用ロールのみ指定できます。",
                    code="INVALID_ROLE_SCOPE",
                )
            if role_name not in parsed_roles:
                parsed_roles.append(role_name)
        return tuple(parsed_roles)

    def update_vendor_user(
        self, actor_id: str, target_user_id: str, input_data: UpdateVendorUserInput
    ) -> AuthUserView:
        """ベンダー管理者が他ベンダー社員のロール・利用終了日を更新する。"""
        try:
            actor_uid = UserId.parse(actor_id)
            target_uid = UserId.parse(target_user_id)
            parsed_roles = (
                self._parse_vendor_roles(input_data.roles) if input_data.roles is not None else None
            )
            now = AwareDatetime(self._clock.now())
            vendor_scope = AuthScope.vendor()

            with self._uow_factory() as uow:
                actor = self._require_vendor_admin_actor(uow, actor_uid, now)
                target = self._require_vendor_target(uow, target_uid)
                active_assignments = list(uow.role_assignments.list_active_for_user(target.id, now))
                target_is_active_admin = target.is_active_at(
                    now
                ) and RoleName.VENDOR_ADMIN in extract_role_names(active_assignments)

                should_revoke_sessions = False
                if parsed_roles is not None:
                    removing_admin = RoleName.VENDOR_ADMIN not in parsed_roles
                    if actor.id == target.id and removing_admin:
                        raise ApplicationAuthorizationError(
                            "自分自身の管理者権限は解除できません。",
                            code="SELF_OPERATION_FORBIDDEN",
                        )
                    if (
                        target_is_active_admin
                        and removing_admin
                        and not self._has_other_active_vendor_admin(uow, target.id, now)
                    ):
                        raise ApplicationConflictError(
                            "最後の有効なベンダー管理者の権限は解除できません。",
                            code="LAST_VENDOR_ADMIN_PROTECTED",
                        )
                    uow.role_assignments.revoke_all_for_user(target.id, now)
                    new_assignments = [
                        RoleAssignment.grant_to_user(
                            assignment_id=RoleAssignmentId(self._id_generator.new_id()),
                            user=target,
                            role=role_name,
                            scope=vendor_scope,
                            valid_from=now,
                            valid_to=None,
                            granted_at=now,
                            granted_by=actor.id,
                        )
                        for role_name in parsed_roles
                    ]
                    for assignment in new_assignments:
                        uow.role_assignments.add(assignment)
                    active_assignments = new_assignments
                    should_revoke_sessions = True

                if input_data.update_valid_until:
                    will_expire = target.would_be_expired_with(input_data.valid_until, now)
                    if actor.id == target.id and will_expire:
                        raise ApplicationAuthorizationError(
                            "自分自身を期限切れにする利用終了日は設定できません。",
                            code="SELF_OPERATION_FORBIDDEN",
                        )
                    if (
                        target_is_active_admin
                        and will_expire
                        and not self._has_other_active_vendor_admin(uow, target.id, now)
                    ):
                        raise ApplicationConflictError(
                            "最後の有効なベンダー管理者を期限切れにできません。",
                            code="LAST_VENDOR_ADMIN_PROTECTED",
                        )
                    was_expired = target.is_expired_at(now)
                    target.set_valid_until(input_data.valid_until, now)
                    if was_expired or target.is_expired_at(now):
                        should_revoke_sessions = True

                if should_revoke_sessions:
                    target.bump_token_version(now)
                    uow.refresh_sessions.revoke_all_for_user(target.id, now)
                uow.users.save(target)
                uow.commit()
                return to_auth_user_view(target, active_assignments)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def disable_vendor_user(self, actor_id: str, target_user_id: str) -> AuthUserView:
        """ベンダー管理者が他ベンダー社員アカウントを無効化し全セッションを即時失効させる。"""
        try:
            actor_uid = UserId.parse(actor_id)
            target_uid = UserId.parse(target_user_id)
            now = AwareDatetime(self._clock.now())

            with self._uow_factory() as uow:
                actor = self._require_vendor_admin_actor(uow, actor_uid, now)
                target = self._require_vendor_target(uow, target_uid)
                if actor.id == target.id:
                    raise ApplicationAuthorizationError(
                        "自分自身のアカウントは無効化できません。",
                        code="SELF_OPERATION_FORBIDDEN",
                    )
                active_assignments = list(uow.role_assignments.list_active_for_user(target.id, now))
                if target.status == UserStatus.DISABLED:
                    return to_auth_user_view(target, active_assignments)

                target_is_active_admin = target.is_active_at(
                    now
                ) and RoleName.VENDOR_ADMIN in extract_role_names(active_assignments)
                if target_is_active_admin and not self._has_other_active_vendor_admin(
                    uow, target.id, now
                ):
                    raise ApplicationConflictError(
                        "最後の有効なベンダー管理者は無効化できません。",
                        code="LAST_VENDOR_ADMIN_PROTECTED",
                    )

                target.disable(now)
                uow.users.save(target)
                uow.refresh_sessions.revoke_all_for_user(target.id, now)
                uow.commit()
                return to_auth_user_view(target, active_assignments)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def reset_vendor_user_password(
        self,
        actor_id: str,
        target_user_id: str,
        input_data: ResetVendorUserPasswordInput,
    ) -> AuthUserView:
        """ベンダー管理者が他ベンダー社員の仮パスワードを再設定し既存セッションを失効させる。"""
        try:
            actor_uid = UserId.parse(actor_id)
            target_uid = UserId.parse(target_user_id)
            password = PlainPassword.parse(input_data.password)
            password_hash = self._password_hasher.hash(password)
            now = AwareDatetime(self._clock.now())

            with self._uow_factory() as uow:
                actor = self._require_vendor_admin_actor(uow, actor_uid, now)
                target = self._require_vendor_target(uow, target_uid)
                if actor.id == target.id:
                    raise ApplicationAuthorizationError(
                        "自分自身の仮パスワード再設定は行えません。",
                        code="SELF_OPERATION_FORBIDDEN",
                    )
                if target.status != UserStatus.ACTIVE:
                    raise ApplicationConflictError(
                        "無効化されたアカウントのパスワードは再設定できません。",
                        code="USER_DISABLED",
                    )
                active_assignments = list(uow.role_assignments.list_active_for_user(target.id, now))
                target.reset_password(password_hash, now)
                uow.users.save(target)
                uow.refresh_sessions.revoke_all_for_user(target.id, now)
                uow.commit()
                return to_auth_user_view(target, active_assignments)
        except DomainError as exc:
            raise from_domain_error(exc) from exc


class AuthTokenVerifierService:
    """アクセストークン検証と最新ユーザー状態・最新ロール確認を行うサービス。"""

    def __init__(
        self,
        *,
        jwt_issuer: JwtTokenIssuer,
        read_gateway: AuthUserReadGateway,
        clock: Clock,
    ) -> None:
        self._jwt_issuer = jwt_issuer
        self._read_gateway = read_gateway
        self._clock = clock

    def verify_access_token(self, raw_token: str) -> AuthPrincipal:
        """アクセストークンを検証し、有効な認証主体と最新ロール一覧を返す。"""
        if not raw_token.strip():
            raise ApplicationAuthenticationError(
                "認証が必要です。",
                code="UNAUTHORIZED",
            )
        now_dt = self._clock.now()
        claims = self._jwt_issuer.verify_token(
            raw_token,
            expected_type=TokenType.ACCESS,
            now=now_dt,
        )
        user = self._read_gateway.get_by_id(claims.subject)
        if user is None:
            raise ApplicationAuthenticationError(
                "認証情報が無効です。再度ログインしてください。",
                code="AUTH_TOKEN_INVALID",
            )
        try:
            user.ensure_can_authenticate(AwareDatetime(now_dt))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

        if claims.token_version != user.token_version:
            raise ApplicationAuthenticationError(
                "認証情報が無効化されました。再度ログインしてください。",
                code="AUTH_TOKEN_INVALID",
            )

        if (
            user.affiliation.scope_type == AffiliationType.TENANT
            and user.affiliation.tenant_id is not None
            and not self._read_gateway.is_tenant_active(user.affiliation.tenant_id.value)
        ):
            raise ApplicationAuthenticationError(
                "所属法人が利用可能ではありません。再度ログインしてください。",
                code="AUTH_TOKEN_INVALID",
            )

        assignments = self._read_gateway.list_active_roles_for_user(user.id.value, now_dt)
        return to_auth_principal(user, assignments)
