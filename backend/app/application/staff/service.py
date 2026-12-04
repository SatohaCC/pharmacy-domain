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
from app.application.staff.contracts import RegisterStaffInput, StaffProfileInput, StaffView
from app.application.staff.ports import StaffUnitOfWork, StaffUnitOfWorkFactory
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.exceptions import DuplicateUserLoginIdError
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail, UserLoginId
from app.domain.auth.value_objects import AuthScope, RoleName, UserStatus
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart


def _view(staff: Staff) -> StaffView:
    return StaffView(
        staff.id.value,
        staff.user_id.value,
        staff.family_name.value,
        staff.given_name.value,
        staff.contact.value if staff.contact else None,
        staff.active,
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
        or actor.status != UserStatus.ACTIVE
        or actor.affiliation != AuthScope.tenant(TenantId.parse(tenant_id))
        or not any(
            role.role == RoleName.TENANT_ADMIN and role.scope == actor.affiliation
            for role in uow.role_assignments.list_active_for_user(actor.id, now)
        )
    ):
        raise ApplicationAuthorizationError("所属法人の管理者権限が必要です。")
    return actor


def _require_vendor(uow: StaffUnitOfWork, actor_id: str, now: AwareDatetime) -> User:
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    if (
        actor is None
        or actor.status != UserStatus.ACTIVE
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
                _require_admin(uow, actor_id, tenant_id, AwareDatetime(self._clock.now()))
                return tuple(map(_view, uow.staff.list_for(CorporationId.parse(tenant_id))))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_vendor_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]:
        """ベンダーが選択した法人のスタッフを取得する。"""
        try:
            with self._uow() as uow:
                _require_vendor(uow, actor_id, AwareDatetime(self._clock.now()))
                return tuple(map(_view, uow.staff.list_for(CorporationId.parse(tenant_id))))
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def register(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView:
        """スタッフと有効なアカウントをまとめて発行する。"""
        return self._register(actor_id, tenant_id, data, source="tenant")

    def register_vendor_staff(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView:
        """ベンダーが一般の法人ユーザーを発行する。"""
        if data.role not in ("pharmacist", "clerk"):
            raise ApplicationValidationError("薬剤師または事務を指定してください。")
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
                user = User.create_tenant_user(
                    actor_id=actor.id,
                    user_id=UserId(self._ids.new_id()),
                    tenant_id=parsed_tenant_id,
                    login_id=login_id,
                    email=email,
                    display_name=display_name,
                    password_hash=password_hash,
                    now=now,
                )
                staff = Staff(
                    StaffId(self._ids.new_id()),
                    corporation_id,
                    user.id,
                    family,
                    given,
                    contact,
                )
                assignment = RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId(self._ids.new_id()),
                    user=user,
                    role=RoleName.TENANT_ADMIN if source == "bootstrap" else RoleName(data.role),
                    scope=user.affiliation,
                    valid_from=now,
                    valid_to=None,
                    granted_at=now,
                    granted_by=actor.id,
                )
                uow.users.add(user)
                uow.staff.add(staff)
                uow.role_assignments.add(assignment)
                uow.commit()
            return _view(staff)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def update(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffProfileInput
    ) -> StaffView:
        """ログイン用ユーザーIDを維持し、人物情報と表示名を更新する。"""
        try:
            family, given, contact = _profile(data)
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                updated = staff.change_profile(family, given, contact)
                user.display_name = _display_name(family, given)
                user.updated_at = now
                uow.users.save(user)
                uow.staff.save(updated)
                uow.commit()
            return _view(updated)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def deactivate(self, actor_id: str, tenant_id: str, staff_id: str) -> StaffView:
        """スタッフを利用停止にし、ログインと既存のセッションを失効させる。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                if actor.id == user.id:
                    raise ApplicationConflictError("自分のスタッフアカウントは利用停止できません。")
                if not staff.active:
                    return _view(staff)
                inactive = staff.deactivate()
                user.disable(now)
                uow.users.save(user)
                uow.role_assignments.revoke_all_for_user(user.id, now)
                uow.refresh_sessions.revoke_all_for_user(user.id, now)
                uow.staff.save(inactive)
                uow.commit()
            return _view(inactive)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
