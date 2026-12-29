"""汎用の法定・責任者ポスト（情報セキュリティ責任者等）管理サービス。"""

from typing import cast

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    AssignStatutoryPostInput,
    StatutoryPostAssignmentView,
    StatutoryPostScopeLiteral,
    StatutoryPostTypeLiteral,
)
from app.application.staff.ports import (
    StaffAuthUser,
    StaffRole,
    StaffUnitOfWork,
    StaffUnitOfWorkFactory,
    is_tenant_scope,
)
from app.application.staff.service import _require_admin, _require_staff, _require_vendor
from app.application.tenant_access.contracts import AdminTierLiteral
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.staff.entities import Staff, StatutoryPostAssignment
from app.domain.staff.value_objects import (
    StatutoryPostScope,
    StatutoryPostType,
)
from app.domain.store.identifiers import StoreId


def _to_view(
    assignment: StatutoryPostAssignment,
    staff_map: dict[str, Staff],
) -> StatutoryPostAssignmentView:
    staff = staff_map.get(assignment.staff_id.value)
    return StatutoryPostAssignmentView(
        id=assignment.id,
        post_type=cast(StatutoryPostTypeLiteral, assignment.post_type.value),
        scope_type=cast(StatutoryPostScopeLiteral, assignment.scope_type.value),
        store_id=assignment.store_id.value if assignment.store_id is not None else None,
        staff_id=assignment.staff_id.value,
        user_id=assignment.user_id.value,
        family_name=staff.family_name.value if staff is not None else None,
        given_name=staff.given_name.value if staff is not None else None,
        valid_from=assignment.valid_from,
        valid_to=assignment.valid_to,
        appointed_by=assignment.appointed_by.value,
        appointed_at=assignment.appointed_at.value,
        ended_by=assignment.ended_by.value if assignment.ended_by is not None else None,
        ended_at=assignment.ended_at.value if assignment.ended_at is not None else None,
        active=assignment.is_active(),
    )


