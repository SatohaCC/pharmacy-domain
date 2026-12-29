"""スタッフの休業・復職の登録・参照サービス。"""

from collections.abc import Iterator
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
    RecordStaffReturnInput,
    StaffLeaveInput,
    StaffLeaveView,
    TenureBasisView,
)
from app.application.staff.ports import StaffLeaveFactory, StaffLeaveUnitOfWork
from app.application.staff.service import _require_admin, _require_staff, _require_vendor
from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.staff.entities import Staff, StaffLeaveRecord
from app.domain.staff.identifiers import StaffLeaveId
from app.domain.staff.services import assess_store_tenure
from app.domain.staff.value_objects import LeaveCategory
from app.domain.store.identifiers import StoreId


def _view(item: StaffLeaveRecord, audit: AuditMetadata) -> StaffLeaveView:
    """休業記録を公開表現へ変換する。"""
    if item.recorded_at is None:
        raise ApplicationValidationError("休業記録の記録日時が見つかりません。")
    return StaffLeaveView(
        id=item.id.value,
        staff_id=item.staff_id.value,
        category=item.category.value,
        store_id=item.store_id.value,
        start_date=item.start_date,
        end_date=item.end_date,
        return_date=item.return_date,
        return_store_id=item.return_store_id.value if item.return_store_id else None,
        recorded_at=item.recorded_at.value,
        recorded_by=audit.recorded_by,
    )


def _next_recorded_at(existing: tuple[StaffLeaveRecord, ...], now: AwareDatetime) -> AwareDatetime:
    """既存改訂より後の記録日時を採番する。"""
    recorded = max(
        (item.recorded_at.value for item in existing if item.recorded_at is not None),
        default=None,
    )
    if recorded is not None and recorded >= now.value:
        return AwareDatetime(recorded + timedelta(microseconds=1))
    return now


def _inclusive_days(start: date, end: date) -> int:
    """両端を含む日数を返す。"""
    if end < start:
        return 0
    return (end - start).days + 1


def _require_tenant_store(
    uow: StaffLeaveUnitOfWork,
    staff: Staff,
    store_id: StoreId,
    *,
    field: str,
) -> None:
    """対象店舗がスタッフ所属法人の店舗であることを検証する。"""
    if not uow.relations.ownership_periods(store_id, staff.corporation_id, None):
        raise ApplicationValidationError(
            "対象店舗は所属法人の店舗ではありません。",
            details={"field": field},
        )


