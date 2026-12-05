"""法人管理者による管理薬剤師就任の登録・訂正と時点照会。"""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    FacilityNotificationStatus,
    ManagingPharmacistAssessment,
    StaffAppointmentInput,
    StaffAppointmentView,
)
from app.application.staff.ports import StaffAppointmentsFactory, StaffAppointmentsUnitOfWork
from app.application.staff.service import (
    _require_admin,
    _require_admin_or_viewer,
    _require_staff,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.appointment_assessment import missing_managing_pharmacist_requirements
from app.domain.staff.appointments import DeclarationState, StaffAppointment
from app.domain.staff.entities import Staff
from app.domain.store.identifiers import StoreId


def _view(item: StaffAppointment, audit: AuditMetadata) -> StaffAppointmentView:
    return StaffAppointmentView(
        item.id,
        StaffAppointmentInput(
            item.store_id.value,
            item.period.valid_from,
            item.period.valid_to,
            item.tenure.valid_from,
            item.tenure.valid_to,
            item.weekly_hours,
            item.declaration.value,
        ),
        item.recorded_at.value,
        audit.recorded_by,
    )


def _within(period: EffectiveDateRange, ownership: EffectiveDateRange) -> bool:
    return ownership.contains(period.valid_from) and (
        ownership.valid_to is None
        or (period.valid_to is not None and period.valid_to <= ownership.valid_to)
    )


def _recorded_boundary(
    uow: StaffAppointmentsUnitOfWork,
    staff: Staff,
    appointment: StaffAppointment,
    previous: Iterable[StaffAppointment],
) -> datetime:
    boundary = appointment.recorded_at.value
    for item in previous:
        if item.id == appointment.id or not appointment.conflicts_with(item):
            continue
        for owned, recorded in uow.relations.ownership_periods(
            item.store_id, staff.corporation_id, None
        ):
            boundary = max(boundary, recorded.value)
            if not owned.contains(item.period.valid_from):
                continue
            if appointment.period.overlaps(owned):
                raise ApplicationConflictError("同じスタッフの別店舗への就任期間が重複しています。")
    return boundary


def _recorded_cutoff(recorded_as_of: datetime | None) -> AwareDatetime | None:
    if recorded_as_of is None:
        return None
    try:
        return AwareDatetime(recorded_as_of.astimezone(UTC))
    except OverflowError as exc:
        raise ApplicationValidationError(
            "記録時点を UTC で表現できる範囲で指定してください。",
            details={"field": "recorded_as_of"},
        ) from exc


class StaffAppointmentsService:
    """就任期間の重複を検査し、申告と確認の履歴を保持する。"""

    def __init__(self, uow: StaffAppointmentsFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    @contextmanager
    def _authorized(
        self, actor_id: str, tenant_id: str, staff_id: str, *, allow_viewer: bool = False
    ) -> Iterator[tuple[StaffAppointmentsUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                actor = (
                    _require_admin_or_viewer(uow, actor_id, tenant_id, now)
                    if allow_viewer
                    else _require_admin(uow, actor_id, tenant_id, now)
                )
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                yield uow, staff, now, AuditMetadata(recorded_by=actor.id.value)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_appointments(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffAppointmentView, ...]:
        """有効日と記録日時に該当する自法人の就任を返す。"""
        cutoff = _recorded_cutoff(recorded_as_of)
        with self._authorized(actor_id, tenant_id, staff_id, allow_viewer=True) as (
            uow,
            staff,
            _,
            _,
        ):
            return tuple(
                _view(item.aggregate, item.audit_for(item.aggregate.recorded_at))
                for item in uow.appointments.latest(staff.id, cutoff)
                if item.aggregate.period.contains(as_of)
                and any(
                    period.contains(item.aggregate.period.valid_from) and period.contains(as_of)
                    for period, _ in uow.relations.ownership_periods(
                        item.aggregate.store_id, staff.corporation_id, cutoff
                    )
                )
            )

    def assess_requirements(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        store_id: str,
        as_of: date,
        notification_status: FacilityNotificationStatus,
        recorded_as_of: datetime | None,
    ) -> ManagingPharmacistAssessment:
        """施設基準側から受け取った届出状態に従い、指定日で判定する。"""
        cutoff = _recorded_cutoff(recorded_as_of)
        with self._authorized(actor_id, tenant_id, staff_id, allow_viewer=True) as (
            uow,
            staff,
            _,
            _,
        ):
            store = StoreId.parse(store_id)
            ownership = next(
                (
                    period
                    for period, _ in uow.relations.ownership_periods(
                        store, staff.corporation_id, cutoff
                    )
                    if period.contains(as_of)
                ),
                None,
            )
            if ownership is None:
                raise ApplicationNotFoundError("指定時点に自法人の店舗が見つかりません。")
            if notification_status == "not_notified":
                return ManagingPharmacistAssessment(as_of, store.value, "not_applicable", ())
            appointments = [
                row.aggregate
                for row in uow.appointments.latest(staff.id, cutoff)
                if row.aggregate.store_id == store
                and row.aggregate.period.contains(as_of)
                and ownership.contains(row.aggregate.period.valid_from)
            ]
            if not appointments:
                return ManagingPharmacistAssessment(
                    as_of, store.value, "non_compliant", ("appointment",)
                )
            if len(appointments) > 1:
                raise ApplicationConflictError("指定時点の就任記録が複数あります。")
            appointment = appointments[0]
            experience = max(
                (
                    row.aggregate.experience_years
                    for row in uow.qualifications.latest(staff.id, cutoff)
                    if row.aggregate.kind.value == "保険薬剤師"
                    and row.aggregate.period.contains(as_of)
                ),
                default=None,
            )
            missing = missing_managing_pharmacist_requirements(
                as_of, experience, appointment.weekly_hours, appointment.tenure.valid_from
            )
            return ManagingPharmacistAssessment(
                as_of, store.value, "non_compliant" if missing else "compliant", missing
            )

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        appointment_id: str | None,
        data: StaffAppointmentInput,
    ) -> StaffAppointmentView:
        """就任または訂正を追記し、法人をまたぐ申告は管理者が確認する。"""
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, _, audit):
            current = {
                row.aggregate.id: row.aggregate for row in uow.appointments.latest(staff.id, None)
            }
            previous = current.get(appointment_id) if appointment_id is not None else None
            if appointment_id is not None and previous is None:
                raise ApplicationNotFoundError("就任が見つかりません。")
            declaration = (
                previous.declaration if previous is not None else DeclarationState.UNREPORTED
            )
            if data.declaration is not None:
                declaration = DeclarationState(data.declaration)
            if declaration == DeclarationState.CONFIRMED and (
                previous is None or previous.declaration == DeclarationState.UNREPORTED
            ):
                raise ApplicationValidationError(
                    "確認の前に兼務申告を記録してください。",
                    details={"field": "declaration"},
                )
            store = StoreId.parse(data.store_id)
            if previous is not None and store != previous.store_id:
                raise ApplicationValidationError(
                    "就任先の店舗は変更できません。", details={"field": "store_id"}
                )
            period = EffectiveDateRange(data.valid_from, data.valid_to)
            ownership = next(
                (
                    recorded
                    for owned, recorded in uow.relations.ownership_periods(
                        store, staff.corporation_id, None
                    )
                    if _within(period, owned)
                ),
                None,
            )
            if ownership is None:
                raise ApplicationValidationError(
                    "就任期間は自法人の店舗所属期間内で指定してください。",
                    details={"field": "store_id"},
                )
            recorded = max((item.recorded_at.value for item in current.values()), default=None)
            stamp = max(self._clock.now().astimezone(UTC), ownership.value)
            appointment = StaffAppointment(
                appointment_id if appointment_id is not None else self._ids.new_id(),
                staff.id,
                store,
                period,
                EffectiveDateRange(data.tenure_from, data.tenure_to),
                data.weekly_hours,
                declaration,
                AwareDatetime(stamp),
            )
            stamp = _recorded_boundary(uow, staff, appointment, current.values())
            if recorded is not None and recorded >= stamp:
                stamp = recorded + timedelta(microseconds=1)
            appointment = replace(appointment, recorded_at=AwareDatetime(stamp))
            uow.set_audit(audit)
            uow.appointments.append(appointment)
            uow.commit()
            return _view(appointment, audit)
