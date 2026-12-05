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
    _require_vendor,
)
from app.domain.corporate.identifiers import CorporationId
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
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        allow_viewer: bool = False,
        as_vendor: bool = False,
    ) -> Iterator[tuple[StaffQualificationsUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if as_vendor:
                    actor = _require_vendor(uow, actor_id, now)
                    if uow.staff.corporation_status(CorporationId(tenant_id)) is None:
                        raise ApplicationNotFoundError("対象法人が見つかりません。")
                else:
                    actor = (
                        _require_admin_or_viewer(uow, actor_id, tenant_id, now)
                        if allow_viewer
                        else _require_admin(uow, actor_id, tenant_id, now)
                    )
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                yield uow, staff, now, AuditMetadata(recorded_by=actor.id.value)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _list(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
        *,
        as_vendor: bool,
    ) -> tuple[QualificationView, ...]:
        with self._authorized(
            actor_id, tenant_id, staff_id, allow_viewer=True, as_vendor=as_vendor
        ) as (uow, staff, _, _):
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

    def _save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
        *,
        as_vendor: bool,
    ) -> QualificationView:
        with self._authorized(actor_id, tenant_id, staff_id, as_vendor=as_vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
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

    def list_qualifications(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]:
        """指定時点に有効な資格を返す。"""
        return self._list(actor_id, tenant_id, staff_id, as_of, recorded_as_of, as_vendor=False)

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView:
        """初回の資格または過去を保持する訂正版を追加する。"""
        return self._save(actor_id, tenant_id, staff_id, qualification_id, data, as_vendor=False)

    def list_vendor_qualifications(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]:
        """ベンダー向けに指定時点に有効な資格を返す。"""
        return self._list(actor_id, corporation_id, staff_id, as_of, recorded_as_of, as_vendor=True)

    def save_vendor_qualification(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView:
        """ベンダー向けに初回の資格または訂正版を追加する。"""
        return self._save(
            actor_id, corporation_id, staff_id, qualification_id, data, as_vendor=True
        )
