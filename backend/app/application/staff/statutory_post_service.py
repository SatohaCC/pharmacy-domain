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
from app.application.staff.ports import StaffUnitOfWork, StaffUnitOfWorkFactory
from app.application.staff.service import _require_admin, _require_staff
from app.application.tenant_access.service import _resolve_actor
from app.domain.auth.identifiers import TenantId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import Staff
from app.domain.staff.statutory_posts import (
    StatutoryPostAssignment,
    StatutoryPostScope,
    StatutoryPostType,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME
from app.domain.tenant_access.value_objects import AdminTier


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


def _require_reader(
    uow: StaffUnitOfWork, actor_id: str, tenant_id: str, now: AwareDatetime
) -> TenantId:
    parsed_tenant = TenantId.parse(tenant_id)
    store_names = uow.tenant_access.list_tenant_store_names(parsed_tenant)
    ctx = _resolve_actor(uow, actor_id, tenant_id, now, store_names)
    if ctx.admin_tier == AdminTier.STORE_USER:
        raise ApplicationAuthorizationError(
            "法定・責任者ポストの参照には管理者または閲覧権限が必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    return parsed_tenant


class StatutoryPostService:
    """法人・店舗単位の法定・責任者ポストの任命・交代・照会を管理する。"""

    def __init__(self, uow: StaffUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def list_posts(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignmentView, ...]:
        """自法人の法定・責任者ポスト就任一覧を返す。"""
        try:
            now = AwareDatetime(self._clock.now())
            parsed_type = StatutoryPostType(post_type) if post_type is not None else None
            with self._uow() as uow:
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

    def get_security_officer(
        self, actor_id: str, tenant_id: str
    ) -> StatutoryPostAssignmentView | None:
        """現在の情報セキュリティ責任者（未設定時は None）を返す。"""
        try:
            now = AwareDatetime(self._clock.now())
            with self._uow() as uow:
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

    def assign_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
    ) -> StatutoryPostAssignmentView:
        """法人管理者が法定・責任者ポストを設定または交代する。"""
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

    def clear_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None = None,
    ) -> None:
        """法人管理者が法定・責任者ポストの就任を解除（未設定化）する。"""
        try:
            now = AwareDatetime(self._clock.now())
            today = now.value.astimezone(JAPAN_TIME).date()
            parsed_type = StatutoryPostType(post_type)
            scope_type = parsed_type.allowed_scope()
            parsed_store_id = StoreId.parse(store_id) if store_id else None
            with self._uow() as uow:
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
