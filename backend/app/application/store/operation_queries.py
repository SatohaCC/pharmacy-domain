"""店舗運用情報と営業時間の参照・判定ユースケース。"""

from datetime import date, datetime, time

from app.application.foundation.errors import ApplicationValidationError
from app.application.foundation.ports import Clock
from app.application.store.contracts import (
    StoreContactData,
    StoreDayHoursView,
    StoreOperationsView,
    StoreOperationView,
    StorePostingsData,
    StoreScheduleData,
)
from app.application.store.mappers import parse_recorded_cutoff, to_application_error
from app.application.store.operation_mappers import (
    to_interval_data,
    to_postings_data,
    to_revision_info,
    to_schedule_data,
)
from app.application.store.operation_ports import AuditedStoreOperation, StoreOperationQueryGateway
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    JAPAN_TIME,
    StoreContact,
    StorePostings,
    StoreSchedule,
)


class StoreOperationQueryService:
    """指定の効力日と記録時点の運用情報を取得する。"""

    def __init__(self, query_gateway: StoreOperationQueryGateway, clock: Clock) -> None:
        self._query_gateway = query_gateway
        self._clock = clock

    def get_operations(
        self, store_id: str, *, as_of: date | None, recorded_as_of: datetime | None
    ) -> StoreOperationsView:
        """指定日の連絡先・営業日時・掲示確認を返す。"""
        day = as_of or self._clock.now().astimezone(JAPAN_TIME).date()
        contact: StoreOperationView[StoreContactData] | None = None
        schedule: StoreOperationView[StoreScheduleData] | None = None
        postings: StoreOperationView[StorePostingsData] | None = None
        for operation in self._read(store_id, day, recorded_as_of):
            revision = to_revision_info(operation)
            match operation[0].data:
                case StoreContact(phone=phone, fax=fax, email=email):
                    contact = StoreOperationView(revision, StoreContactData(phone, fax, email))
                case StoreSchedule() as data:
                    schedule = StoreOperationView(revision, to_schedule_data(data))
                case StorePostings() as data:
                    postings = StoreOperationView(revision, to_postings_data(data))
        return StoreOperationsView(day, contact, schedule, postings)

    def get_hours_on(
        self, store_id: str, *, on: date, recorded_as_of: datetime | None
    ) -> StoreDayHoursView | None:
        """指定日の通常・例外適用後・輪番の各時間帯を返す。"""
        return self._hours(store_id, on, recorded_as_of, local_time=None)

    def classify_hours_at(
        self, store_id: str, *, at: datetime, recorded_as_of: datetime | None
    ) -> StoreDayHoursView | None:
        """指定日時を日本時間の日付・時刻に直して営業時間を判定する。"""
        try:
            local = AwareDatetime(at).value.astimezone(JAPAN_TIME)
        except (DomainError, OverflowError) as exc:
            raise ApplicationValidationError(
                "日本時間へ変換できるタイムゾーン付き日時を指定してください。",
                details={"field": "at"},
            ) from exc
        return self._hours(store_id, local.date(), recorded_as_of, local_time=local.time())

    def _hours(
        self,
        store_id: str,
        day: date,
        recorded_as_of: datetime | None,
        *,
        local_time: time | None,
    ) -> StoreDayHoursView | None:
        for revision, _ in self._read(store_id, day, recorded_as_of):
            if isinstance(revision.data, StoreSchedule):
                hours = revision.data.hours_on(day)
                return StoreDayHoursView(
                    on=day,
                    regular_intervals=to_interval_data(hours.regular_intervals),
                    opening_intervals=to_interval_data(hours.opening_intervals),
                    rotation_intervals=to_interval_data(hours.rotation_intervals),
                    exception_kind=hours.exception_kind,
                    status=hours.classify(local_time) if local_time is not None else None,
                )
        return None

    def _read(
        self, store_id: str, day: date, recorded_as_of: datetime | None
    ) -> tuple[AuditedStoreOperation, ...]:
        try:
            target = StoreId(store_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            result = self._query_gateway.get_effective(target, as_of=day, recorded_as_of=cutoff)
            if result is None:
                raise StoreNotFoundError(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return result
