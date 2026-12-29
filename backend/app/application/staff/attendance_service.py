"""法人管理者による勤務予定・実績の登録と訂正。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import AuditedAggregate, AuditMetadata, normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import WorkRecordInput, WorkRecordView, WorkSpanData
from app.application.staff.ports import StaffAttendanceFactory, StaffAttendanceUnitOfWork
from app.application.staff.service import (
    _require_admin,
    _require_admin_or_viewer,
    _require_staff,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.staff.entities import Staff, WorkRecord
from app.domain.staff.value_objects import WorkKind, WorkSpan
from app.domain.store.identifiers import StoreId


def _view(work: WorkRecord, audit: AuditMetadata) -> WorkRecordView:
    return WorkRecordView(
        work.id,
        WorkRecordInput(
            work.store_id.value,
            work.kind.value,
            WorkSpanData(work.span.start, work.span.end),
            tuple(WorkSpanData(item.start, item.end) for item in work.breaks),
            work.confirmed,
        ),
        work.recorded_at.value,
        audit.recorded_by,
        audit.evidence,
    )


def _audited_view(revision: AuditedAggregate[WorkRecord]) -> WorkRecordView:
    work = revision.aggregate
    return _view(work, revision.audit_for(work.recorded_at))


def work_days(span: WorkSpan) -> tuple[date, date]:
    """勤務区間が含む日本時間での最初と最後の日を返す。"""
    try:
        return (
            span.start.astimezone(JAPAN_TIME).date(),
            (span.end - timedelta(microseconds=1)).astimezone(JAPAN_TIME).date(),
        )
    except OverflowError as exc:
        raise ApplicationValidationError(
            "日本時間で表現できる勤務日時を指定してください。"
        ) from exc


def _ownership_stamp(
    uow: StaffAttendanceUnitOfWork, staff: Staff, work: WorkRecord
) -> AwareDatetime:
    """勤務全体が同じ店舗所属期間に入るか確認する。"""
    first_day, last_day = work_days(work.span)
    for period, recorded in uow.relations.ownership_periods(
        work.store_id, staff.corporation_id, None
    ):
        if period.contains(first_day) and period.contains(last_day):
            return recorded
    raise ApplicationValidationError(
        "勤務期間は自法人の店舗所属期間内で指定してください。", details={"field": "store_id"}
    )


class StaffAttendanceService:
    """予定と実績を独立して保存し、訂正前の改訂を保持する。"""

    def __init__(self, uow: StaffAttendanceFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        allow_viewer: bool = False,
    ) -> Iterator[tuple[StaffAttendanceUnitOfWork, Staff, AwareDatetime]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if allow_viewer:
                    _require_admin_or_viewer(uow, actor_id, tenant_id, now)
                else:
                    _require_admin(uow, actor_id, tenant_id, now)
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                yield uow, staff, now
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def current(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        recorded_as_of: datetime | None,
    ) -> tuple[WorkRecordView, ...]:
        """指定した記録時点における各勤務の最新改訂を返す。"""
        with self._authorized(actor_id, tenant_id, staff_id, allow_viewer=True) as (
            uow,
            staff,
            _,
        ):
            try:
                cutoff = AwareDatetime(recorded_as_of.astimezone(UTC)) if recorded_as_of else None
            except OverflowError as exc:
                raise ApplicationValidationError(
                    "UTC で表現できる記録時点を指定してください。"
                ) from exc
            return tuple(map(_audited_view, uow.attendance.latest(staff.id, cutoff)))

    def history(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str,
    ) -> tuple[WorkRecordView, ...]:
        """元の記録を含む勤務の全改訂を返す。"""
        with self._authorized(actor_id, tenant_id, staff_id, allow_viewer=True) as (
            uow,
            staff,
            _,
        ):
            result = uow.attendance.history(staff.id, work_id)
            if not result:
                raise ApplicationNotFoundError("勤務が見つかりません。")
            return tuple(map(_audited_view, result))

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str | None,
        data: WorkRecordInput,
        correction_reason: str | None,
    ) -> WorkRecordView:
        """競合する実績を拒否し、確認状態と訂正理由を記録する。"""
        reason = normalize_evidence(correction_reason, required=work_id is not None, max_length=500)
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now):
            latest = {
                row.aggregate.id: row.aggregate for row in uow.attendance.latest(staff.id, None)
            }
            kind = WorkKind(data.kind)
            if work_id is not None:
                previous = latest.get(work_id)
                if previous is None:
                    raise ApplicationNotFoundError("勤務が見つかりません。")
                if previous.kind != kind:
                    raise ApplicationValidationError("予定と実績の区分は変更できません。")
            work = WorkRecord(
                work_id if work_id is not None else self._ids.new_id(),
                staff.id,
                StoreId.parse(data.store_id),
                kind,
                WorkSpan(data.span.start, data.span.end),
                tuple(WorkSpan(item.start, item.end) for item in data.breaks),
                data.confirmed,
                now,
            )
            ownership = _ownership_stamp(uow, staff, work)
            if any(
                item.id != work.id and item.kind == kind and item.span.overlaps(work.span)
                for item in latest.values()
            ):
                label = "勤務実績" if kind == WorkKind.ACTUAL else "勤務予定"
                raise ApplicationConflictError(f"同じスタッフの{label}の時間帯が重複しています。")
            boundary = ownership.value
            previous = latest.get(work.id)
            if previous is not None:
                for _, recorded in uow.relations.ownership_periods(
                    previous.store_id, staff.corporation_id, None
                ):
                    boundary = max(boundary, recorded.value)
            stamp = max(self._clock.now().astimezone(UTC), boundary + timedelta(microseconds=1))
            last = uow.attendance.last_recorded_at(staff.corporation_id)
            if last is not None and last.value >= stamp:
                stamp = last.value + timedelta(microseconds=1)
            work = replace(work, recorded_at=AwareDatetime(stamp))
            audit = AuditMetadata(recorded_by=actor_id, evidence=reason)
            uow.set_audit(audit)
            uow.attendance.append(work)
            uow.commit()
            return _view(work, audit)

    def confirm(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str,
    ) -> WorkRecordView:
        """未確認の勤務実績を訂正理由なしで確認済みにする（既確認は冪等に返す）。"""
        return self.confirm_many(actor_id, tenant_id, staff_id, (work_id,))[0]

    def confirm_many(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_ids: tuple[str, ...],
    ) -> tuple[WorkRecordView, ...]:
        """複数の未確認勤務実績を一括で訂正理由なしで確認済みにする。"""
        if not work_ids:
            raise ApplicationValidationError("確認対象の勤務実績 ID を指定してください。")
        if len(set(work_ids)) != len(work_ids):
            raise ApplicationValidationError("確認対象の勤務実績 ID が重複しています。")

        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, _):
            latest_rows = {row.aggregate.id: row for row in uow.attendance.latest(staff.id, None)}
            targets: list[tuple[WorkRecord, AwareDatetime | None]] = []
            for work_id in work_ids:
                row = latest_rows.get(work_id)
                if row is None:
                    raise ApplicationNotFoundError("勤務が見つかりません。")
                previous = row.aggregate
                if previous.kind != WorkKind.ACTUAL:
                    raise ApplicationValidationError("勤務予定は確認済みにできません。")
                if previous.confirmed:
                    targets.append((previous, None))
                else:
                    ownership = _ownership_stamp(uow, staff, previous)
                    targets.append((previous, ownership))

            audit = AuditMetadata(recorded_by=actor_id, evidence=None)
            last = uow.attendance.last_recorded_at(staff.corporation_id)
            next_stamp = self._clock.now().astimezone(UTC)
            if last is not None and last.value >= next_stamp:
                next_stamp = last.value + timedelta(microseconds=1)

            results: list[WorkRecordView] = []
            has_updates = False
            for previous, target_ownership in targets:
                if target_ownership is None:
                    row = latest_rows[previous.id]
                    results.append(_audited_view(row))
                    continue
                boundary = target_ownership.value
                for _, recorded in uow.relations.ownership_periods(
                    previous.store_id, staff.corporation_id, None
                ):
                    boundary = max(boundary, recorded.value)
                stamp = max(next_stamp, boundary + timedelta(microseconds=1))
                next_stamp = stamp + timedelta(microseconds=1)
                confirmed_work = replace(
                    previous,
                    confirmed=True,
                    recorded_at=AwareDatetime(stamp),
                )
                uow.set_audit(audit)
                uow.attendance.append(confirmed_work)
                has_updates = True
                results.append(_view(confirmed_work, audit))

            if has_updates:
                uow.commit()
            return tuple(results)
