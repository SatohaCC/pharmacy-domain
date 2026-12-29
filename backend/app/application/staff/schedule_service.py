"""4層権限モデルに基づく店舗営業時間の参照・改訂サービス。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Protocol, Self

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.foundation.ports import Clock
from app.application.staff.ports import StaffRelationsUnitOfWork
from app.application.store.contracts import (
    StoreOperationRevisionInfo,
    StoreScheduleData,
)
from app.application.store.mappers import next_recorded_at, store_audit_metadata
from app.application.store.operation_mappers import to_revision_info
from app.application.store.operation_ports import AuditedStoreOperation, StoreOperationRepository
from app.application.tenant_access.ports import TenantAccessRepository
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange, JAPAN_TIME
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.value_objects import (
    StoreAccessMode,
    TenantOperation,
    evaluate_store_access_mode,
)


class StaffScheduleRepository(StoreOperationRepository, Protocol):
    """店舗営業時間改訂を永続化する自コンテキストの Port。

    store Domain 型（営業時間の値オブジェクト・改訂）との変換は
    Infrastructure 側の実装が担い、本 Port の入出力は公開契約型に限る。
    """

    def get_schedule(self, store_id: StoreId, day: date) -> StoreScheduleData | None:
        """基準日時点で有効な営業時間を公開契約型で返す。未登録なら None。"""
        ...

    def add_schedule(
        self,
        store_id: StoreId,
        effective: date,
        recorded_at: AwareDatetime,
        data: StoreScheduleData,
        audit: AuditMetadata,
    ) -> AuditedStoreOperation:
        """営業時間の改訂を追記し、記録した改訂と監査メタデータを返す。"""
        ...


class StaffScheduleUnitOfWork(StaffRelationsUnitOfWork, Protocol):
    """認証・店舗所属・4層権限・営業時間を同じトランザクションで扱う。"""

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
    """4層権限モデル（法人管理者・法人一般者・店舗設定変更権限）で営業時間を操作する。"""

    def __init__(self, uow: StaffScheduleUnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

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
                if not period.contains(effective):
                    raise ApplicationAuthorizationError("店舗の営業時間更新権限が必要です。")

                parsed_tenant_id = TenantId.parse(tenant_id)
                scope = AuthScope.tenant(parsed_tenant_id)
                actor = uow.users.get_by_id(UserId.parse(actor_id))
                if actor is None or actor.affiliation != scope or not actor.is_active_at(now):
                    raise ApplicationAuthorizationError("有効な店舗スタッフの権限が必要です。")

                staff = uow.staff.get_by_user(CorporationId.parse(tenant_id), actor.id)
                if staff is not None and not staff.active:
                    raise ApplicationAuthorizationError("有効な店舗スタッフの権限が必要です。")

                roles = {
                    assignment.role
                    for assignment in uow.role_assignments.list_active_for_user(actor.id, now)
                    if assignment.scope == scope
                }
                is_corp_admin = RoleName.TENANT_ADMIN in roles
                is_corp_viewer = RoleName.TENANT_VIEWER in roles

                store_admin = uow.tenant_access.get_active_store_admin(
                    parsed_tenant_id, actor.id, store
                )
                settings_perm = uow.tenant_access.get_active_permission(
                    parsed_tenant_id,
                    actor.id,
                    TenantOperation.STORE_SETTINGS_MANAGE,
                    store,
                )
                # 店舗が他法人へ譲渡・再取得された場合は旧所属期間中の権限を失効扱いにする。
                has_store_settings = (
                    store_admin is not None
                    and settings_perm is not None
                    and settings_perm.is_active_at(now)
                    and settings_perm.granted_at.value >= owner_recorded.value
                )

                if require_write:
                    if not (is_corp_admin or has_store_settings):
                        raise ApplicationAuthorizationError("店舗の営業時間更新権限が必要です。")
                elif not (is_corp_admin or is_corp_viewer or has_store_settings):
                    raise ApplicationAuthorizationError("店舗の営業時間参照権限が必要です。")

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
            return uow.schedule.get_schedule(store, effective)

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
            operation = uow.schedule.add_schedule(
                store,
                effective,
                next_recorded_at(now, previous),
                data,
                store_audit_metadata(evidence, actor_id),
            )
            uow.commit()
            return to_revision_info(operation)