def _assignment_days_at_store(
    uow: StaffLeaveUnitOfWork,
    staff: Staff,
    store_id: StoreId,
    *,
    until_before: date | None,
    from_on: date | None,
    as_of: date,
) -> int:
    """指定店舗の配属期間から集計対象の日数を数える。

    配属期間は半開区間 `[valid_from, valid_to)` として扱い、終了日は含めない。
    休業前の在籍期間は休業開始日より前の配属日から数え、
    復職後の在籍期間は復職日以降の配属日から基準日まで数える。
    重複する配属区間はマージしてから日数を集計する。
    """
    intervals: list[tuple[date, date]] = []
    for relation, _ in uow.relations.latest(staff.id, None):
        if relation.cancelled or relation.store_id != store_id:
            continue
        period_start = relation.period.valid_from
        period_end = (
            relation.period.valid_to - timedelta(days=1)
            if relation.period.valid_to is not None
            else as_of
        )
        if until_before is not None:
            period_end = min(period_end, until_before)
        if from_on is not None:
            period_start = max(period_start, from_on)
        if period_end > as_of:
            period_end = as_of
        if period_end >= period_start:
            intervals.append((period_start, period_end))
    intervals.sort()
    merged: list[tuple[date, date]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return sum(_inclusive_days(start, end) for start, end in merged)


class StaffLeaveService:
    """法人管理者とベンダー向けに休業・復職を管理する。

    休業登録・復職登録のいずれにおいても、勤務権限・操作権限・認証セッションを
    自動で変更しない。権限の付与・失効やセッション無効化は別操作の責務とし、
    このサービスは休業記録テーブルの追記と監査記録のみ行う。
    """

    def __init__(self, uow: StaffLeaveFactory, clock: Clock, ids: IdGenerator) -> None:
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
        as_vendor: bool,
    ) -> Iterator[tuple[StaffLeaveUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        """法人管理者またはベンダーの操作として認可し作業単位を返す。"""
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if as_vendor:
                    actor = _require_vendor(uow, actor_id, now)
                    if uow.staff.corporation_status(CorporationId(tenant_id)) is None:
                        raise ApplicationNotFoundError("対象法人が見つかりません。")
                    staff, _ = _require_staff(uow, tenant_id, staff_id)
                    yield uow, staff, now, AuditMetadata(recorded_by=actor.id.value)
                    return
                _require_admin(uow, actor_id, tenant_id, now)
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
                auditor = tenant_actor.id.value if tenant_actor is not None else actor_id
                yield uow, staff, now, AuditMetadata(recorded_by=auditor)
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _cutoff(self, recorded_as_of: datetime | None) -> AwareDatetime | None:
        """記録時点の指定をUTCへ正規化する。"""
        if recorded_as_of is None:
            return None
        try:
            return AwareDatetime(recorded_as_of.astimezone(UTC))
        except OverflowError as exc:
            raise ApplicationValidationError(
                "記録時点を UTC で表現できる範囲で指定してください。",
                details={"field": "recorded_as_of"},
            ) from exc

    def _list(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        recorded_as_of: datetime | None,
        as_vendor: bool,
    ) -> tuple[StaffLeaveView, ...]:
        """休業・復職記録の一覧を取得する。"""
        with self._authorized(actor_id, tenant_id, staff_id, as_vendor=as_vendor) as (
            uow,
            staff,
            _,
            _,
        ):
            cutoff = self._cutoff(recorded_as_of)
            rows = uow.staff_leave.latest(staff.id, cutoff)
            return tuple(
                _view(row.aggregate, row.audit_for(row.aggregate.recorded_at))
                for row in rows
                if row.aggregate.recorded_at is not None
            )

    def _save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: StaffLeaveInput,
        *,
        as_vendor: bool,
    ) -> StaffLeaveView:
        """休業を新規登録する。権限・セッションには触れない。"""
        with self._authorized(actor_id, tenant_id, staff_id, as_vendor=as_vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
            store = StoreId.parse(data.store_id)
            _require_tenant_store(uow, staff, store, field="store_id")
            latest = uow.staff_leave.latest(staff.id, None)
            existing = tuple(item.aggregate for item in latest)
            stamp = _next_recorded_at(existing, now)
            item = StaffLeaveRecord(
                id=StaffLeaveId(self._ids.new_id()),
                staff_id=staff.id,
                category=LeaveCategory(data.category),
                store_id=store,
                start_date=data.start_date,
                end_date=data.end_date,
                recorded_at=stamp,
            )
            for other in existing:
                if item.conflicts_with(other):
                    raise ApplicationConflictError("登録済みの休業期間と重なるため登録できません。")
            uow.set_audit(audit)
            uow.staff_leave.append(item)
            uow.commit()
            return _view(item, audit)

    def _return(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: RecordStaffReturnInput,
        *,
        as_vendor: bool,
    ) -> StaffLeaveView:
        """復職を記録する。勤務権限・操作権限・認証セッションを自動で復活させない。"""
        with self._authorized(actor_id, tenant_id, staff_id, as_vendor=as_vendor) as (
            uow,
            staff,
            now,
            audit,
        ):
            return_store = StoreId.parse(data.return_store_id)
            _require_tenant_store(uow, staff, return_store, field="return_store_id")
            latest = uow.staff_leave.latest(staff.id, None)
            existing = tuple(item.aggregate for item in latest)
            target = next(
                (item for item in existing if item.id == StaffLeaveId.parse(record_id)),
                None,
            )
            if target is None:
                raise ApplicationNotFoundError("休業記録が見つかりません。")
            stamp = _next_recorded_at(existing, now)
            updated = replace(
                target.record_return(data.return_date, return_store),
                recorded_at=stamp,
            )
            for other in existing:
                if updated.conflicts_with(other):
                    raise ApplicationConflictError(
                        "登録済みの休業期間と重なるため復職を記録できません。"
                    )
            uow.set_audit(audit)
            uow.staff_leave.append(updated)
            uow.commit()
            return _view(updated, audit)

    def _tenure(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        store_id: str,
        as_of: date | None,
        *,
        as_vendor: bool,
    ) -> TenureBasisView:
        """店舗別の合算在籍期間と算定根拠を返す。"""
        with self._authorized(actor_id, tenant_id, staff_id, as_vendor=as_vendor) as (
            uow,
            staff,
            now,
            _,
        ):
            basis_date = as_of or now.value.astimezone(JAPAN_TIME).date()
            store = StoreId.parse(store_id)
            _require_tenant_store(uow, staff, store, field="store_id")
            records = tuple(item.aggregate for item in uow.staff_leave.latest(staff.id, None))
            relevant = sorted(
                (item for item in records if item.start_date <= basis_date),
                key=lambda item: item.start_date,
            )
            if not relevant:
                post_days = _assignment_days_at_store(
                    uow,
                    staff,
                    store,
                    until_before=None,
                    from_on=None,
                    as_of=basis_date,
                )
                return TenureBasisView(
                    store_id=store.value,
                    pre_leave_days=0,
                    post_return_days=post_days,
                    combined_days=post_days,
                    carried_over=False,
                    basis=(
                        f"休業記録がないため、対象店舗の通常在籍期間（{post_days}日）を算定しました。"
                    ),
                )

            pending = next(
                (
                    item
                    for item in relevant
                    if item.return_date is None or item.return_date > basis_date
                ),
                None,
            )
            if pending is not None:
                pre_days = _assignment_days_at_store(
                    uow,
                    staff,
                    store,
                    until_before=pending.start_date - timedelta(days=1),
                    from_on=None,
                    as_of=basis_date,
                )
                # 基準日より後の復職予定は復職扱いにせず、未復職として投影する。
                projected = replace(pending, return_date=None, return_store_id=None)
                assessed = assess_store_tenure((projected,), store, pre_days, 0)
                return TenureBasisView(
                    store_id=store.value,
                    pre_leave_days=assessed.pre_leave_days,
                    post_return_days=assessed.post_return_days,
                    combined_days=assessed.combined_days,
                    carried_over=assessed.carried_over,
                    basis=assessed.basis,
                )

            last = relevant[-1]
            if not last.carries_over_tenure_to(store):
                assert last.return_date is not None
                # 別店舗へ復職した後に対象店舗へ移ってきた場合も、復職日以降の
                # 対象店舗での配属日数を復職後の在籍期間として集計する。
                post_days = _assignment_days_at_store(
                    uow,
                    staff,
                    store,
                    until_before=None,
                    from_on=last.return_date,
                    as_of=basis_date,
                )
                assessed = assess_store_tenure((last,), store, 0, post_days)
                return TenureBasisView(
                    store_id=store.value,
                    pre_leave_days=assessed.pre_leave_days,
                    post_return_days=assessed.post_return_days,
                    combined_days=assessed.combined_days,
                    carried_over=assessed.carried_over,
                    basis=assessed.basis,
                )

            # 同一店舗への復職が連続している区間の起点と途切れ（別店舗復職）を特定する。
            chain: list[StaffLeaveRecord] = []
            reset_from: date | None = None
            for item in reversed(relevant):
                if item.carries_over_tenure_to(store):
                    chain.append(item)
                else:
                    reset_from = item.return_date
                    break
            chain.reverse()
            pre_days = _assignment_days_at_store(
                uow,
                staff,
                store,
                until_before=chain[0].start_date - timedelta(days=1),
                from_on=reset_from,
                as_of=basis_date,
            )
            for idx in range(len(chain) - 1):
                prev_return = chain[idx].return_date
                next_start = chain[idx + 1].start_date
                if prev_return is not None:
                    pre_days += _assignment_days_at_store(
                        uow,
                        staff,
                        store,
                        until_before=next_start - timedelta(days=1),
                        from_on=prev_return,
                        as_of=basis_date,
                    )
            assert last.return_date is not None
            post_days = _assignment_days_at_store(
                uow,
                staff,
                store,
                until_before=None,
                from_on=last.return_date,
                as_of=basis_date,
            )
            assessed = assess_store_tenure(tuple(chain), store, pre_days, post_days)
            return TenureBasisView(
                store_id=store.value,
                pre_leave_days=assessed.pre_leave_days,
                post_return_days=assessed.post_return_days,
                combined_days=assessed.combined_days,
                carried_over=assessed.carried_over,
                basis=assessed.basis,
            )

    def list_records(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StaffLeaveView, ...]:
        """スタッフの休業・復職記録を一覧取得する。"""
        return self._list(
            actor_id, tenant_id, staff_id, recorded_as_of=recorded_as_of, as_vendor=False
        )

    def register_leave(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffLeaveInput
    ) -> StaffLeaveView:
        """休業を新規登録する。"""
        return self._save(actor_id, tenant_id, staff_id, data, as_vendor=False)

    def record_return(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: RecordStaffReturnInput,
    ) -> StaffLeaveView:
        """復職を記録する。"""
        return self._return(actor_id, tenant_id, staff_id, record_id, data, as_vendor=False)

    def get_tenure_basis(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        store_id: str,
        as_of: date | None = None,
    ) -> TenureBasisView:
        """店舗別の合算在籍期間と算定根拠を参照する。"""
        return self._tenure(actor_id, tenant_id, staff_id, store_id, as_of, as_vendor=False)

    def list_vendor_records(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        *,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StaffLeaveView, ...]:
        """ベンダーが対象法人の休業・復職記録を一覧取得する。"""
        return self._list(
            actor_id,
            corporation_id,
            staff_id,
            recorded_as_of=recorded_as_of,
            as_vendor=True,
        )

    def register_vendor_leave(
        self, actor_id: str, corporation_id: str, staff_id: str, data: StaffLeaveInput
    ) -> StaffLeaveView:
        """ベンダーが対象法人の休業を登録する。"""
        return self._save(actor_id, corporation_id, staff_id, data, as_vendor=True)

    def record_vendor_return(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        record_id: str,
        data: RecordStaffReturnInput,
    ) -> StaffLeaveView:
        """ベンダーが対象法人の復職を記録する。"""
        return self._return(actor_id, corporation_id, staff_id, record_id, data, as_vendor=True)

    def get_vendor_tenure_basis(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        store_id: str,
        as_of: date | None = None,
    ) -> TenureBasisView:
        """ベンダーが対象法人の店舗別合算在籍期間と算定根拠を参照する。"""
        return self._tenure(actor_id, corporation_id, staff_id, store_id, as_of, as_vendor=True)
