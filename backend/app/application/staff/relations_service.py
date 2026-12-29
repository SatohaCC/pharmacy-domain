"""法人管理者による期間付きの所属契約と店舗配属の管理。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    StaffRelationHistoryView,
    StaffRelationInput,
    StaffRelationView,
)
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
from app.domain.staff.entities import Staff, StaffRelation
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffRelationLabel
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
        cancelled=relation.cancelled,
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


def _ensure_not_cancelled(relation: StaffRelation) -> None:
    if relation.cancelled:
        raise ApplicationConflictError("取消済みの所属・配属は変更できません。")


def _ensure_assignment(relation: StaffRelation) -> None:
    """ベンダー向けの対象は店舗配属だけとし、雇用契約の存在を開示しない。"""
    if relation.store_id is None:
        raise ApplicationNotFoundError("所属契約または店舗配属が見つかりません。")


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
                if not relation.cancelled
                and relation.period.contains(as_of)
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
        return self._correct(actor_id, tenant_id, staff_id, relation_id, data, vendor=False)

    def correct_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView:
        """ベンダーが選択した法人の店舗配属の記載を訂正する。記録者はベンダーとなる。"""
        if data.store_id is None:
            raise ApplicationValidationError("配属先の店舗が必要です。")
        return self._correct(actor_id, corporation_id, staff_id, relation_id, data, vendor=True)

    def _correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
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
            revisions, _ = _revisions_for_write(uow, staff.id, now)
            previous = _find(revisions, relation_id)
            if vendor:
                _ensure_assignment(previous)
            _ensure_not_cancelled(previous)
            revision = _new_revision(relation_id, staff.id, data, now)
            ownership = _require_ownership(uow, staff, revision)
            _, stamp = _revisions_for_write(uow, staff.id, self._recorded_now(ownership))
            self._ensure_same_kind(previous, revision)
            revision = replace(revision, recorded_at=stamp)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    def end(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str, end_date: date
    ) -> StaffRelationView:
        """旧記録と認証を保持したまま、対象の有効期間を終了する。"""
        return self._end(actor_id, tenant_id, staff_id, relation_id, end_date, vendor=False)

    def end_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        end_date: date,
    ) -> StaffRelationView:
        """ベンダーが選択した法人の店舗配属の有効期間を終了する。記録者はベンダーとなる。"""
        return self._end(actor_id, corporation_id, staff_id, relation_id, end_date, vendor=True)

    def _end(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        end_date: date,
        *,
        vendor: bool,
    ) -> StaffRelationView:
        with self._authorized(actor_id, tenant_id, staff_id, vendor=vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
            revisions, stamp = _revisions_for_write(uow, staff.id, now)
            relation = _find(revisions, relation_id)
            if vendor:
                _ensure_assignment(relation)
            _ensure_not_cancelled(relation)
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
        return self._change(actor_id, tenant_id, staff_id, relation_id, data, vendor=False)

    def change_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView:
        """ベンダーが選択した法人の店舗配属を異動として切り替える。記録者はベンダーとなる。"""
        if data.store_id is None:
            raise ApplicationValidationError("配属先の店舗が必要です。")
        return self._change(actor_id, corporation_id, staff_id, relation_id, data, vendor=True)

    def _change(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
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
            revisions, _ = _revisions_for_write(uow, staff.id, now)
            previous = _find(revisions, relation_id)
            if vendor:
                _ensure_assignment(previous)
            _ensure_not_cancelled(previous)
            revision = _new_revision(self._ids.new_id(), staff.id, data, now)
            ownership = _require_ownership(uow, staff, revision)
            _, stamp = _revisions_for_write(uow, staff.id, self._recorded_now(ownership))
            self._ensure_same_kind(previous, revision)
            revision = replace(revision, recorded_at=stamp)
            uow.relations.append(previous.end(data.valid_from, stamp), audit)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    def cancel_relation(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str
    ) -> StaffRelationView:
        """対象配属だけを取消し、他の配属（異動元の終了など）には影響させない。"""
        return self._cancel(actor_id, tenant_id, staff_id, relation_id, vendor=False)

    def cancel_vendor_assignment(
        self, actor_id: str, corporation_id: str, staff_id: str, relation_id: str
    ) -> StaffRelationView:
        """ベンダーが選択した法人の店舗配属だけを取り消す。記録者はベンダーとなる。"""
        return self._cancel(actor_id, corporation_id, staff_id, relation_id, vendor=True)

    def _cancel(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        *,
        vendor: bool,
    ) -> StaffRelationView:
        with self._authorized(actor_id, tenant_id, staff_id, vendor=vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
            revisions, stamp = _revisions_for_write(uow, staff.id, now)
            relation = _find(revisions, relation_id)
            if vendor:
                _ensure_assignment(relation)
            revision = relation.cancel(stamp)
            uow.relations.append(revision, audit)
            uow.commit()
            return _view(revision, audit)

    def list_relation_revisions(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str
    ) -> tuple[StaffRelationView, ...]:
        """対象配属の全改訂を記録日時順に返す。"""
        return self._list_revisions(actor_id, tenant_id, staff_id, relation_id, vendor=False)

    def list_vendor_assignment_revisions(
        self, actor_id: str, corporation_id: str, staff_id: str, relation_id: str
    ) -> tuple[StaffRelationView, ...]:
        """ベンダーが選択した法人の店舗配属の全改訂を記録日時順に返す。"""
        return self._list_revisions(actor_id, corporation_id, staff_id, relation_id, vendor=True)

    def _list_revisions(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        *,
        vendor: bool,
    ) -> tuple[StaffRelationView, ...]:
        with self._authorized(
            actor_id, tenant_id, staff_id, vendor=vendor, allow_viewer=not vendor
        ) as (
            uow,
            staff,
            _,
            _,
        ):
            found = [
                (relation, audit)
                for relation, audit in uow.relations.all_revisions(staff.id, None)
                if relation.id == relation_id
            ]
            if not found or (vendor and any(relation.store_id is None for relation, _ in found)):
                raise ApplicationNotFoundError("所属契約または店舗配属が見つかりません。")
            return tuple(_view(relation, audit) for relation, audit in found)

    def list_relation_history(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        kind: Literal["assignment", "contract"] | None,
        include_cancelled: bool,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationHistoryView, ...]:
        """記録時点の版を確定してから取消・実効終了日を判定し、全期間を返す。"""
        return self._list_history(
            actor_id, tenant_id, staff_id, kind, include_cancelled, recorded_as_of, vendor=False
        )

    def list_vendor_assignment_history(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        kind: Literal["assignment", "contract"] | None,
        include_cancelled: bool,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationHistoryView, ...]:
        """ベンダーが選択した法人の店舗配属だけを、法人向けと同じ契約で全期間返す。"""
        return self._list_history(
            actor_id,
            corporation_id,
            staff_id,
            kind,
            include_cancelled,
            recorded_as_of,
            vendor=True,
        )

    def _list_history(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        kind: Literal["assignment", "contract"] | None,
        include_cancelled: bool,
        recorded_as_of: datetime | None,
        *,
        vendor: bool,
    ) -> tuple[StaffRelationHistoryView, ...]:
        cutoff = _recorded_cutoff(recorded_as_of)
        with self._authorized(
            actor_id, tenant_id, staff_id, vendor=vendor, allow_viewer=not vendor
        ) as (
            uow,
            staff,
            _,
            _,
        ):
            grouped: dict[str, list[tuple[StaffRelation, AuditMetadata]]] = {}
            for relation, audit in uow.relations.all_revisions(staff.id, cutoff):
                grouped.setdefault(relation.id, []).append((relation, audit))

            ownership_cache: dict[
                StoreId, tuple[tuple[EffectiveDateRange, AwareDatetime], ...]
            ] = {}
            name_cache: dict[tuple[StoreId, date], str | None] = {}
            views: list[StaffRelationHistoryView] = []
            for revisions in grouped.values():
                latest, audit = revisions[-1]
                is_assignment = latest.store_id is not None
                if kind == "assignment" and not is_assignment:
                    continue
                if kind == "contract" and is_assignment:
                    continue
                if vendor and not is_assignment:
                    continue
                if latest.cancelled and not include_cancelled:
                    continue
                effective_valid_to = latest.period.valid_to
                store_name: str | None = None
                if latest.store_id is not None:
                    if latest.store_id not in ownership_cache:
                        ownership_cache[latest.store_id] = uow.relations.ownership_periods(
                            latest.store_id, staff.corporation_id, cutoff
                        )
                    containing = next(
                        (
                            period
                            for period, _ in ownership_cache[latest.store_id]
                            if period.contains(latest.period.valid_from)
                        ),
                        None,
                    )
                    if containing is None:
                        # 開始日を含む所属期間が無い配属は実効期間を持たない
                        effective_valid_to = latest.period.valid_from
                    else:
                        candidates = [
                            value
                            for value in (latest.period.valid_to, containing.valid_to)
                            if value is not None
                        ]
                        effective_valid_to = min(candidates) if candidates else None
                        name_key = (latest.store_id, latest.period.valid_from)
                        if name_key not in name_cache:
                            name_cache[name_key] = uow.relations.store_name_at(
                                latest.store_id,
                                staff.corporation_id,
                                latest.period.valid_from,
                                cutoff,
                            )
                        store_name = name_cache[name_key]
                views.append(
                    StaffRelationHistoryView(
                        latest.id,
                        latest.category.value,
                        latest.period.valid_from,
                        latest.period.valid_to,
                        effective_valid_to,
                        latest.recorded_at.value,
                        audit.recorded_by,
                        latest.store_id.value if latest.store_id else None,
                        store_name,
                        latest.cancelled,
                        len(revisions),
                    )
                )
            views.sort(key=lambda view: (view.valid_from, view.id))
            return tuple(views)

    @staticmethod
    def _ensure_same_kind(previous: StaffRelation, revision: StaffRelation) -> None:
        if (previous.store_id is None) != (revision.store_id is None):
            raise ApplicationValidationError("所属契約と店舗配属の種類は変更できません。")
