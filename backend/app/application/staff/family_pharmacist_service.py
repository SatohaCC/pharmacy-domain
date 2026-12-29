"""かかりつけ薬剤師要件の評価・確定・参照サービス。"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, cast

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    FamilyPharmacistAssessInput,
    FamilyPharmacistAssessmentView,
    StoredFamilyPharmacistAssessment,
)

if TYPE_CHECKING:
    from app.application.staff.contracts import (
        MissingFamilyPharmacistPersonRequirementLiteral,
        MissingFamilyPharmacistStoreRequirementLiteral,
    )
from app.application.staff.ports import (
    StaffFamilyPharmacistFactory,
    StaffFamilyPharmacistUnitOfWork,
)
from app.application.staff.service import _require_staff, _require_vendor
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import Staff
from app.domain.staff.family_pharmacist_assessment import (
    FamilyPharmacistAssessment,
    FamilyPharmacistRequirementInput,
)
from app.domain.staff.identifiers import FamilyPharmacistAssessmentId
from app.domain.staff.leave import StaffLeaveRecord, assess_store_tenure
from app.domain.staff.professional_development import (
    DevelopmentCategory,
    VerificationStatus,
)
from app.domain.staff.services import net_work_microseconds
from app.domain.staff.value_objects import WorkSpan
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import JAPAN_TIME

_MICROSECONDS_PER_HOUR = Decimal(3_600_000_000)
_DAYS_PER_YEAR = Decimal(365)


def _restore_assessment(
    stored: StoredFamilyPharmacistAssessment,
) -> FamilyPharmacistAssessment:
    """永続化された入力からドメインの評価を復元する。"""
    requirement_input = FamilyPharmacistRequirementInput(
        weekly_hours=stored.weekly_hours,
        as_of=stored.as_of,
        store_tenure_start=stored.store_tenure_start,
        experience_years=stored.experience_years,
        certified_pharmacist_verified=stored.certified_pharmacist_verified,
        community_activity_verified=stored.community_activity_verified,
        full_time_average_tenure_years=stored.full_time_average_tenure_years,
        managing_pharmacist_tenure_years=stored.managing_pharmacist_tenure_years,
        unverified_evidence_ids=stored.unverified_evidence_ids,
    )
    assessment = FamilyPharmacistAssessment.assess(
        id=FamilyPharmacistAssessmentId.parse(stored.id),
        requirement_input=requirement_input,
    )
    if stored.finalized:
        assessment = assessment.finalize()
    return assessment


def _view(stored: StoredFamilyPharmacistAssessment) -> FamilyPharmacistAssessmentView:
    """永続化された評価を公開表現へ変換する。"""
    return FamilyPharmacistAssessmentView(
        id=stored.id,
        staff_id=stored.staff_id,
        store_id=stored.store_id,
        as_of=stored.as_of,
        weekly_hours=stored.weekly_hours,
        store_tenure_start=stored.store_tenure_start,
        experience_years=stored.experience_years,
        certified_pharmacist_verified=stored.certified_pharmacist_verified,
        community_activity_verified=stored.community_activity_verified,
        full_time_average_tenure_years=stored.full_time_average_tenure_years,
        managing_pharmacist_tenure_years=stored.managing_pharmacist_tenure_years,
        person_missing=cast(
            "tuple[MissingFamilyPharmacistPersonRequirementLiteral, ...]",
            stored.person_missing,
        ),
        store_missing=cast(
            "tuple[MissingFamilyPharmacistStoreRequirementLiteral, ...]",
            stored.store_missing,
        ),
        unverified_evidence_ids=stored.unverified_evidence_ids,
        tenure_basis=stored.tenure_basis,
        finalized=stored.finalized,
        recorded_at=stored.recorded_at,
        recorded_by=stored.recorded_by,
    )


def _next_recorded_at(
    existing: tuple[StoredFamilyPharmacistAssessment, ...], now: AwareDatetime
) -> datetime:
    """同一評価の既存改訂より後の記録日時を採番する。"""
    recorded = max(
        (item.recorded_at for item in existing),
        default=None,
    )
    if recorded is not None and recorded >= now.value:
        return recorded + timedelta(microseconds=1)
    return now.value


def _inclusive_days(start: date, end: date) -> int:
    """両端を含む日数を返す。"""
    if end < start:
        return 0
    return (end - start).days + 1


def _assigned_days(
    uow: StaffFamilyPharmacistUnitOfWork,
    staff: Staff,
    store_id: StoreId,
    *,
    until_before: date | None,
    from_on: date | None,
    as_of: date,
) -> int:
    """指定店舗の配属期間から集計対象の日数を数える。

    配属期間は半開区間 `[valid_from, valid_to)` として扱い、終了日は含めない。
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


