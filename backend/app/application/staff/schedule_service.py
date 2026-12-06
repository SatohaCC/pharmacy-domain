"""店舗の営業時間更新権限と、その権限による営業時間の登録。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Protocol, Self

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.ports import StaffRelationsUnitOfWork
from app.application.staff.service import _require_admin, _require_staff
from app.application.store.contracts import (
    StoreOperationRevisionInfo,
    StoreScheduleData,
)
from app.application.store.mappers import next_recorded_at, store_audit_metadata
from app.application.store.operation_mappers import (
    to_domain_operation,
    to_revision_info,
    to_schedule_data,
)
from app.application.store.operation_ports import AuditedStoreOperation, StoreOperationRepository
from app.application.tenant_access.ports import TenantAccessRepository
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, UserStatus
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId
from app.domain.store.history import StoreOperationRevision
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME, StoreSchedule
from app.domain.tenant_access.value_objects import StoreAccessMode, evaluate_store_access_mode


class StaffScheduleRepository(StoreOperationRepository, Protocol):
    """権限と営業時間改訂を永続化する。"""

    def active_grant(self, staff_id: StaffId, store_id: StoreId, start: date) -> str | None: ...
    def grant(
        self,
        grant_id: str,
        staff_id: StaffId,
        store_id: StoreId,
        start: date,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None: ...
    def revoke(self, grant_id: str, actor_id: UserId, at: AwareDatetime) -> None: ...
    def get_effective(self, store_id: StoreId, day: date) -> tuple[AuditedStoreOperation, ...]: ...


class StaffScheduleUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """認証・店舗所属・営業時間を同じトランザクションで扱う。"""

    @property
    def schedule(self) -> StaffScheduleRepository: ...

    @property
    def tenant_access(self) -> TenantAccessRepository: ...

    def __enter__(self) -> Self: ...


class StaffScheduleUnitOfWorkFactory(Protocol):
    """営業時間の Unit of Work を生成する。"""

    def __call__(self) -> StaffScheduleUnitOfWork: ...


def _store_mode_for_schedule(uow: StaffScheduleUnitOfWork, store: StoreId) -> StoreAccessMode:
    record = uow.tenant_access.get_store_access_record(store)
    if record is None:
        raise ApplicationAuthorizationError(
            "指定された店舗にアクセスする権限がありません。",
            code="STORE_ACCESS_DENIED",
        )
    return evaluate_store_access_mode(
        record.business_status,
        closed_view_option_enabled=record.closed_store_view_enabled,
        system_input_status=record.system_input_status,
    )


def _require_store_mode_allowed(
    uow: StaffScheduleUnitOfWork, store: StoreId, *, require_write: bool
) -> None:
    mode = _store_mode_for_schedule(uow, store)
    if mode == StoreAccessMode.DENIED:
        raise ApplicationAuthorizationError(
            "指定された店舗にアクセスする権限がありません。",
            code="STORE_ACCESS_DENIED",
        )
    if require_write and mode != StoreAccessMode.FULL:
        raise ApplicationAuthorizationError(
            "読み取り専用モードの店舗では編集操作を行えません。",
            code="STORE_READ_ONLY",
        )


def _ownership(
    uow: StaffScheduleUnitOfWork, store: StoreId, tenant_id: str, today: date
) -> tuple[EffectiveDateRange, AwareDatetime]:
    for period, recorded_at in uow.relations.ownership_periods(
        store, CorporationId.parse(tenant_id), None
    ):
        if period.contains(today):
            return period, recorded_at
    raise ApplicationAuthorizationError("現在の所属法人の店舗だけが対象です。")


class StaffScheduleService:
    """店舗ごとの明示的な権限で営業時間だけを操作する。"""

    def __init__(self, uow: StaffScheduleUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def set_access(
        self, actor_id: str, tenant_id: str, staff_id: str, store_id: str, *, enabled: bool
    ) -> None:
        """現在の店舗所属期間に対して権限を付与または取り消す。"""
        try:
            with self._uow() as uow:
                store = StoreId.parse(store_id)
                # 店舗所属の読み取りで、譲渡の書き込みと同じロックを取得する。
                now = AwareDatetime(self._clock.now())
                actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, user = _require_staff(uow, tenant_id, staff_id)
                today = now.value.astimezone(JAPAN_TIME).date()
                period, _ = _ownership(uow, store, tenant_id, today)
                if enabled:
                    _require_store_mode_allowed(uow, store, require_write=True)
                if enabled and (not staff.active or user.status != UserStatus.ACTIVE):
                    raise ApplicationAuthorizationError("有効なスタッフに権限を付与してください。")
                grant_id = uow.schedule.active_grant(staff.id, store, period.valid_from)
                if enabled and grant_id is None:
                    uow.schedule.grant(
                        self._ids.new_id(), staff.id, store, period.valid_from, actor.id, now
                    )
                if not enabled and grant_id is not None:
                    uow.schedule.revoke(grant_id, actor.id, now)
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        day: date | None,
        *,
        require_write: bool,
    ) -> Iterator[tuple[StaffScheduleUnitOfWork, StoreId, date, AwareDatetime, AwareDatetime]]:
        try:
            with self._uow() as uow:
                store = StoreId.parse(store_id)
                now = AwareDatetime(self._clock.now())
                today = now.value.astimezone(JAPAN_TIME).date()
                period, owner_recorded = _ownership(uow, store, tenant_id, today)
                # ロック待ちが日付変更をまたいだ場合は効力日を再評価する。
                now = AwareDatetime(self._clock.now())
                if today != now.value.astimezone(JAPAN_TIME).date():
                    today = now.value.astimezone(JAPAN_TIME).date()
                    period, owner_recorded = _ownership(uow, store, tenant_id, today)
                _require_store_mode_allowed(uow, store, require_write=require_write)
                effective = day if day is not None else today
                actor = uow.users.get_by_id(UserId.parse(actor_id))
                scope = AuthScope.tenant(TenantId.parse(tenant_id))
                if actor is None or actor.affiliation != scope or not actor.is_active_at(now):
                    raise ApplicationAuthorizationError("有効な店舗スタッフの権限が必要です。")
                staff = uow.staff.get_by_user(CorporationId.parse(tenant_id), actor.id)
                if (
                    not period.contains(effective)
                    or staff is None
                    or not staff.active
                    or uow.schedule.active_grant(staff.id, store, period.valid_from) is None
                ):
                    raise ApplicationAuthorizationError("店舗の営業時間更新権限が必要です。")
                yield uow, store, effective, now, owner_recorded
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def get(
        self, actor_id: str, tenant_id: str, store_id: str, day: date | None
    ) -> StoreScheduleData | None:
        """権限のある店舗の営業時間を返す。"""
        with self._authorized(actor_id, tenant_id, store_id, day, require_write=False) as (
            uow,
            store,
            effective,
            _,
            _,
        ):
            for operation in uow.schedule.get_effective(store, effective):
                if isinstance(operation[0].data, StoreSchedule):
                    return to_schedule_data(operation[0].data)
            return None

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        day: date | None,
        evidence: str | None,
        data: StoreScheduleData,
    ) -> StoreOperationRevisionInfo:
        """権限と効力日を検証して営業時間の改訂を追記する。"""
        with self._authorized(actor_id, tenant_id, store_id, day, require_write=True) as (
            uow,
            store,
            effective,
            now,
            owner_recorded,
        ):
            previous = uow.schedule.latest_recorded_at(store) or owner_recorded
            revision = StoreOperationRevision(
                effective, next_recorded_at(now, previous), to_domain_operation(data)
            )
            operation = revision, store_audit_metadata(evidence, actor_id)
            uow.schedule.add(store, operation)
            uow.commit()
            return to_revision_info(operation)
