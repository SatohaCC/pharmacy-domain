"""法人管理者による管理薬剤師就任の登録・訂正と時点照会。"""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal, cast

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    FacilityNotificationStatus,
    ManagingPharmacistAssessment,
    ManagingPharmacistCandidateView,
    ManagingPharmacistRequirementWarning,
    StaffAppointmentHistoryView,
    StaffAppointmentInput,
    StaffAppointmentView,
    StoreManagingPharmacistHistoryView,
    StoreManagingPharmacistView,
)
from app.application.staff.ports import (
    StaffAppointmentsFactory,
    StaffAppointmentsUnitOfWork,
    StaffPermissionAuditLogEntry,
    StaffRole,
    is_tenant_scope,
)
from app.application.staff.service import (
    _require_admin,
    _require_admin_or_viewer,
    _require_staff,
    _require_vendor,
)
from app.application.tenant_access.contracts import (
    StoreBusinessStatusLiteral,
    evaluate_store_access_mode_literal,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME, EffectiveDateRange
from app.domain.staff.entities import Staff, StaffAppointment
from app.domain.staff.identifiers import StaffId
from app.domain.staff.services import (
    format_managing_pharmacist_warnings,
    missing_managing_pharmacist_requirements,
)
from app.domain.staff.value_objects import DeclarationState
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.identifiers import PermissionAuditLogId, StoreAdminGrantId


def _require_full_store_mode(uow: StaffAppointmentsUnitOfWork, store_id: StoreId) -> None:
    """店舗が全許可モードであることを検証する（店舗管理者付与の前提）。"""
    record = uow.tenant_access.get_store_access_record(store_id)
    if record is None:
        raise ApplicationNotFoundError("対象店舗が見つかりません。")
    mode = evaluate_store_access_mode_literal(
        cast(StoreBusinessStatusLiteral, record.business_status),
        closed_store_view_enabled=record.closed_store_view_enabled,
        system_input_status=cast(Literal["enabled", "read_only"], record.system_input_status),
    )
    if mode == "denied":
        raise ApplicationAuthorizationError(
            "この営業状態の店舗には店舗管理者権限を付与できません。",
            code="STORE_ACCESS_DENIED",
        )
    if mode == "read_only":
        raise ApplicationAuthorizationError(
            "読み取り専用モードの店舗には店舗管理者権限を付与できません。",
            code="STORE_READ_ONLY",
        )


def _view(
    item: StaffAppointment,
    audit: AuditMetadata,
    *,
    warnings: tuple[ManagingPharmacistRequirementWarning, ...] = (),
    warning_messages: tuple[str, ...] = (),
    store_admin_granted: bool = False,
) -> StaffAppointmentView:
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
        requirement_warnings=warnings,
        requirement_warning_messages=warning_messages,
        store_admin_granted=store_admin_granted,
    )


def _evaluate_requirement_warnings(
    uow: StaffAppointmentsUnitOfWork,
    staff_id: StaffId,
    appointment: StaffAppointment,
    cutoff: AwareDatetime | None,
    *,
    as_of: date,
) -> tuple[tuple[ManagingPharmacistRequirementWarning, ...], tuple[str, ...]]:
    experience = max(
        (
            row.aggregate.experience_years
            for row in uow.qualifications.latest(staff_id, cutoff)
            if row.aggregate.kind.value == "保険薬剤師" and row.aggregate.period.contains(as_of)
        ),
        default=None,
    )
    missing = missing_managing_pharmacist_requirements(
        as_of,
        experience,
        appointment.weekly_hours,
        appointment.tenure.valid_from,
    )
    warnings = tuple(
        cast(ManagingPharmacistRequirementWarning, code)
        for code in missing
        if code != "appointment"
    )
    return warnings, format_managing_pharmacist_warnings(warnings)