def _resolve_admin_tier(
    uow: StaffUnitOfWork, actor_id: str, tenant_id: str, now: AwareDatetime
) -> AdminTierLiteral:
    """法人主体を解決し管理者区分を返す（tenant_access の主体解決と同一判定）。"""
    parsed_tenant = TenantId.parse(tenant_id)
    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
    actor = uow.users.get_by_id(UserId.parse(actor_id))
    if (
        actor is None
        or not actor.is_active_at(now)
        or not is_tenant_scope(actor.affiliation, parsed_tenant)
    ):
        raise ApplicationAuthorizationError(
            "有効な法人アカウントが必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    active_roles = uow.role_assignments.list_active_for_user(actor.id, now)
    is_corp_admin = any(
        role.role == StaffRole.TENANT_ADMIN and is_tenant_scope(role.scope, parsed_tenant)
        for role in active_roles
    )
    is_corp_viewer = not is_corp_admin and any(
        role.role == StaffRole.TENANT_VIEWER and is_tenant_scope(role.scope, parsed_tenant)
        for role in active_roles
    )
    grants = uow.tenant_access.list_active_store_admins_for_user(parsed_tenant, actor.id)
    managed_store_ids = frozenset(
        grant.store_id.value for grant in grants if grant.store_id.value in store_names
    )
    if is_corp_admin:
        return "corporation_admin"
    if is_corp_viewer:
        return "corporation_viewer"
    if managed_store_ids:
        return "store_admin"
    return "store_user"


def _require_reader(
    uow: StaffUnitOfWork, actor_id: str, tenant_id: str, now: AwareDatetime
) -> TenantId:
    parsed_tenant = TenantId.parse(tenant_id)
    if _resolve_admin_tier(uow, actor_id, tenant_id, now) == "store_user":
        raise ApplicationAuthorizationError(
            "法定・責任者ポストの参照には管理者または閲覧権限が必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    return parsed_tenant


def _require_vendor_target(
    uow: StaffUnitOfWork, actor_id: str, corporation_id: str, now: AwareDatetime
) -> tuple[StaffAuthUser, TenantId]:
    actor = _require_vendor(uow, actor_id, now)
    parsed_tenant = TenantId.parse(corporation_id)
    if uow.staff.corporation_status(CorporationId(parsed_tenant.value)) is None:
        raise ApplicationNotFoundError("対象法人が見つかりません。")
    return actor, parsed_tenant


class StatutoryPostService:
    """法人・店舗単位の法定・責任者ポストの任命・交代・照会を管理する。"""

    def __init__(self, uow: StaffUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def _list_posts(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None,
        include_history: bool,
        as_vendor: bool,
    ) -> tuple[StatutoryPostAssignmentView, ...]:
        try:
            now = AwareDatetime(self._clock.now())
            parsed_type = StatutoryPostType(post_type) if post_type is not None else None
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _require_vendor_target(uow, actor_id, tenant_id, now)
                else:
                    parsed_tenant = _require_reader(uow, actor_id, tenant_id, now)
                records = uow.statutory_posts.list_for_tenant(
                    parsed_tenant,
                    post_type=parsed_type,
                    include_history=include_history,
                )
                staff_map = {
                    s.id.value: s for s in uow.staff.list_for(CorporationId(parsed_tenant.value))
                }
                return tuple(_to_view(item, staff_map) for item in records)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _get_security_officer(
        self, actor_id: str, tenant_id: str, *, as_vendor: bool
    ) -> StatutoryPostAssignmentView | None:
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
                if as_vendor:
                    _, parsed_tenant = _require_vendor_target(uow, actor_id, tenant_id, now)
                else:
                    parsed_tenant = _require_reader(uow, actor_id, tenant_id, now)
                current = uow.statutory_posts.get_active(
                    parsed_tenant,
                    StatutoryPostType.SECURITY_OFFICER,
                    scope_type=StatutoryPostScope.CORPORATION,
                    store_id=None,
                )
                if current is None:
                    return None
                staff = uow.staff.get(CorporationId(parsed_tenant.value), current.staff_id)
                staff_map = {staff.id.value: staff} if staff is not None else {}
                return _to_view(current, staff_map)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _assign_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
        *,
        as_vendor: bool,
    ) -> StatutoryPostAssignmentView:
        try:
            now = AwareDatetime(self._clock.now())
            today = now.value.astimezone(JAPAN_TIME).date()
            parsed_type = StatutoryPostType(post_type)
            scope_type = parsed_type.allowed_scope()
            store_id = StoreId.parse(input_data.store_id) if input_data.store_id else None
            valid_from = input_data.valid_from or today
            if valid_from > today:
                raise ApplicationValidationError(
                    "就任開始日には未来の日付を指定できません。",
                    details={"field": "valid_from"},
                )

            with self._uow() as uow:
                if as_vendor:
                    actor, parsed_tenant = _require_vendor_target(uow, actor_id, tenant_id, now)
                else:
                    actor = _require_admin(uow, actor_id, tenant_id, now)
                    parsed_tenant = TenantId.parse(tenant_id)
                if store_id is not None and not uow.tenant_access.store_belongs_to_tenant(
                    parsed_tenant, store_id
                ):
                    raise ApplicationNotFoundError("対象店舗が見つかりません。")
                staff, user = _require_staff(uow, tenant_id, input_data.staff_id)
                if not staff.active or not user.is_active_at(now):
                    raise ApplicationConflictError(
                        "利用停止中または有効期限切れのスタッフは責任者に設定できません。"
                    )

                existing = uow.statutory_posts.get_active(
                    parsed_tenant,
                    parsed_type,
                    scope_type=scope_type,
                    store_id=store_id,
                )
                if existing is not None:
                    if existing.staff_id == staff.id:
                        return _to_view(existing, {staff.id.value: staff})
                    if valid_from < existing.valid_from:
                        raise ApplicationValidationError(
                            "交代開始日は現在の責任者の就任開始日以降の日付を指定してください。",
                            details={"field": "valid_from"},
                        )
                    closed = existing.end(actor_id=actor.id, at=now, end_date=valid_from)
                    uow.statutory_posts.save(closed)

                assignment = StatutoryPostAssignment(
                    id=self._ids.new_id(),
                    tenant_id=parsed_tenant,
                    post_type=parsed_type,
                    scope_type=scope_type,
                    store_id=store_id,
                    staff_id=staff.id,
                    user_id=user.id,
                    valid_from=valid_from,
                    valid_to=None,
                    appointed_by=actor.id,
                    appointed_at=now,
                )
                uow.statutory_posts.add(assignment)
                uow.commit()
                return _to_view(assignment, {staff.id.value: staff})
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _clear_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None,
        as_vendor: bool,
    ) -> None:
        try:
            now = AwareDatetime(self._clock.now())
            today = now.value.astimezone(JAPAN_TIME).date()
            parsed_type = StatutoryPostType(post_type)
            scope_type = parsed_type.allowed_scope()
            parsed_store_id = StoreId.parse(store_id) if store_id else None
            with self._uow() as uow:
                if as_vendor:
                    actor, parsed_tenant = _require_vendor_target(uow, actor_id, tenant_id, now)
                else:
                    actor = _require_admin(uow, actor_id, tenant_id, now)
                    parsed_tenant = TenantId.parse(tenant_id)
                existing = uow.statutory_posts.get_active(
                    parsed_tenant,
                    parsed_type,
                    scope_type=scope_type,
                    store_id=parsed_store_id,
                )
                if existing is not None:
                    uow.statutory_posts.save(
                        existing.end(actor_id=actor.id, at=now, end_date=today)
                    )
                    uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_posts(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignmentView, ...]:
        """自法人の法定・責任者ポスト就任一覧を返す。"""
        return self._list_posts(
            actor_id,
            tenant_id,
            post_type=post_type,
            include_history=include_history,
            as_vendor=False,
        )

    def get_security_officer(
        self, actor_id: str, tenant_id: str
    ) -> StatutoryPostAssignmentView | None:
        """現在の情報セキュリティ責任者（未設定時は None）を返す。"""
        return self._get_security_officer(actor_id, tenant_id, as_vendor=False)

    def assign_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
    ) -> StatutoryPostAssignmentView:
        """法人管理者が法定・責任者ポストを設定または交代する。"""
        return self._assign_post(actor_id, tenant_id, post_type, input_data, as_vendor=False)

    def clear_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None = None,
    ) -> None:
        """法人管理者が法定・責任者ポストの就任を解除（未設定化）する。"""
        self._clear_post(actor_id, tenant_id, post_type, store_id=store_id, as_vendor=False)

    def list_vendor_posts(
        self,
        actor_id: str,
        corporation_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignmentView, ...]:
        """ベンダー向けに対象法人の法定・責任者ポスト就任一覧を返す。"""
        return self._list_posts(
            actor_id,
            corporation_id,
            post_type=post_type,
            include_history=include_history,
            as_vendor=True,
        )

    def get_vendor_security_officer(
        self, actor_id: str, corporation_id: str
    ) -> StatutoryPostAssignmentView | None:
        """ベンダー向けに対象法人の現在の情報セキュリティ責任者を返す。"""
        return self._get_security_officer(actor_id, corporation_id, as_vendor=True)

    def assign_vendor_post(
        self,
        actor_id: str,
        corporation_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
    ) -> StatutoryPostAssignmentView:
        """ベンダーが対象法人の法定・責任者ポストを設定または交代する。"""
        return self._assign_post(actor_id, corporation_id, post_type, input_data, as_vendor=True)

    def clear_vendor_post(
        self,
        actor_id: str,
        corporation_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None = None,
    ) -> None:
        """ベンダーが対象法人の法定・責任者ポストの就任を解除する。"""
        self._clear_post(actor_id, corporation_id, post_type, store_id=store_id, as_vendor=True)
