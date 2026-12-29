"""スタッフとアカウントの管理。"""

from typing import Literal

from app.application.auth.ports import PasswordHasher
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    RegisterStaffInput,
    ResetStaffPasswordInput,
    StaffProfileInput,
    StaffView,
    VendorTenantUserSummary,
)
from app.application.staff.ports import StaffUnitOfWork, StaffUnitOfWorkFactory
from app.application.tenant_access.service import (
    ensure_default_job_titles,
    ensure_not_last_active_corporation_admin,
    require_valid_insurance_pharmacist,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.exceptions import DuplicateUserLoginIdError
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail, UserLoginId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import (
    OperationPermission,
    PermissionAuditLog,
    StoreAdminGrant,
)
from app.domain.tenant_access.identifiers import (
    JobTitleId,
    OperationPermissionId,
    PermissionAuditLogId,
    StoreAdminGrantId,
)
from app.domain.tenant_access.value_objects import (
    AuditAction,
    PermissionTargetScope,
    TenantOperation,
)


def _view(staff: Staff, user: User | None = None) -> StaffView:
    return StaffView(
        staff.id.value,
        staff.user_id.value,
        staff.family_name.value,
        staff.given_name.value,
        staff.contact.value if staff.contact else None,
        staff.active,
        valid_until=user.valid_until if user is not None else None,
    )


def _profile(data: StaffProfileInput) -> tuple[StaffNamePart, StaffNamePart, StaffContact | None]:
    contact = data.contact.strip() if data.contact else ""
    return (
        StaffNamePart.parse(data.family_name),
        StaffNamePart.parse(data.given_name),
        StaffContact(contact) if contact else None,
    )


def _display_name(family: StaffNamePart, given: StaffNamePart) -> UserDisplayName:
    if len(family.value) + len(given.value) > 99:
        raise ApplicationValidationError(
            "名字と名前は合わせて99文字以内で入力してください。",
            details={"field": "given_name"},
        )
    return UserDisplayName(f"{family.value} {given.value}")


def _require_admin(uow: StaffUnitOfWork, actor_id: str, tenant_id: str, now: AwareDatetime) -> User:
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    if (
        actor is None
        or not actor.is_active_at(now)
        or actor.affiliation != AuthScope.tenant(TenantId.parse(tenant_id))
        or not any(
            role.role == RoleName.TENANT_ADMIN and role.scope == actor.affiliation
            for role in uow.role_assignments.list_active_for_user(actor.id, now)
        )
    ):
        raise ApplicationAuthorizationError("所属法人の管理者権限が必要です。")
    return actor


def _require_admin_or_viewer(
    uow: StaffUnitOfWork, actor_id: str, tenant_id: str, now: AwareDatetime
) -> User:
    """所属法人の法人管理者または法人一般者（閲覧専用）であることを検証する。"""
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    if (
        actor is None
        or not actor.is_active_at(now)
        or actor.affiliation != AuthScope.tenant(TenantId.parse(tenant_id))
        or not any(
            role.role in (RoleName.TENANT_ADMIN, RoleName.TENANT_VIEWER)
            and role.scope == actor.affiliation
            for role in uow.role_assignments.list_active_for_user(actor.id, now)
        )
    ):
        raise ApplicationAuthorizationError("所属法人の管理者または閲覧権限が必要です。")
    return actor


def _require_vendor(uow: StaffUnitOfWork, actor_id: str, now: AwareDatetime) -> User:
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    if (
        actor is None
        or not actor.is_active_at(now)
        or actor.affiliation != AuthScope.vendor()
        or not any(
            role.role in (RoleName.VENDOR_ADMIN, RoleName.VENDOR_MEMBER)
            and role.scope == actor.affiliation
            for role in uow.role_assignments.list_active_for_user(actor.id, now)
        )
    ):
        raise ApplicationAuthorizationError("ベンダーユーザー権限が必要です。")
    return actor


def _require_vendor_registration_target(
    uow: StaffUnitOfWork, corporation_id: CorporationId, *, initial: bool
) -> None:
    status = uow.staff.corporation_status(corporation_id)
    if status is None:
        raise ApplicationNotFoundError("対象法人が見つかりません。")
    if status != "active":
        raise ApplicationConflictError("存続中の法人にのみアカウントを発行できます。")
    has_accounts = uow.staff.has_tenant_accounts(corporation_id)
    if initial and has_accounts:
        raise ApplicationConflictError("この法人にはすでにアカウントが登録されています。")
    if not initial and not has_accounts:
        raise ApplicationConflictError("先に初回法人管理者を発行してください。")


def _require_staff(uow: StaffUnitOfWork, tenant_id: str, staff_id: str) -> tuple[Staff, User]:
    staff = uow.staff.get(CorporationId.parse(tenant_id), StaffId.parse(staff_id))
    if staff is None:
        raise ApplicationNotFoundError("スタッフが見つかりません。")
    user = uow.users.get_by_id(staff.user_id)
    if user is None or user.affiliation != AuthScope.tenant(TenantId.parse(tenant_id)):
        raise ApplicationNotFoundError("スタッフが見つかりません。")
    return staff, user


class StaffService:
    """法人管理者が自法人のスタッフと認証アカウントを操作する。"""

    def __init__(
        self, uow: StaffUnitOfWorkFactory, clock: Clock, ids: IdGenerator, hasher: PasswordHasher
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._hasher = hasher

    def list_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]:
        """法人内のスタッフを取得する。"""
        try:
            with self._uow() as uow:
                _require_admin_or_viewer(uow, actor_id, tenant_id, AwareDatetime(self._clock.now()))
                items = uow.staff.list_for(CorporationId.parse(tenant_id))
                users = uow.users.list_by_ids([item.user_id for item in items])
                return tuple(_view(item, users.get(item.user_id)) for item in items)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_vendor_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]:
        """ベンダーが選択した法人のスタッフを取得する。"""
        try:
            with self._uow() as uow:
                _require_vendor(uow, actor_id, AwareDatetime(self._clock.now()))
                items = uow.staff.list_for(CorporationId.parse(tenant_id))
                users = uow.users.list_by_ids([item.user_id for item in items])
                return tuple(_view(item, users.get(item.user_id)) for item in items)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def search_vendor_tenant_users(
        self,
        actor_id: str,
        *,
        q: str | None = None,
        corporation_id: str | None = None,
        store_id: str | None = None,
    ) -> tuple[VendorTenantUserSummary, ...]:
        """ベンダー向けに法人ユーザーを横断検索する。"""
        try:
            now = AwareDatetime(self._clock.now())
            as_of_day = now.value.astimezone(JAPAN_TIME).date()
            with self._uow() as uow:
                _require_vendor(uow, actor_id, now)
                return uow.staff.search_vendor_tenant_users(
                    as_of_day=as_of_day,
                    q=q,
                    corporation_id=corporation_id,
                    store_id=store_id,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def register(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView:
        """スタッフと有効なアカウントをまとめて発行する。"""
        return self._register(actor_id, tenant_id, data, source="tenant")

    def register_vendor_staff(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView:
        """ベンダーが一般の法人ユーザー（管理者ロールなし・操作権限なし）を発行する。"""
        if (
            data.admin_role != "none"
            or data.job_title_id is not None
            or data.managed_store_ids
            or data.initial_permissions
        ):
            raise ApplicationValidationError("ベンダーからは法人一般ユーザーのみ発行できます。")
        return self._register(actor_id, tenant_id, data, source="vendor")

    def bootstrap_admin(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView:
        """ベンダーユーザーが対象法人の初回管理者を発行する。"""
        return self._register(actor_id, tenant_id, data, source="bootstrap")

    def _register(
        self,
        actor_id: str,
        tenant_id: str,
        data: RegisterStaffInput,
        *,
        source: Literal["tenant", "vendor", "bootstrap"],
    ) -> StaffView:
        try:
            family, given, contact = _profile(data.profile)
            login_id = UserLoginId.parse(data.login_id)
            email = UserEmail.parse(data.email) if data.email and data.email.strip() else None
            display_name = _display_name(family, given)
            password_hash = self._hasher.hash(PlainPassword.parse(data.password))
            corporation_id = CorporationId.parse(tenant_id)
            parsed_tenant_id = TenantId.parse(tenant_id)
            parsed_job_title_id = JobTitleId.parse(data.job_title_id) if data.job_title_id else None
            managed_store_ids = tuple(
                StoreId.parse(sid) for sid in dict.fromkeys(data.managed_store_ids)
            )
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now())
                if source == "tenant":
                    actor = _require_admin(uow, actor_id, tenant_id, now)
                else:
                    actor = _require_vendor(uow, actor_id, now)
                    _require_vendor_registration_target(
                        uow, corporation_id, initial=source == "bootstrap"
                    )
                if uow.users.get_by_login_id_in_tenant(login_id, parsed_tenant_id) is not None:
                    raise DuplicateUserLoginIdError(
                        "このユーザーIDはすでに登録されています。",
                        code="DUPLICATE_USER_LOGIN_ID",
                        details={"field": "login_id"},
                    )
                ensure_default_job_titles(uow, tenant_id=parsed_tenant_id, ids=self._ids, now=now)
                if parsed_job_title_id is not None and (
                    uow.tenant_access.get_job_title(parsed_tenant_id, parsed_job_title_id) is None
                ):
                    raise ApplicationNotFoundError("指定された職種が見つかりません。")
                for sid in managed_store_ids:
                    if not uow.tenant_access.store_belongs_to_tenant(parsed_tenant_id, sid):
                        raise ApplicationNotFoundError("指定された店舗が見つかりません。")
                if (
                    source == "tenant"
                    and data.admin_role == "corporation_viewer"
                    and (
                        managed_store_ids
                        or any(
                            spec.operation == TenantOperation.STORE_SETTINGS_MANAGE.value
                            for spec in data.initial_permissions
                        )
                    )
                ):
                    raise ApplicationValidationError(
                        "法人一般者（閲覧専用）には店舗管理者権限・店舗設定変更権限を付与できません。",
                        code="INVALID_PERMISSION_TARGET",
                    )

                user = User.create_tenant_user(
                    actor_id=actor.id,
                    user_id=UserId(self._ids.new_id()),
                    tenant_id=parsed_tenant_id,
                    login_id=login_id,
                    email=email,
                    display_name=display_name,
                    password_hash=password_hash,
                    now=now,
                    valid_until=data.profile.valid_until,
                    must_change_password=True,
                )
                staff = Staff(
                    StaffId(self._ids.new_id()),
                    corporation_id,
                    user.id,
                    family,
                    given,
                    contact,
                )
                uow.users.add(user)
                uow.staff.add(staff)

                if source == "bootstrap" or (
                    source == "tenant" and data.admin_role == "corporation_admin"
                ):
                    assignment = RoleAssignment.grant_to_user(
                        assignment_id=RoleAssignmentId(self._ids.new_id()),
                        user=user,
                        role=RoleName.TENANT_ADMIN,
                        scope=user.affiliation,
                        valid_from=now,
                        valid_to=None,
                        granted_at=now,
                        granted_by=actor.id,
                    )
                    uow.role_assignments.add(assignment)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.GRANT,
                            permission="corporation_admin",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="bootstrap_admin"
                            if source == "bootstrap"
                            else "staff_registration",
                            occurred_at=now,
                        )
                    )
                elif source == "tenant" and data.admin_role == "corporation_viewer":
                    assignment = RoleAssignment.grant_to_user(
                        assignment_id=RoleAssignmentId(self._ids.new_id()),
                        user=user,
                        role=RoleName.TENANT_VIEWER,
                        scope=user.affiliation,
                        valid_from=now,
                        valid_to=None,
                        granted_at=now,
                        granted_by=actor.id,
                    )
                    uow.role_assignments.add(assignment)
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.GRANT,
                            permission="corporation_viewer",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="staff_registration",
                            occurred_at=now,
                        )
                    )

                if source == "tenant":
                    if parsed_job_title_id is not None:
                        uow.tenant_access.set_account_job_title(
                            parsed_tenant_id, user.id, parsed_job_title_id, actor.id, now
                        )
                    managed_store_set = set(managed_store_ids)
                    for sid in managed_store_ids:
                        grant = StoreAdminGrant(
                            id=StoreAdminGrantId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            user_id=user.id,
                            store_id=sid,
                            granted_by=actor.id,
                            granted_at=now,
                        )
                        uow.tenant_access.add_store_admin(grant)
                        uow.tenant_access.add_audit_log(
                            PermissionAuditLog(
                                id=PermissionAuditLogId(self._ids.new_id()),
                                tenant_id=parsed_tenant_id,
                                actor_user_id=actor.id,
                                target_user_id=user.id,
                                action=AuditAction.GRANT,
                                permission="store_admin",
                                target_scope=PermissionTargetScope.STORE,
                                store_id=sid,
                                reason="staff_registration",
                                occurred_at=now,
                            )
                        )
                    seen_perm_keys: set[tuple[TenantOperation, str | None]] = set()
                    for spec in data.initial_permissions:
                        op = TenantOperation(spec.operation)
                        target_scope = PermissionTargetScope(spec.target_scope)
                        perm_store = StoreId.parse(spec.store_id) if spec.store_id else None
                        if perm_store is not None and not uow.tenant_access.store_belongs_to_tenant(
                            parsed_tenant_id, perm_store
                        ):
                            raise ApplicationNotFoundError("指定された店舗が見つかりません。")
                        if op == TenantOperation.STORE_SETTINGS_MANAGE and (
                            perm_store is None or perm_store not in managed_store_set
                        ):
                            raise ApplicationValidationError(
                                "店舗設定変更権限は対象店舗の店舗管理者にのみ付与できます。",
                                code="INVALID_PERMISSION_TARGET",
                            )
                        if op == TenantOperation.MEDICATION_HISTORY_CONFIRM:
                            require_valid_insurance_pharmacist(
                                uow,
                                parsed_tenant_id,
                                user.id,
                                now,
                                check_date=spec.valid_from,
                            )
                        key = (op, perm_store.value if perm_store else None)
                        if key in seen_perm_keys:
                            continue
                        seen_perm_keys.add(key)
                        perm = OperationPermission(
                            id=OperationPermissionId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            user_id=user.id,
                            operation=op,
                            target_scope=target_scope,
                            store_id=perm_store,
                            conditions=dict(spec.conditions) if spec.conditions else {},
                            valid_from=spec.valid_from,
                            valid_to=spec.valid_to,
                            granted_by=actor.id,
                            granted_at=now,
                        )
                        uow.tenant_access.add_permission(perm)
                        uow.tenant_access.add_audit_log(
                            PermissionAuditLog(
                                id=PermissionAuditLogId(self._ids.new_id()),
                                tenant_id=parsed_tenant_id,
                                actor_user_id=actor.id,
                                target_user_id=user.id,
                                action=AuditAction.GRANT,
                                permission=op.value,
                                target_scope=target_scope,
                                store_id=perm_store,
                                conditions=perm.conditions,
                                reason="staff_registration",
                                occurred_at=now,
                            )
                        )
                uow.commit()
            return _view(staff, user)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def update(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffProfileInput
    ) -> StaffView:
        """ログイン用ユーザーIDを維持し、人物情報・表示名・利用終了日を更新する。"""
        try:
            family, given, contact = _profile(data)
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                was_expired = user.is_expired_at(now)
                if data.update_valid_until and user.would_be_expired_with(data.valid_until, now):
                    if actor.id == user.id:
                        raise ApplicationConflictError(
                            "自分のアカウントに過去の利用終了日は設定できません。",
                            code="LAST_CORPORATION_ADMIN_PROTECTED",
                        )
                    target_roles = uow.role_assignments.list_active_for_user(user.id, now)
                    if any(
                        role.role == RoleName.TENANT_ADMIN and role.scope == user.affiliation
                        for role in target_roles
                    ):
                        ensure_not_last_active_corporation_admin(
                            uow,
                            TenantId.parse(tenant_id),
                            user.id,
                            now,
                            message="最後の有効な法人管理者を期限切れにすることはできません。",
                        )
                updated = staff.change_profile(family, given, contact)
                user.display_name = _display_name(family, given)
                user.updated_at = now
                if data.update_valid_until:
                    user.set_valid_until(data.valid_until, now)
                    if was_expired or user.is_expired_at(now):
                        uow.refresh_sessions.revoke_all_for_user(user.id, now)
                uow.users.save(user)
                uow.staff.save(updated)
                uow.commit()
            return _view(updated, user)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def deactivate(self, actor_id: str, tenant_id: str, staff_id: str) -> StaffView:
        """スタッフを利用停止にし、ログインと既存のセッションを失効させる。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                parsed_tenant_id = TenantId.parse(tenant_id)
                active_roles = uow.role_assignments.list_active_for_user(user.id, now)
                has_corp_admin = any(
                    role.role == RoleName.TENANT_ADMIN and role.scope == user.affiliation
                    for role in active_roles
                )
                has_corp_viewer = any(
                    role.role == RoleName.TENANT_VIEWER and role.scope == user.affiliation
                    for role in active_roles
                )
                if has_corp_admin and staff.active:
                    ensure_not_last_active_corporation_admin(
                        uow,
                        parsed_tenant_id,
                        user.id,
                        now,
                        message="最後の有効な法人管理者は利用停止できません。",
                    )
                if actor.id == user.id:
                    raise ApplicationConflictError("自分のスタッフアカウントは利用停止できません。")
                if not staff.active:
                    return _view(staff, user)
                inactive = staff.deactivate()
                user.disable(now)
                uow.users.save(user)
                if has_corp_admin:
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.REVOKE,
                            permission="corporation_admin",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="staff_deactivation",
                            occurred_at=now,
                        )
                    )
                if has_corp_viewer:
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.REVOKE,
                            permission="corporation_viewer",
                            target_scope=PermissionTargetScope.CORPORATION,
                            store_id=None,
                            reason="staff_deactivation",
                            occurred_at=now,
                        )
                    )
                uow.role_assignments.revoke_all_for_user(user.id, now)
                for revoked_grant in uow.tenant_access.revoke_all_store_admins_for_user(
                    parsed_tenant_id, user.id, actor.id, now
                ):
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.REVOKE,
                            permission="store_admin",
                            target_scope=PermissionTargetScope.STORE,
                            store_id=revoked_grant.store_id,
                            reason="staff_deactivation",
                            occurred_at=now,
                        )
                    )
                for revoked_perm in uow.tenant_access.revoke_all_permissions_for_user(
                    parsed_tenant_id, user.id, actor.id, now
                ):
                    uow.tenant_access.add_audit_log(
                        PermissionAuditLog(
                            id=PermissionAuditLogId(self._ids.new_id()),
                            tenant_id=parsed_tenant_id,
                            actor_user_id=actor.id,
                            target_user_id=user.id,
                            action=AuditAction.REVOKE,
                            permission=revoked_perm.operation.value,
                            target_scope=revoked_perm.target_scope,
                            store_id=revoked_perm.store_id,
                            conditions=revoked_perm.conditions,
                            reason="staff_deactivation",
                            occurred_at=now,
                        )
                    )
                uow.refresh_sessions.revoke_all_for_user(user.id, now)
                today = now.value.astimezone(JAPAN_TIME).date()
                for post in uow.statutory_posts.list_active_for_staff(parsed_tenant_id, staff.id):
                    uow.statutory_posts.save(post.end(actor_id=actor.id, at=now, end_date=today))
                uow.staff.save(inactive)
                uow.commit()
            return _view(inactive, user)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def reset_password(
        self, actor_id: str, tenant_id: str, staff_id: str, data: ResetStaffPasswordInput
    ) -> StaffView:
        """管理者権限で対象スタッフの仮パスワードを再設定し、既存セッションを失効させる。"""
        try:
            password_hash = self._hasher.hash(PlainPassword.parse(data.password))
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                if actor.id == user.id:
                    raise ApplicationConflictError(
                        "自分のパスワードはパスワード変更画面から変更してください。"
                    )
                if not staff.active:
                    raise ApplicationConflictError(
                        "利用停止中のスタッフのパスワードは再設定できません。"
                    )
                user.reset_password(password_hash, now)
                uow.users.save(user)
                uow.refresh_sessions.revoke_all_for_user(user.id, now)
                uow.commit()
            return _view(staff, user)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