def _has_valid_pharmacist_qualification(
    uow: StaffAppointmentsUnitOfWork,
    staff_id: StaffId,
    *,
    valid_from: date,
    valid_to: date | None,
    today: date,
) -> bool:
    for row in uow.qualifications.latest(staff_id, None):
        qual = row.aggregate
        if qual.kind.value != "薬剤師":
            continue
        if not qual.period.contains(valid_from):
            continue
        if (
            (valid_to is None or valid_to > today)
            and today >= valid_from
            and not qual.period.contains(today)
        ):
            continue
        return True
    return False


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
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        allow_viewer: bool = False,
        vendor: bool = False,
    ) -> Iterator[tuple[StaffAppointmentsUnitOfWork, Staff, AwareDatetime, AuditMetadata]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                actor = (
                    _require_vendor(uow, actor_id, now)
                    if vendor
                    else _require_admin_or_viewer(uow, actor_id, tenant_id, now)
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
            views: list[StaffAppointmentView] = []
            for item in uow.appointments.latest(staff.id, cutoff):
                if item.aggregate.period.contains(as_of) and any(
                    period.contains(item.aggregate.period.valid_from) and period.contains(as_of)
                    for period, _ in uow.relations.ownership_periods(
                        item.aggregate.store_id, staff.corporation_id, cutoff
                    )
                ):
                    warnings, warning_messages = _evaluate_requirement_warnings(
                        uow, staff.id, item.aggregate, cutoff, as_of=as_of
                    )
                    views.append(
                        _view(
                            item.aggregate,
                            item.audit_for(item.aggregate.recorded_at),
                            warnings=warnings,
                            warning_messages=warning_messages,
                        )
                    )
            return tuple(views)

    def list_appointment_history(
        self, actor_id: str, tenant_id: str, staff_id: str
    ) -> tuple[StaffAppointmentHistoryView, ...]:
        """過去・現在・予定の就任を店舗名と就任期間で返す。読み取り専用。"""
        return self._list_appointment_history(actor_id, tenant_id, staff_id, vendor=False)

    def list_vendor_appointment_history(
        self, actor_id: str, corporation_id: str, staff_id: str
    ) -> tuple[StaffAppointmentHistoryView, ...]:
        """ベンダーが選択した法人の就任歴だけを店舗名と就任期間で返す。読み取り専用。"""
        return self._list_appointment_history(actor_id, corporation_id, staff_id, vendor=True)

    def _list_appointment_history(
        self, actor_id: str, tenant_id: str, staff_id: str, *, vendor: bool
    ) -> tuple[StaffAppointmentHistoryView, ...]:
        with self._authorized(
            actor_id, tenant_id, staff_id, allow_viewer=not vendor, vendor=vendor
        ) as (
            uow,
            staff,
            _,
            _,
        ):
            ownership_cache: dict[StoreId, tuple[EffectiveDateRange, ...]] = {}
            name_cache: dict[tuple[StoreId, date], str | None] = {}
            views: list[StaffAppointmentHistoryView] = []
            for item in uow.appointments.latest(staff.id, None):
                appointment = item.aggregate
                if appointment.store_id not in ownership_cache:
                    ownership_cache[appointment.store_id] = tuple(
                        period
                        for period, _ in uow.relations.ownership_periods(
                            appointment.store_id, staff.corporation_id, None
                        )
                    )
                if not any(
                    period.contains(appointment.period.valid_from)
                    for period in ownership_cache[appointment.store_id]
                ):
                    continue
                name_key = (appointment.store_id, appointment.period.valid_from)
                if name_key not in name_cache:
                    name_cache[name_key] = uow.relations.store_name_at(
                        appointment.store_id,
                        staff.corporation_id,
                        appointment.period.valid_from,
                        None,
                    )
                views.append(
                    StaffAppointmentHistoryView(
                        appointment.id,
                        appointment.store_id.value,
                        name_cache[name_key],
                        appointment.period.valid_from,
                        appointment.period.valid_to,
                        appointment.recorded_at.value,
                        item.audit_for(appointment.recorded_at).recorded_by,
                    )
                )
            views.sort(key=lambda view: (view.valid_from, view.id))
            return tuple(views)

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
        with self._authorized(actor_id, tenant_id, staff_id) as (uow, staff, now, audit):
            return self._save_in_uow(
                uow, staff, now, audit, actor_id, tenant_id, appointment_id, data
            )

    def _save_in_uow(
        self,
        uow: StaffAppointmentsUnitOfWork,
        staff: Staff,
        now: AwareDatetime,
        audit: AuditMetadata,
        actor_id: str,
        tenant_id: str,
        appointment_id: str | None,
        data: StaffAppointmentInput,
        *,
        commit: bool = True,
    ) -> StaffAppointmentView:
        today = now.value.astimezone(JAPAN_TIME).date()
        if not _has_valid_pharmacist_qualification(
            uow,
            staff.id,
            valid_from=data.valid_from,
            valid_to=data.valid_to,
            today=today,
        ):
            raise ApplicationValidationError(
                "管理薬剤師の就任には有効な薬剤師資格が必要です。",
                code="PHARMACIST_QUALIFICATION_REQUIRED",
                details={"field": "staff_id"},
            )
        current = {
            row.aggregate.id: row.aggregate for row in uow.appointments.latest(staff.id, None)
        }
        previous = current.get(appointment_id) if appointment_id is not None else None
        if appointment_id is not None and previous is None:
            raise ApplicationNotFoundError("就任が見つかりません。")
        declaration = previous.declaration if previous is not None else DeclarationState.UNREPORTED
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
        ownership_match = next(
            (
                (owned, recorded)
                for owned, recorded in uow.relations.ownership_periods(
                    store, staff.corporation_id, None
                )
                if _within(period, owned)
            ),
            None,
        )
        if ownership_match is None:
            raise ApplicationValidationError(
                "就任期間は自法人の店舗所属期間内で指定してください。",
                details={"field": "store_id"},
            )
        owned_period, ownership = ownership_match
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
        for row in uow.appointments.latest_for_store(store, None):
            if uow.staff.get(staff.corporation_id, row.aggregate.staff_id) is None:
                continue
            if owned_period.contains(row.aggregate.period.valid_from) and (
                appointment.conflicts_on_store(row.aggregate)
            ):
                raise ApplicationConflictError("同じ店舗への管理薬剤師の就任期間が重複しています。")
        if recorded is not None and recorded >= stamp:
            stamp = recorded + timedelta(microseconds=1)
        appointment = replace(appointment, recorded_at=AwareDatetime(stamp))
        uow.set_audit(audit)
        uow.appointments.append(appointment)

        store_admin_granted = False
        if data.grant_store_admin:
            parsed_tenant = TenantId.parse(tenant_id)
            target_user = uow.users.get_by_id(staff.user_id)
            if target_user is None or not target_user.is_active_at(now):
                raise ApplicationConflictError(
                    "利用停止中または有効期限切れのアカウントには店舗管理者権限を付与できません。"
                )
            target_roles = uow.role_assignments.list_active_for_user(target_user.id, now)
            if any(
                r.role == StaffRole.TENANT_VIEWER and is_tenant_scope(r.scope, parsed_tenant)
                for r in target_roles
            ):
                raise ApplicationValidationError(
                    "法人一般者（閲覧専用）には店舗管理者権限を付与できません。",
                    code="INVALID_PERMISSION_TARGET",
                )
            _require_full_store_mode(uow, store)
            actor_uid = UserId(audit.recorded_by or actor_id)
            if (
                uow.tenant_access.get_active_store_admin(parsed_tenant, staff.user_id, store)
                is None
            ):
                uow.tenant_access.add_store_admin_grant(
                    grant_id=StoreAdminGrantId(self._ids.new_id()),
                    tenant_id=parsed_tenant,
                    user_id=staff.user_id,
                    store_id=store,
                    granted_by=actor_uid,
                    granted_at=now,
                )
                uow.tenant_access.add_permission_audit_log(
                    StaffPermissionAuditLogEntry(
                        id=PermissionAuditLogId(self._ids.new_id()),
                        tenant_id=parsed_tenant,
                        actor_user_id=actor_uid,
                        target_user_id=staff.user_id,
                        action="grant",
                        permission="store_admin",
                        target_scope="store",
                        store_id=store,
                        reason="managing_pharmacist_appointment",
                        occurred_at=now,
                    )
                )
            store_admin_granted = True

        warnings, warning_messages = _evaluate_requirement_warnings(
            uow, staff.id, appointment, None, as_of=appointment.period.valid_from
        )
        if commit:
            uow.commit()
        return _view(
            appointment,
            audit,
            warnings=warnings,
            warning_messages=warning_messages,
            store_admin_granted=store_admin_granted,
        )

    def _require_store_settings_actor(
        self,
        uow: StaffAppointmentsUnitOfWork,
        actor_id: str,
        tenant_id: str,
        store: StoreId,
        now: AwareDatetime,
    ) -> None:
        """店舗設定画面の認可: 店舗管理者＋設定変更権限のみ。法人管理者単独は不可。

        他法人・不存在店舗は隠蔽404。
        """
        parsed_tenant = TenantId.parse(tenant_id)
        if not uow.tenant_access.store_belongs_to_tenant(parsed_tenant, store):
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")
        record = uow.tenant_access.get_store_access_record(store)
        actor = uow.users.get_by_id(UserId.parse(actor_id))
        if (
            record is None
            or actor is None
            or not actor.is_active_at(now)
            or not is_tenant_scope(actor.affiliation, parsed_tenant)
            or evaluate_store_access_mode_literal(
                cast(StoreBusinessStatusLiteral, record.business_status),
                closed_store_view_enabled=record.closed_store_view_enabled,
                system_input_status=cast(
                    Literal["enabled", "read_only"], record.system_input_status
                ),
            )
            != "full"
            or uow.tenant_access.get_active_store_admin(parsed_tenant, actor.id, store) is None
        ):
            raise ApplicationAuthorizationError("指定された操作を行う権限がありません。")
        permission = uow.tenant_access.get_active_operation_permission(
            parsed_tenant, actor.id, "store_settings_manage", store
        )
        if permission is None or not permission.is_active_at(now):
            raise ApplicationAuthorizationError("指定された操作を行う権限がありません。")

    def _store_candidates(
        self,
        uow: StaffAppointmentsUnitOfWork,
        tenant_id: str,
        store: StoreId,
        today: date,
    ) -> tuple[ManagingPharmacistCandidateView, ...]:
        """当該店舗へ配属中かつ有効な薬剤師資格を持つ職員だけを候補にする（上限100件）。"""
        from app.domain.corporate.identifiers import CorporationId

        candidates: list[ManagingPharmacistCandidateView] = []
        for member in uow.staff.list_for(CorporationId.parse(tenant_id)):
            if not member.active:
                continue
            assigned = any(
                relation.store_id == store
                and not relation.cancelled
                and relation.period.contains(today)
                for relation, _ in uow.relations.latest(member.id, None)
            )
            if not assigned:
                continue
            if not _has_valid_pharmacist_qualification(
                uow, member.id, valid_from=today, valid_to=None, today=today
            ):
                continue
            candidates.append(
                ManagingPharmacistCandidateView(
                    member.id.value,
                    f"{member.family_name.value} {member.given_name.value}",
                )
            )
            if len(candidates) >= 100:
                break
        return tuple(candidates)

    def _store_history(
        self, uow: StaffAppointmentsUnitOfWork, tenant_id: str, store: StoreId
    ) -> tuple[StoreManagingPharmacistHistoryView, ...]:
        from app.domain.corporate.identifiers import CorporationId

        names = {
            member.id.value: f"{member.family_name.value} {member.given_name.value}"
            for member in uow.staff.list_for(CorporationId.parse(tenant_id))
        }
        rows = [
            row.aggregate
            for row in uow.appointments.latest_for_store(store, None)
            if row.aggregate.staff_id.value in names
        ]
        rows.sort(key=lambda item: (item.period.valid_from, item.id), reverse=True)
        return tuple(
            StoreManagingPharmacistHistoryView(
                item.id,
                item.staff_id.value,
                names[item.staff_id.value],
                item.period.valid_from,
                item.period.valid_to,
                item.recorded_at.value,
            )
            for item in rows[:100]
        )

    def get_store_managing_pharmacist(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> StoreManagingPharmacistView:
        """店舗設定画面用に候補と任命履歴を返す。"""
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                store = StoreId.parse(store_id)
                self._require_store_settings_actor(uow, actor_id, tenant_id, store, now)
                today = now.value.astimezone(JAPAN_TIME).date()
                return StoreManagingPharmacistView(
                    self._store_candidates(uow, tenant_id, store, today),
                    self._store_history(uow, tenant_id, store),
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def appoint_store_managing_pharmacist(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        staff_id: str,
        valid_from: date,
        valid_to: date | None,
        tenure_from: date,
        weekly_hours: Decimal,
    ) -> StoreManagingPharmacistHistoryView:
        """店舗所属薬剤師を管理薬剤師へ任命する。就任日必須・退任日任意。

        未来日の任命は予定として記録し、現任とは扱わない（履歴の期間で区別する）。
        任命は権限監査ログにも残す（患者識別情報は含まない）。
        """
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                store = StoreId.parse(store_id)
                self._require_store_settings_actor(uow, actor_id, tenant_id, store, now)
                today = now.value.astimezone(JAPAN_TIME).date()
                candidate_ids = {
                    item.staff_id for item in self._store_candidates(uow, tenant_id, store, today)
                }
                if staff_id not in candidate_ids:
                    raise ApplicationValidationError(
                        "店舗所属の薬剤師から任命してください。",
                        details={"field": "staff_id"},
                    )
                staff, _ = _require_staff(uow, tenant_id, staff_id)
                audit = AuditMetadata(recorded_by=actor_id)
                view = self._save_in_uow(
                    uow,
                    staff,
                    now,
                    audit,
                    actor_id,
                    tenant_id,
                    None,
                    StaffAppointmentInput(
                        store.value,
                        valid_from,
                        valid_to,
                        tenure_from,
                        valid_to,
                        weekly_hours,
                        None,
                    ),
                    commit=False,
                )
                uow.tenant_access.add_permission_audit_log(
                    StaffPermissionAuditLogEntry(
                        id=PermissionAuditLogId(self._ids.new_id()),
                        tenant_id=TenantId.parse(tenant_id),
                        actor_user_id=UserId.parse(actor_id),
                        target_user_id=staff.user_id,
                        action="grant",
                        permission="managing_pharmacist",
                        target_scope="store",
                        store_id=store,
                        reason="store_settings_appointment",
                        occurred_at=now,
                    )
                )
                uow.commit()
                return StoreManagingPharmacistHistoryView(
                    view.id,
                    staff_id,
                    f"{staff.family_name.value} {staff.given_name.value}",
                    valid_from,
                    valid_to,
                    view.recorded_at,
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc
