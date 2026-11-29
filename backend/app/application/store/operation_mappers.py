"""店舗運用情報を公開契約とドメインの間で変換する。"""

from datetime import UTC

from app.application.store.contracts import (
    HolidayRotationData,
    OpeningDayExceptionData,
    OpeningIntervalData,
    PostingConfirmationData,
    StoreContactData,
    StoreOperationInput,
    StoreOperationRevisionInfo,
    StorePostingsData,
    StoreScheduleData,
    WeeklyOpeningHoursData,
)
from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.store.history import (
    StoreOperationData,
)
from app.domain.store.value_objects import (
    HolidayRotation,
    OpeningDayException,
    OpeningInterval,
    PostingConfirmation,
    StoreContact,
    StorePostings,
    StoreSchedule,
    WeeklyOpeningHours,
)


def _to_intervals(items: tuple[OpeningIntervalData, ...]) -> tuple[OpeningInterval, ...]:
    return tuple(OpeningInterval(item.start, item.end) for item in items)


def to_domain_operation(data: StoreOperationInput) -> StoreOperationData:
    """入力データから検証済みの値を生成する。"""
    match data:
        case StoreContactData():
            return StoreContact(phone=data.phone, fax=data.fax, email=data.email)
        case StoreScheduleData():
            return StoreSchedule(
                weekly=tuple(
                    WeeklyOpeningHours(item.weekday, _to_intervals(item.intervals))
                    for item in data.weekly
                ),
                exceptions=tuple(
                    OpeningDayException(item.on, item.kind, _to_intervals(item.intervals))
                    for item in data.exceptions
                ),
                rotations=tuple(
                    HolidayRotation(item.on, _to_intervals(item.intervals))
                    for item in data.rotations
                ),
            )
        case StorePostingsData():
            return StorePostings(
                tuple(
                    PostingConfirmation(item.topic, item.premises_confirmed, item.website_confirmed)
                    for item in data.confirmations
                ),
            )


def to_interval_data(items: tuple[OpeningInterval, ...]) -> tuple[OpeningIntervalData, ...]:
    """営業時間の区間を公開契約へ変換する。"""
    return tuple(OpeningIntervalData(item.start, item.end) for item in items)


def to_schedule_data(schedule: StoreSchedule) -> StoreScheduleData:
    """構造化営業日時を公開契約へ変換する。"""
    return StoreScheduleData(
        weekly=tuple(
            WeeklyOpeningHoursData(item.weekday, to_interval_data(item.intervals))
            for item in schedule.weekly
        ),
        exceptions=tuple(
            OpeningDayExceptionData(item.on, item.kind, to_interval_data(item.intervals))
            for item in schedule.exceptions
        ),
        rotations=tuple(
            HolidayRotationData(item.on, to_interval_data(item.intervals))
            for item in schedule.rotations
        ),
    )


def to_postings_data(postings: StorePostings) -> StorePostingsData:
    """項目別・掲載先別の確認結果を公開契約へ変換する。"""
    return StorePostingsData(
        tuple(
            PostingConfirmationData(item.topic, item.premises_confirmed, item.website_confirmed)
            for item in postings.confirmations
        ),
    )


def to_revision_info(operation: AuditedStoreOperation) -> StoreOperationRevisionInfo:
    """改訂履歴の日付・記録時点・監査情報を公開契約へ変換する。"""
    revision, audit = operation
    return StoreOperationRevisionInfo(
        valid_from=revision.valid_from,
        recorded_at=revision.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )
