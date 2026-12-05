"""法人管理者による期間付きの所属契約と店舗配属の管理。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import ApplicationNotFoundError, ApplicationValidationError
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import StaffRelationInput, StaffRelationView
from app.application.staff.ports import StaffRelationsUnitOfWork, StaffRelationsUnitOfWorkFactory
from app.application.staff.service import (
    _require_admin,
    _require_admin_or_viewer,
    _require_staff,
    _require_vendor,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.relations import StaffRelation, StaffRelationLabel
from app.domain.store.identifiers import StoreId


def _view(relation: StaffRelation, audit: AuditMetadata) -> StaffRelationView:
    return StaffRelationView(
        relation.id,
        relation.category.value,
        relation.period.valid_from,
        relation.period.valid_to,
        relation.recorded_at.value,
        audit.recorded_by,
        relation.store_id.value if relation.store_id else None,
        relation.role.value if relation.role else None,
    )


def _new_revision(
    relation_id: str, staff_id: StaffId, data: StaffRelationInput, recorded_at: AwareDatetime
) -> StaffRelation:
    return StaffRelation(
        relation_id,
        staff_id,
        StaffRelationLabel.parse(data.category),
        EffectiveDateRange(data.valid_from, data.valid_to),
        recorded_at,
        StoreId.parse(data.store_id) if data.store_id is not None else None,
        StaffRelationLabel.parse(data.role) if data.role is not None else None,
    )


def _require_ownership(
    uow: StaffRelationsUnitOfWork, staff: Staff, relation: StaffRelation
) -> AwareDatetime | None:
    if relation.store_id is None:
        return None
    period = relation.period
    ownership = uow.relations.ownership_periods(relation.store_id, staff.corporation_id, None)
    for item, recorded_at in ownership:
        if item.contains(period.valid_from) and (
            item.valid_to is None
            or (period.valid_to is not None and period.valid_to <= item.valid_to)
        ):
            return recorded_at
    raise ApplicationValidationError(
        "配属期間の全体が自法人の店舗所属期間に含まれている必要があります。",
        details={"field": "store_id"},
    )


def _revisions_for_write(
    uow: StaffRelationsUnitOfWork, staff_id: StaffId, now: AwareDatetime
) -> tuple[dict[str, StaffRelation], AwareDatetime]:
    revisions = {relation.id: relation for relation, _ in uow.relations.latest(staff_id, None)}
    latest = max((relation.recorded_at.value for relation in revisions.values()), default=None)
    if latest is not None and latest >= now.value:
        now = AwareDatetime(latest + timedelta(microseconds=1))
    return revisions, now


def _find(revisions: dict[str, StaffRelation], relation_id: str) -> StaffRelation:
    relation = revisions.get(relation_id)
    if relation is None:
        raise ApplicationNotFoundError("所属契約または店舗配属が見つかりません。")
    return relation


class StaffRelationsService:
    """所属契約・配属履歴を変更し、効力日と記録日時で照会する。"""

    def __init__(
        self, uow: StaffRelationsUnitOfWorkFactory, clock: Clock, ids: IdGenerator
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def _recorded_now(self, ownership: AwareDatetime | None = None) -> AwareDatetime:
        now = self._clock.now().astimezone(UTC)
        return AwareDatetime(max(now, ownership.value) if ownership is not None else now)

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        vendor: bool = False,
        allow_viewer: bool = False,
    ) -> Iterator[tuple[StaffRelationsUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        try:
            with self._uow() as uow:
                now = self._recorded_now()
                if vendor:
                    actor = _require_vendor(uow, actor_id, now)
                elif allow_viewer:
                    actor = _require_admin_or_viewer(uow, actor_id, tenant_id, now)
                else:
                    actor = _require_admin(uow, actor_id, tenant_id, now)
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                yield uow, staff, now, AuditMetadata(recorded_by=actor.id.value)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_relations(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationView, ...]:
        """有効日と記録時点の両方を満たす所属・配属を返す。"""
        return self._list(actor_id, tenant_id, staff_id, as_of, recorded_as_of, vendor=False)

    def list_vendor_assignments(
        self, actor_id: str, tenant_id: str, staff_id: str, as_of: date
    ) -> tuple[StaffRelationView, ...]:
        """選択された法人のスタッフの店舗配属だけを返す。"""
        return self._list(actor_id, tenant_id, staff_id, as_of, None, vendor=True)

    def _list(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
        *,
        vendor: bool,
    ) -> tuple[StaffRelationView, ...]:
        with self._authorized(
            actor_id, tenant_id, staff_id, vendor=vendor, allow_viewer=not vendor
        ) as (uow, staff, _, _):
            cutoff = AwareDatetime(recorded_as_of) if recorded_as_of is not None else None
            return tuple(
                _view(relation, audit)
                for relation, audit in uow.relations.latest(staff.id, cutoff)
                if relation.period.contains(as_of)
                and (not vendor or relation.store_id is not None)
                and (
                    relation.store_id is None
                    or any(
                        period.contains(relation.period.valid_from) and period.contains(as_of)
                        for period, _ in uow.relations.ownership_periods(
                            relation.store_id, staff.corporation_id, cutoff
                        )
                    )
                )
            )

    def add(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffRelationInput
    ) -> StaffRelationView:
        """初回の所属または店舗配属を登録する。"""
        return self._add(actor_id, tenant_id, staff_id, data, vendor=False)

    def add_vendor_assignment(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffRelationInput
    ) -> StaffRelationView:
        """ベンダーが法人のスタッフを店舗に配属する。"""
        if data.store_id is None:
            raise ApplicationValidationError("配属先の店舗が必要です。")
        return self._add(actor_id, tenant_id, staff_id, data, vendor=True)

    def _add(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: StaffRelationInput,
        *,
        vendor: bool,
    ) -> StaffRelationView:
        with self._authorized(actor_id, tenant_id, staff_id, vendor=vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
            relation = _new_revision(self._ids.new_id(), staff.id, data, now)
            ownership = _require_ownership(uow, staff, relation)
            _, stamp = _revisions_for_write(uow, staff.id, self._recorded_now(ownership))
            relation = replace(relation, recorded_at=stamp)
            uow.relations.append(relation, audit)
            uow.commit()
            return _view(relation, audit)

    def correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView:
        """対象の記載を訂正する。過去に記録された版を保持する。"""
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now, audit):
            revision = _new_revision(relation_id, staff.id, data, now)
            ownership = _require_ownership(uow, staff, revision)
            revisions, stamp = _revisions_for_write(uow, staff.id, self._recorded_now(ownership))
            previous = _find(revisions, relation_id)
            self._ensure_same_kind(previous, revision)
            revision = replace(revision, recorded_at=stamp)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    def end(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str, end_date: date
    ) -> StaffRelationView:
        """旧記録と認証を保持したまま、対象の有効期間を終了する。"""
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now, audit):
            revisions, stamp = _revisions_for_write(uow, staff.id, now)
            relation = _find(revisions, relation_id)
            revision = relation.end(end_date, stamp)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    def change(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView:
        """変更日で旧期間を閉じ、新しい期間を同時に追加する。"""
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now, audit):
            revision = _new_revision(self._ids.new_id(), staff.id, data, now)
            ownership = _require_ownership(uow, staff, revision)
            revisions, stamp = _revisions_for_write(uow, staff.id, self._recorded_now(ownership))
            previous = _find(revisions, relation_id)
            self._ensure_same_kind(previous, revision)
            revision = replace(revision, recorded_at=stamp)
            uow.relations.append(previous.end(data.valid_from, stamp), audit)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    @staticmethod
    def _ensure_same_kind(previous: StaffRelation, revision: StaffRelation) -> None:
        if (previous.store_id is None) != (revision.store_id is None):
            raise ApplicationValidationError("所属契約と店舗配属の種類は変更できません。")
