"""店舗の営業時間参照・改訂の永続化。公開契約型と store Domain 型の変換を担う。"""

from datetime import date

from sqlalchemy import Connection

from app.application.staff.schedule_service import (
    AuditedStaffScheduleOperation,
    StaffScheduleRevision,
)
from app.application.store.contracts import (
    HolidayRotationData,
    OpeningDayExceptionData,
    OpeningIntervalData,
    StoreScheduleData,
    WeeklyOpeningHoursData,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    HolidayRotation,
    OpeningDayException,
    OpeningInterval,
    StoreOperationData,
    StoreOperationRevision,
    StoreSchedule,
    WeeklyOpeningHours,
)
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
    load_effective_operations,
)


def _to_domain_intervals(
    items: tuple[OpeningIntervalData, ...],
) -> tuple[OpeningInterval, ...]:
    return tuple(OpeningInterval(item.start, item.end) for item in items)


def _to_domain_schedule(data: StoreScheduleData) -> StoreSchedule:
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


class SqlAlchemyStaffScheduleRepository:
    """店舗営業時間の改訂を同じ接続で扱う変換アダプタ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._operations = SqlAlchemyStoreOperationRepository(connection)

    def latest_recorded_at(self, store_id: StoreId) -> AwareDatetime | None:
        """指定店舗の運用情報の最終記録時点を返す。"""
        return self._operations.latest_recorded_at(store_id)

    def add(self, store_id: StoreId, operation: AuditedStaffScheduleOperation) -> None:
        """営業時間の公開契約を検証済みドメインモデルへ変換して改訂を追記する。"""
        revision, audit = operation
        domain_revision: StoreOperationRevision[StoreOperationData] = StoreOperationRevision(
            valid_from=revision.valid_from,
            recorded_at=revision.recorded_at,
            data=_to_domain_schedule(revision.data),
        )
        self._operations.add(store_id, (domain_revision, audit))

    def get_effective(
        self, store_id: StoreId, day: date
    ) -> tuple[AuditedStaffScheduleOperation, ...]:
        """基準日時点で有効な営業時間改訂だけを公開契約型で返す。"""
        operations = load_effective_operations(
            self._connection, store_id, as_of=day, recorded_as_of=None
        )
        result: list[AuditedStaffScheduleOperation] = []
        for revision, audit in operations:
            if isinstance(revision.data, StoreSchedule):
                result.append(
                    (
                        StaffScheduleRevision(
                            valid_from=revision.valid_from,
                            recorded_at=revision.recorded_at,
                            data=_to_schedule_data(revision.data),
                        ),
                        audit,
                    )
                )
        return tuple(result)