def _effective_tenure_days(
    uow: StaffFamilyPharmacistUnitOfWork,
    staff: Staff,
    store_id: StoreId,
    as_of: date,
) -> tuple[int, str]:
    """休業前後の合算を反映した実効在籍日数と算定根拠を返す。

    休業記録がない場合は通常の配属日数を返し、ある場合は #475 の合算判定
    （同一店舗復職は休業前後を合算、別店舗復職は復職後のみ、復職未登録は合算を確定しない）
    に従って実効日数を求める。
    """
    records = sorted(
        (
            item.aggregate
            for item in uow.staff_leave.latest(staff.id, None)
            if item.aggregate.start_date <= as_of
        ),
        key=lambda item: item.start_date,
    )
    if not records:
        days = _assigned_days(uow, staff, store_id, until_before=None, from_on=None, as_of=as_of)
        return days, (f"休業記録がないため、対象店舗の通常在籍期間（{days}日）を算定しました。")
    pending = next(
        (item for item in records if item.return_date is None or item.return_date > as_of),
        None,
    )
    if pending is not None:
        pre_days = _assigned_days(
            uow,
            staff,
            store_id,
            until_before=pending.start_date - timedelta(days=1),
            from_on=None,
            as_of=as_of,
        )
        # 基準日より後の復職予定は復職扱いにせず、未復職として投影する。
        projected = replace(pending, return_date=None, return_store_id=None)
        assessed = assess_store_tenure((projected,), store_id, pre_days, 0)
        return assessed.combined_days, assessed.basis
    last = records[-1]
    if not last.carries_over_tenure_to(store_id):
        # 別店舗へ復職した後に対象店舗へ移ってきた場合も、復職日以降の
        # 対象店舗での配属日数を復職後の在籍期間として集計する。
        post_days = _assigned_days(
            uow,
            staff,
            store_id,
            until_before=None,
            from_on=last.return_date,
            as_of=as_of,
        )
        assessed = assess_store_tenure((last,), store_id, 0, post_days)
        return assessed.combined_days, assessed.basis
    chain: list[StaffLeaveRecord] = []
    reset_from: date | None = None
    for item in reversed(records):
        if item.carries_over_tenure_to(store_id):
            chain.append(item)
        else:
            reset_from = item.return_date
            break
    chain.reverse()
    pre_days = _assigned_days(
        uow,
        staff,
        store_id,
        until_before=chain[0].start_date - timedelta(days=1),
        from_on=reset_from,
        as_of=as_of,
    )
    for index in range(len(chain) - 1):
        prev_return = chain[index].return_date
        next_start = chain[index + 1].start_date
        if prev_return is not None:
            pre_days += _assigned_days(
                uow,
                staff,
                store_id,
                until_before=next_start - timedelta(days=1),
                from_on=prev_return,
                as_of=as_of,
            )
    post_days = _assigned_days(
        uow,
        staff,
        store_id,
        until_before=None,
        from_on=chain[-1].return_date,
        as_of=as_of,
    )
    assessed = assess_store_tenure(tuple(chain), store_id, pre_days, post_days)
    return assessed.combined_days, assessed.basis


