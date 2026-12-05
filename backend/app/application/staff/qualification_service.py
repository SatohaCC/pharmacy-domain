"""資格の登録・訂正と時点照会。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationNotFoundError, ApplicationValidationError
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import QualificationInput, QualificationView
from app.application.staff.ports import StaffQualificationsFactory, StaffQualificationsUnitOfWork
from app.application.staff.service import (
    _require_admin,
    _require_admin_or_viewer,
    _require_staff,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import Staff
from app.domain.staff.qualifications import (
    QualificationIdentifier,
    QualificationKind,
    StaffQualification,
)


def _view(item: StaffQualification, audit: AuditMetadata) -> QualificationView:
    return QualificationView(
        item.id,
        item.kind.value,
        item.identifier.value,
        item.experience_years,
        item.period.valid_from,
        item.period.valid_to,
        item.recorded_at.value,
        audit.recorded_by,
    )


class StaffQualificationsService:
    """法人管理者が自法人のスタッフ資格を管理する。"""

    def __init__(self, uow: StaffQualificationsFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    @contextmanager
    def _authorized(
        self, actor_id: str, tenant_id: str, staff_id: str, *, allow_viewer: bool = False
    ) -> Iterator[tuple[StaffQualificationsUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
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

    def list_qualifications(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]:
        """指定時点に有効な資格を返す。"""
        with self._authorized(actor_id, tenant_id, staff_id, allow_viewer=True) as (
            uow,
            staff,
            _,
            _,
        ):
            cutoff = None
            if recorded_as_of is not None:
                try:
                    cutoff = AwareDatetime(recorded_as_of.astimezone(UTC))
                except OverflowError as exc:
                    raise ApplicationValidationError(
                        "記録時点を UTC で表現できる範囲で指定してください。",
                        details={"field": "recorded_as_of"},
                    ) from exc
            return tuple(
                _view(item.aggregate, item.audit_for(item.aggregate.recorded_at))
                for item in uow.qualifications.latest(staff.id, cutoff)
                if item.aggregate.period.contains(as_of)
            )

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView:
        """初回の資格または過去を保持する訂正版を追加する。"""
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now, audit):
            latest = uow.qualifications.latest(staff.id, None)
            if qualification_id is not None and not any(
                item.aggregate.id == qualification_id for item in latest
            ):
                raise ApplicationNotFoundError("資格が見つかりません。")
            recorded = max((item.aggregate.recorded_at.value for item in latest), default=None)
            if recorded is not None and recorded >= now.value:
                now = AwareDatetime(recorded + timedelta(microseconds=1))
            item = StaffQualification(
                qualification_id if qualification_id is not None else self._ids.new_id(),
                staff.id,
                QualificationKind.parse(data.kind),
                QualificationIdentifier.parse(data.identifier),
                data.experience_years,
                EffectiveDateRange(data.valid_from, data.valid_to),
                now,
            )
            uow.set_audit(audit)
            uow.qualifications.append(item)
            uow.commit()
            return _view(item, audit)
