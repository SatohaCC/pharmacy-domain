"""法人管理者による勤務予定・実績の登録と訂正。"""

from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta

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
from app.application.staff.service import _require_admin, _require_staff
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.attendance import WorkKind, WorkRecord, WorkSpan
from app.domain.staff.entities import Staff
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME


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


def work_ownership_stamp(
    uow: StaffAttendanceUnitOfWork, staff: Staff, work: WorkRecord
) -> AwareDatetime:
    """勤務全体が同じ店舗所属期間に入るか確認する。"""
    try:
        first_day = work.span.start.astimezone(JAPAN_TIME).date()
        last_day = (work.span.end - timedelta(microseconds=1)).astimezone(JAPAN_TIME).date()
    except OverflowError as exc:
        raise ApplicationValidationError(
            "日本時間で表現できる勤務日時を指定してください。"
        ) from exc
    for period, recorded in uow.relations.ownership_periods(
        work.store_id, staff.corporation_id, None
    ):
        if period.contains(first_day) and period.contains(last_day):
            return recorded
    raise ApplicationValidationError(
        "勤務期間は自法人の店舗所属期間内で指定してください。", details={"field": "store_id"}
    )


def build_work(work_id: str, staff: Staff, data: WorkRecordInput, now: AwareDatetime) -> WorkRecord:
    """勤務 API と取込で共通の制約から勤務を構築する。"""
    return WorkRecord(
        work_id,
        staff.id,
        StoreId.parse(data.store_id),
        WorkKind(data.kind),
        WorkSpan(data.span.start, data.span.end),
        tuple(WorkSpan(item.start, item.end) for item in data.breaks),
        data.confirmed,
        now,
    )


def append_work(
    uow: StaffAttendanceUnitOfWork,
    staff: Staff,
    work: WorkRecord,
    latest: Collection[WorkRecord],
    audit: AuditMetadata,
    clock: Clock,
) -> WorkRecord:
    """店舗所属と実績重複を検証し、同一トランザクションに追記する。"""
    ownership = work_ownership_stamp(uow, staff, work)
    if work.kind == WorkKind.ACTUAL and any(
        item.id != work.id and item.kind == WorkKind.ACTUAL and item.span.overlaps(work.span)
        for item in latest
    ):
        raise ApplicationConflictError("同じスタッフの勤務実績の時間帯が重複しています。")
    stamp = max(clock.now().astimezone(UTC), ownership.value)
    last = max((item.recorded_at.value for item in latest), default=None)
    if last is not None and last >= stamp:
        stamp = last + timedelta(microseconds=1)
    work = replace(work, recorded_at=AwareDatetime(stamp))
    uow.set_audit(audit)
    uow.attendance.append(work)
    return work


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
    ) -> Iterator[tuple[StaffAttendanceUnitOfWork, Staff, AwareDatetime]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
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
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, _):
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
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, _):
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
            work = build_work(
                work_id if work_id is not None else self._ids.new_id(), staff, data, now
            )
            audit = AuditMetadata(recorded_by=actor_id, evidence=reason)
            work = append_work(uow, staff, work, latest.values(), audit, self._clock)
            uow.commit()
            return _view(work, audit)