def _weekly_hours(
    uow: StaffFamilyPharmacistUnitOfWork,
    staff: Staff,
    store_id: StoreId,
    as_of: date,
    now: AwareDatetime,
) -> Decimal:
    """基準日を含む直近7日間の確認済み勤務実績から週勤務時間を算出する。

    予定は除外し、対象期間と重なる確認済みの実績だけを休憩控除後の正味時間で合算する。
    """
    start_day = as_of - timedelta(days=6)
    period = WorkSpan(
        datetime.combine(start_day, time.min, tzinfo=JAPAN_TIME),
        datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=JAPAN_TIME),
    )
    records = uow.attendance.confirmed_at_store(staff.corporation_id, store_id, period, now)
    total_microseconds = sum(
        net_work_microseconds(record, period) for record in records if record.staff_id == staff.id
    )
    if total_microseconds <= 0:
        return Decimal(0)
    return Decimal(total_microseconds) / _MICROSECONDS_PER_HOUR


def _require_tenant_store(
    uow: StaffFamilyPharmacistUnitOfWork,
    staff: Staff,
    store_id: StoreId,
) -> None:
    """対象店舗がスタッフ所属法人の店舗であることを検証する。"""
    if not uow.relations.ownership_periods(store_id, staff.corporation_id, None):
        raise ApplicationValidationError(
            "対象店舗は所属法人の店舗ではありません。",
            details={"field": "store_id"},
        )


def _assigned_store_ids_today(
    uow: StaffFamilyPharmacistUnitOfWork, staff: Staff, today: date
) -> set[StoreId]:
    """対象スタッフが基準日に配属されている店舗の集合を返す。"""
    return {
        relation.store_id
        for relation, _ in uow.relations.latest(staff.id, None)
        if (
            not relation.cancelled
            and relation.store_id is not None
            and relation.period.contains(today)
        )
    }


