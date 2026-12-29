"""確認済み勤務実績に基づく店舗単位の常勤換算。"""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationNotFoundError, ApplicationValidationError
from app.application.foundation.ports import Clock
from app.application.staff.attendance_service import work_days
from app.application.staff.contracts import (
    StaffFteContribution,
    StaffFteInput,
    StaffFteResult,
    WorkSpanData,
)
from app.application.staff.ports import StaffAttendanceFactory
from app.application.staff.service import _require_admin_or_viewer
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.services import net_work_microseconds
from app.domain.staff.value_objects import FteRule, WorkSpan
from app.domain.store.identifiers import StoreId


def _utc_cutoff(stamp: datetime | None) -> AwareDatetime | None:
    if stamp is None:
        return None
    try:
        return AwareDatetime(AwareDatetime(stamp).value.astimezone(UTC))
    except OverflowError as exc:
        raise ApplicationValidationError("UTC で表現できる記録時点を指定してください。") from exc


def _seconds(microseconds: int) -> Decimal:
    return Decimal(f"{microseconds}e-6")


class StaffFteService:
    """対象期間で時間を切り出し、規則と根拠を返す。"""

    def __init__(self, uow: StaffAttendanceFactory, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    def calculate(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: StaffFteInput,
    ) -> StaffFteResult:
        """法人の店舗在籍期間に対して対象日時の実績を集計する。"""
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                _require_admin_or_viewer(uow, actor_id, tenant_id, now)
                corp = CorporationId.parse(tenant_id)
                store = StoreId.parse(store_id)
                period = WorkSpan(data.period.start, data.period.end)
                rule = FteRule(data.denominator_hours, data.decimal_places, data.rounding)
                first_day, last_day = work_days(period)
                cutoff = _utc_cutoff(data.recorded_as_of)
                ownership = next(
                    (
                        recorded
                        for owned, recorded in uow.relations.ownership_periods(store, corp, cutoff)
                        if owned.contains(first_day) and owned.contains(last_day)
                    ),
                    None,
                )
                if ownership is None:
                    raise ApplicationNotFoundError("指定期間の自法人店舗が見つかりません。")
                last = uow.attendance.last_recorded_at(corp)
                last_qual = uow.qualifications.last_recorded_at(corp)
                watermark = max(
                    ownership.value,
                    last.value if last is not None else ownership.value,
                    last_qual.value if last_qual is not None else ownership.value,
                )
                if cutoff is not None and cutoff.value > max(now.value, watermark):
                    raise ApplicationValidationError("将来の記録時点は指定できません。")
                cutoff = AwareDatetime(min(cutoff.value, watermark) if cutoff else watermark)
                records = uow.attendance.confirmed_at_store(corp, store, period, cutoff)
                staff_map = {member.id.value: member for member in uow.staff.list_for(corp)}
                qualifications_cache: dict[str, tuple[tuple[str, date, date | None], ...]] = {}
                target_kinds = {k.strip() for k in data.qualification_kinds if k.strip()}
                contributions = []
                total_microseconds = 0
                for record in records:
                    sid = record.staff_id.value
                    if sid not in qualifications_cache:
                        qualifications_cache[sid] = tuple(
                            (
                                q.aggregate.kind.value,
                                q.aggregate.period.valid_from,
                                q.aggregate.period.valid_to,
                            )
                            for q in uow.qualifications.latest(record.staff_id, cutoff)
                        )
                    clipped_start = max(record.span.start, period.start)
                    clipped_end = min(record.span.end, period.end)
                    if clipped_start >= clipped_end:
                        continue
                    work_first, work_last = work_days(WorkSpan(clipped_start, clipped_end))
                    active_kinds = tuple(
                        sorted(
                            {
                                q_kind
                                for q_kind, q_from, q_to in qualifications_cache[sid]
                                if q_from <= work_last and (q_to is None or work_first < q_to)
                            }
                        )
                    )
                    if target_kinds and not any(k in target_kinds for k in active_kinds):
                        continue
                    member = staff_map.get(sid)
                    staff_name = (
                        f"{member.family_name.value} {member.given_name.value}"
                        if member is not None
                        else ""
                    )
                    microseconds = net_work_microseconds(record, period)
                    total_microseconds += microseconds
                    contributions.append(
                        StaffFteContribution(
                            record.id,
                            sid,
                            staff_name,
                            active_kinds,
                            record.recorded_at.value,
                            _seconds(microseconds),
                        )
                    )
                return StaffFteResult(
                    store.value,
                    replace(
                        data,
                        period=WorkSpanData(period.start, period.end),
                        recorded_as_of=cutoff.value,
                    ),
                    _seconds(total_microseconds),
                    rule.calculate(total_microseconds),
                    tuple(contributions),
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc
