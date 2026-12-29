"""4層権限モデルに基づく店舗営業時間の参照・改訂サービス。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, timedelta
from typing import Protocol, Self

from app.application.foundation.audit import AuditMetadata, normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.foundation.ports import Clock
from app.application.staff.ports import StaffRelationsUnitOfWork
from app.application.store.contracts import (
    HolidayRotationData,
    OpeningDayExceptionData,
    OpeningIntervalData,
    StoreOperationRevisionInfo,
    StoreScheduleData,
    WeeklyOpeningHoursData,
)
from app.application.tenant_access.ports import TenantAccessRepository
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    JAPAN_TIME,
    HolidayRotation,
    OpeningDayException,
    OpeningInterval,
    StoreOperationData,
    StoreOperationRevision,
    StoreSchedule,
    WeeklyOpeningHours,
)
from app.domain.tenant_access.value_objects import (
    StoreAccessMode,
    TenantOperation,
    evaluate_store_access_mode,
)

type AuditedStaffScheduleOperation = tuple[
    StoreOperationRevision[StoreOperationData], AuditMetadata
]


class StaffScheduleRepository(Protocol):
    """店舗営業時間改訂を永続化する自コンテキストの Port。"""

    def latest_recorded_at(self, store_id: StoreId) -> AwareDatetime | None: ...

    def add(self, store_id: StoreId, operation: AuditedStaffScheduleOperation) -> None: ...

    def get_effective(
        self, store_id: StoreId, day: date
    ) -> tuple[AuditedStaffScheduleOperation, ...]: ...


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


def _next_recorded_at(clock_time: AwareDatetime, previous: AwareDatetime) -> AwareDatetime:
    """直前の記録日時より必ず後になる記録日時（UTC）を返す。"""
    prev_utc = previous.value.astimezone(UTC)
    actual_utc = clock_time.value.astimezone(UTC)
    return AwareDatetime(
        actual_utc if actual_utc > prev_utc else prev_utc + timedelta(microseconds=1)
    )


def _schedule_audit_metadata(evidence: str | None, recorded_by: str | None) -> AuditMetadata:
    """営業時間改訂用の監査メタデータを正規化して生成する。"""
    return AuditMetadata(
        evidence=normalize_evidence(evidence, max_length=500, allow_multiline=False),
        recorded_by=recorded_by,
    )


def _to_domain_intervals(
    items: tuple[OpeningIntervalData, ...],
) -> tuple[OpeningInterval, ...]:
    return tuple(OpeningInterval(item.start, item.end) for item in items)


def _to_domain_schedule(data: StoreScheduleData) -> StoreOperationData:
    """営業時間の公開契約を検証済みドメインモデルへ変換する。"""
    return StoreSchedule(
        weekly=tuple(
            WeeklyOpeningHours(item.weekday, _to_domain_intervals(item.intervals))
            for item in data.weekly
        ),
        exceptions=tuple(
            OpeningDayException(item.on, item.kind, _to_domain_intervals(item.intervals))
            for item in data.exceptions
        ),
        rotations=tuple(
            HolidayRotation(item.on, _to_domain_intervals(item.intervals))
            for item in data.rotations
        ),
    )


def _to_interval_data(items: tuple[OpeningInterval, ...]) -> tuple[OpeningIntervalData, ...]:
    return tuple(OpeningIntervalData(item.start, item.end) for item in items)


def _to_schedule_data(schedule: StoreSchedule) -> StoreScheduleData:
    """構造化営業日時を公開契約へ変換する。"""
    return StoreScheduleData(
        weekly=tuple(
            WeeklyOpeningHoursData(item.weekday, _to_interval_data(item.intervals))
            for item in schedule.weekly
        ),
        exceptions=tuple(
            OpeningDayExceptionData(item.on, item.kind, _to_interval_data(item.intervals))
            for item in schedule.exceptions
        ),
        rotations=tuple(
            HolidayRotationData(item.on, _to_interval_data(item.intervals))
            for item in schedule.rotations
        ),
    )


def _to_revision_info(operation: AuditedStaffScheduleOperation) -> StoreOperationRevisionInfo:
    """改訂履歴の日付・記録時点・監査情報を公開契約へ変換する。"""
    revision, audit = operation
    return StoreOperationRevisionInfo(
        valid_from=revision.valid_from,
        recorded_at=revision.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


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
            for operation in uow.schedule.get_effective(store, effective):
                if isinstance(operation[0].data, StoreSchedule):
                    return _to_schedule_data(operation[0].data)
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
                effective, _next_recorded_at(now, previous), _to_domain_schedule(data)
            )
            operation = revision, _schedule_audit_metadata(evidence, actor_id)
            uow.schedule.add(store, operation)
            uow.commit()
            return _to_revision_info(operation)