class StaffFamilyPharmacistService:
    """かかりつけ薬剤師要件の評価・確定・参照を管理する。"""

    def __init__(self, uow: StaffFamilyPharmacistFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def _administered_store_ids(
        self,
        uow: StaffFamilyPharmacistUnitOfWork,
        parsed_tenant: TenantId,
        tenant_actor_id: UserId,
        staff: Staff,
        now: AwareDatetime,
    ) -> set[StoreId]:
        """操作者が店舗管理者として担当する店舗の集合を返す（利用停止時は拒否する）。"""
        actor_staff = uow.staff.get_by_user(CorporationId(parsed_tenant.value), tenant_actor_id)
        if actor_staff is None:
            return set()
        if not actor_staff.active:
            raise ApplicationAuthorizationError("利用停止中のアカウントでは操作できません。")
        today = now.value.astimezone(JAPAN_TIME).date()
        assigned = _assigned_store_ids_today(uow, staff, today)
        return {
            store_id
            for store_id in assigned
            if uow.tenant_access.get_active_store_admin(parsed_tenant, tenant_actor_id, store_id)
            is not None
        }

    def _tenant_read_scope(
        self,
        uow: StaffFamilyPharmacistUnitOfWork,
        tenant_id: str,
        actor_id: str,
        staff: Staff,
        now: AwareDatetime,
        *,
        include_viewer: bool = True,
    ) -> tuple[bool, set[StoreId]]:
        """スコープを返す（法人管理者は無制限、店舗管理者は担当店舗のみ）。

        参照時は法人一般者も無制限とする。確定など書込時は閲覧者を無制限にせず、
        店舗管理者としての担当店舗判定へ落とす。
        """
        parsed_tenant = TenantId.parse(tenant_id)
        scope = AuthScope.tenant(parsed_tenant)
        tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
        if tenant_actor is None:
            return False, set()
        roles = {
            role.role
            for role in uow.role_assignments.list_active_for_user(tenant_actor.id, now)
            if role.scope == scope
        }
        if RoleName.TENANT_ADMIN in roles or (include_viewer and RoleName.TENANT_VIEWER in roles):
            return True, set()
        return False, self._administered_store_ids(uow, parsed_tenant, tenant_actor.id, staff, now)

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        allow_viewer: bool,
        allow_write: bool,
        target_store_id: StoreId | None,
        as_vendor: bool,
    ) -> Iterator[tuple[StaffFamilyPharmacistUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        """法人管理者・担当店舗の店舗管理者（書込時）として認可し作業単位を返す。

        参照時は法人管理者・法人一般者・担当店舗の店舗管理者に加え、
        ベンダーを対象法人の参照専用として許可する。
        権限外店舗の操作は拒否し、一般スタッフ・他法人は対象外として扱う。
        """
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if as_vendor:
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "ベンダーは要件評価を参照のみ利用できます。"
                        )
                    actor = _require_vendor(uow, actor_id, now)
                    if uow.staff.corporation_status(CorporationId(tenant_id)) is None:
                        raise ApplicationNotFoundError("対象法人が見つかりません。")
                    staff, _ = _require_staff(uow, tenant_id, staff_id)
                    yield uow, staff, now, AuditMetadata(recorded_by=actor.id.value)
                    return
                parsed_tenant = TenantId.parse(tenant_id)
                scope = AuthScope.tenant(parsed_tenant)
                tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
                if (
                    tenant_actor is None
                    or not tenant_actor.is_active_at(now)
                    or tenant_actor.affiliation != scope
                ):
                    raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
                roles = {
                    role.role
                    for role in uow.role_assignments.list_active_for_user(tenant_actor.id, now)
                    if role.scope == scope
                }
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                if RoleName.TENANT_ADMIN in roles:
                    yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if allow_viewer and RoleName.TENANT_VIEWER in roles:
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "閲覧専用アカウントは要件評価の確定操作を実行できません。"
                        )
                    yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                administered = self._administered_store_ids(
                    uow, parsed_tenant, tenant_actor.id, staff, now
                )
                if administered:
                    if target_store_id is not None and target_store_id not in administered:
                        raise ApplicationAuthorizationError(
                            "担当外の店舗スタッフは評価・確定できません。"
                        )
                    yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                raise ApplicationAuthorizationError(
                    "対象スタッフの要件評価を操作する権限がありません。"
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _build_requirement_input(
        self,
        uow: StaffFamilyPharmacistUnitOfWork,
        staff: Staff,
        store: StoreId,
        as_of: date,
        now: AwareDatetime,
    ) -> tuple[FamilyPharmacistRequirementInput, str]:
        """勤務実績・資格・在籍・自己研鑽実績から確認済みの評価入力を組み立てる。"""
        weekly = _weekly_hours(uow, staff, store, as_of, now)
        effective_days, tenure_basis = _effective_tenure_days(uow, staff, store, as_of)
        store_tenure_start = as_of - timedelta(days=max(effective_days, 1) - 1)
        experience = max(
            (
                row.aggregate.experience_years
                for row in uow.qualifications.latest(staff.id, None)
                if row.aggregate.kind.value == "薬剤師" and row.aggregate.period.contains(as_of)
            ),
            default=Decimal(0),
        )
        developments = tuple(
            row.aggregate for row in uow.professional_development.latest(staff.id, None)
        )
        certified = any(
            item.category == DevelopmentCategory.CERTIFICATION_RENEWAL
            and item.is_verified_at(as_of)
            for item in developments
        )
        community = any(
            item.category == DevelopmentCategory.COMMUNITY_ACTIVITY and item.is_verified_at(as_of)
            for item in developments
        )
        unverified_ids = tuple(
            sorted(
                {
                    item.id
                    for item in developments
                    if item.category
                    in (
                        DevelopmentCategory.CERTIFICATION_RENEWAL,
                        DevelopmentCategory.COMMUNITY_ACTIVITY,
                    )
                    and item.verification_status != VerificationStatus.VERIFIED
                    and item.period.contains(as_of)
                }
            )
        )
        full_time_average_years = self._full_time_average_tenure_years(
            uow, staff.corporation_id, store, as_of
        )
        managing_years = self._managing_pharmacist_tenure_years(uow, store, as_of)
        return (
            FamilyPharmacistRequirementInput(
                weekly_hours=weekly,
                as_of=as_of,
                store_tenure_start=store_tenure_start,
                experience_years=experience,
                certified_pharmacist_verified=certified,
                community_activity_verified=community,
                full_time_average_tenure_years=full_time_average_years,
                managing_pharmacist_tenure_years=managing_years,
                unverified_evidence_ids=unverified_ids,
            ),
            tenure_basis,
        )

    def _full_time_average_tenure_years(
        self,
        uow: StaffFamilyPharmacistUnitOfWork,
        corporation_id: CorporationId,
        store: StoreId,
        as_of: date,
    ) -> Decimal:
        """基準日に配属中の店舗所属者の実効在籍期間の平均年数を返す。"""
        members = uow.staff.list_for(corporation_id)
        years: list[Decimal] = []
        for member in members:
            assigned = _assigned_store_ids_today(uow, member, as_of)
            if store not in assigned:
                continue
            days, _ = _effective_tenure_days(uow, member, store, as_of)
            years.append(Decimal(days) / _DAYS_PER_YEAR)
        if not years:
            return Decimal(0)
        return sum(years, Decimal(0)) / Decimal(len(years))

    def _managing_pharmacist_tenure_years(
        self,
        uow: StaffFamilyPharmacistUnitOfWork,
        store: StoreId,
        as_of: date,
    ) -> Decimal:
        """基準日時点の管理薬剤師就任の在籍年数を返す（不在なら0年）。"""
        candidates = [
            row.aggregate
            for row in uow.appointments.latest_for_store(store, None)
            if row.aggregate.period.valid_from <= as_of
            and (row.aggregate.period.valid_to is None or row.aggregate.period.valid_to > as_of)
        ]
        if not candidates:
            return Decimal(0)
        latest = max(candidates, key=lambda item: item.recorded_at.value)
        days = (as_of - latest.tenure.valid_from).days
        if days < 0:
            return Decimal(0)
        return Decimal(days) / _DAYS_PER_YEAR

    def assess(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: FamilyPharmacistAssessInput,
    ) -> FamilyPharmacistAssessmentView:
        """要件を自動評価し、本人・店舗・未確認根拠を分けて保存する。"""
        try:
            store = StoreId.parse(data.store_id)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_viewer=False,
            allow_write=True,
            target_store_id=store,
            as_vendor=False,
        ) as (uow, staff, now, audit):
            _require_tenant_store(uow, staff, store)
            requirement_input, tenure_basis = self._build_requirement_input(
                uow, staff, store, data.as_of, now
            )
            assessment = FamilyPharmacistAssessment.assess(
                id=FamilyPharmacistAssessmentId(self._ids.new_id()),
                requirement_input=requirement_input,
            )
            stored = StoredFamilyPharmacistAssessment(
                id=assessment.id.value,
                staff_id=staff.id.value,
                store_id=store.value,
                as_of=data.as_of,
                weekly_hours=requirement_input.weekly_hours,
                store_tenure_start=requirement_input.store_tenure_start,
                experience_years=requirement_input.experience_years,
                certified_pharmacist_verified=(requirement_input.certified_pharmacist_verified),
                community_activity_verified=requirement_input.community_activity_verified,
                full_time_average_tenure_years=(requirement_input.full_time_average_tenure_years),
                managing_pharmacist_tenure_years=(
                    requirement_input.managing_pharmacist_tenure_years
                ),
                person_missing=assessment.person_missing,
                store_missing=assessment.store_missing,
                unverified_evidence_ids=assessment.unverified_evidence_ids,
                tenure_basis=tenure_basis,
                finalized=assessment.finalized,
                recorded_at=now.value,
                recorded_by=audit.recorded_by or actor_id,
            )
            uow.set_audit(audit)
            uow.family_pharmacist_assessments.append(stored)
            uow.commit()
            return _view(stored)

    def finalize(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView:
        """不足・未確認根拠がなければ評価を確定する。残存時は422で拒否する。"""
        try:
            parsed_id = FamilyPharmacistAssessmentId.parse(assessment_id)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        # 1トランザクションで読み込みと確定を行い、存在と権限範囲を分離できないようにする。
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_viewer=False,
            allow_write=True,
            target_store_id=None,
            as_vendor=False,
        ) as (uow, staff, now, audit):
            stored = uow.family_pharmacist_assessments.get(parsed_id)
            if stored is None or stored.staff_id != staff.id.value:
                raise ApplicationNotFoundError("要件評価が見つかりません。")
            unrestricted, administered = self._tenant_read_scope(
                uow, tenant_id, actor_id, staff, now, include_viewer=False
            )
            if not unrestricted and StoreId.parse(stored.store_id) not in administered:
                raise ApplicationNotFoundError("要件評価が見つかりません。")
            _require_tenant_store(uow, staff, StoreId.parse(stored.store_id))
            _restore_assessment(stored).finalize()
            existing = uow.family_pharmacist_assessments.latest_for_staff(staff.id, None)
            same = tuple(item for item in existing if item.id == parsed_id.value)
            finalized_stored = replace(
                stored,
                finalized=True,
                recorded_at=_next_recorded_at(same, now),
                recorded_by=audit.recorded_by or actor_id,
            )
            uow.set_audit(audit)
            uow.family_pharmacist_assessments.append(finalized_stored)
            uow.commit()
            return _view(finalized_stored)

    def get_assessment(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView:
        """要件評価の最新改訂を参照する。"""
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_viewer=True,
            allow_write=False,
            target_store_id=None,
            as_vendor=False,
        ) as (uow, staff, now, _):
            stored = uow.family_pharmacist_assessments.get(
                FamilyPharmacistAssessmentId.parse(assessment_id)
            )
            if stored is None or stored.staff_id != staff.id.value:
                raise ApplicationNotFoundError("要件評価が見つかりません。")
            unrestricted, administered = self._tenant_read_scope(
                uow, tenant_id, actor_id, staff, now
            )
            if not unrestricted and StoreId.parse(stored.store_id) not in administered:
                raise ApplicationAuthorizationError("担当外の店舗の要件評価は参照できません。")
            return _view(stored)

    def list_assessments(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
    ) -> tuple[FamilyPharmacistAssessmentView, ...]:
        """スタッフの要件評価を新しい順に参照する。"""
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_viewer=True,
            allow_write=False,
            target_store_id=None,
            as_vendor=False,
        ) as (uow, staff, now, _):
            rows = uow.family_pharmacist_assessments.latest_for_staff(staff.id, None)
            unrestricted, administered = self._tenant_read_scope(
                uow, tenant_id, actor_id, staff, now
            )
            if unrestricted:
                return tuple(_view(item) for item in rows)
            return tuple(
                _view(item) for item in rows if StoreId.parse(item.store_id) in administered
            )

    def list_vendor_assessments(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
    ) -> tuple[FamilyPharmacistAssessmentView, ...]:
        """ベンダーが対象法人の要件評価を参照する。"""
        with self._authorized(
            actor_id,
            corporation_id,
            staff_id,
            allow_viewer=True,
            allow_write=False,
            target_store_id=None,
            as_vendor=True,
        ) as (uow, staff, _, _):
            rows = uow.family_pharmacist_assessments.latest_for_staff(staff.id, None)
            return tuple(_view(item) for item in rows)

    def get_vendor_assessment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView:
        """ベンダーが対象法人の要件評価を参照する。"""
        with self._authorized(
            actor_id,
            corporation_id,
            staff_id,
            allow_viewer=True,
            allow_write=False,
            target_store_id=None,
            as_vendor=True,
        ) as (uow, staff, _, _):
            stored = uow.family_pharmacist_assessments.get(
                FamilyPharmacistAssessmentId.parse(assessment_id)
            )
            if stored is None or stored.staff_id != staff.id.value:
                raise ApplicationNotFoundError("要件評価が見つかりません。")
            return _view(stored)
