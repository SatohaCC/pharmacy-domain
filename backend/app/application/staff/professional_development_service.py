"""スタッフの資格更新・研修・地域活動実績の登録・訂正・確認サービス。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.contracts import (
    ProfessionalDevelopmentCategoryLiteral,
    ProfessionalDevelopmentInput,
    ProfessionalDevelopmentView,
    VerificationStatusLiteral,
    VerifyProfessionalDevelopmentInput,
)
from app.application.staff.ports import (
    StaffProfessionalDevelopmentFactory,
    StaffProfessionalDevelopmentUnitOfWork,
)
from app.application.staff.service import _require_staff, _require_vendor
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import ProfessionalDevelopmentRecord, Staff
from app.domain.staff.primitives import (
    DevelopmentTitle,
    EvaluationFramework,
    EvidenceReference,
    OrganizerName,
    VerificationNote,
)
from app.domain.staff.value_objects import (
    DevelopmentCategory,
    VerificationStatus,
)
from app.domain.store.value_objects import JAPAN_TIME


def _view(item: ProfessionalDevelopmentRecord, audit: AuditMetadata) -> ProfessionalDevelopmentView:
    return ProfessionalDevelopmentView(
        id=item.id,
        staff_id=item.staff_id.value,
        category=item.category.value,
        title=item.title.value,
        organizer=item.organizer.value,
        occurred_on=item.occurred_on,
        valid_from=item.period.valid_from,
        valid_to=item.period.valid_to,
        evaluation_framework=item.evaluation_framework.value,
        evidence_reference=(
            item.evidence_reference.value if item.evidence_reference is not None else None
        ),
        verification_status=item.verification_status.value,
        verified_by=item.verified_by.value if item.verified_by is not None else None,
        verified_at=item.verified_at.value if item.verified_at is not None else None,
        verification_note=(
            item.verification_note.value if item.verification_note is not None else None
        ),
        recorded_at=item.recorded_at.value,
        recorded_by=audit.recorded_by,
    )


def _next_recorded_at(
    existing: tuple[ProfessionalDevelopmentRecord, ...], now: AwareDatetime
) -> AwareDatetime:
    recorded = max((item.recorded_at.value for item in existing), default=None)
    if recorded is not None and recorded >= now.value:
        return AwareDatetime(recorded + timedelta(microseconds=1))
    return now


class StaffProfessionalDevelopmentService:
    """アカウント本人・店舗管理者・法人管理者・ベンダー向けに資格更新・研修・地域活動実績を管理する。"""

    def __init__(
        self, uow: StaffProfessionalDevelopmentFactory, clock: Clock, ids: IdGenerator
    ) -> None:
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
        allow_self: bool,
        allow_store_admin: bool,
        allow_viewer: bool,
        as_vendor: bool,
    ) -> Iterator[
        tuple[StaffProfessionalDevelopmentUnitOfWork, Staff, AwareDatetime, AuditMetadata]
    ]:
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
                is_corp_admin = RoleName.TENANT_ADMIN in roles
                is_corp_viewer = RoleName.TENANT_VIEWER in roles

                staff, _ = _require_staff(uow, tenant_id, staff_id)

                if is_corp_admin or (allow_viewer and is_corp_viewer):
                    yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return

                if allow_self and staff.user_id == tenant_actor.id and staff.active:
                    yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return

                if allow_store_admin:
                    actor_staff = uow.staff.get_by_user(CorporationId(tenant_id), tenant_actor.id)
                    if actor_staff is None or actor_staff.active:
                        today = now.value.astimezone(JAPAN_TIME).date()
                        assigned_store_ids = {
                            rel.store_id
                            for rel, _ in uow.relations.latest(staff.id, None)
                            if (
                                not rel.cancelled
                                and rel.store_id is not None
                                and rel.period.contains(today)
                            )
                        }
                        if any(
                            uow.tenant_access.get_active_store_admin(
                                parsed_tenant, tenant_actor.id, store_id
                            )
                            is not None
                            for store_id in assigned_store_ids
                        ):
                            yield uow, staff, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                            return

                raise ApplicationAuthorizationError(
                    "対象スタッフの実績を操作する権限がありません。"
                )
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _resolve_my_staff_id(self, actor_id: str, tenant_id: str) -> str:
        with self._uow() as uow:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            parsed_tenant = TenantId.parse(tenant_id)
            actor = uow.users.get_by_id(UserId.parse(actor_id))
            if (
                actor is None
                or not actor.is_active_at(now)
                or actor.affiliation != AuthScope.tenant(parsed_tenant)
            ):
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            staff = uow.staff.get_by_user(CorporationId(tenant_id), actor.id)
            if staff is None:
                raise ApplicationNotFoundError("アカウントに対応するスタッフが見つかりません。")
            return staff.id.value

    def _list(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None,
        verification_status: VerificationStatusLiteral | None,
        as_of: date | None,
        verified_only: bool,
        recorded_as_of: datetime | None,
        as_vendor: bool,
    ) -> tuple[ProfessionalDevelopmentView, ...]:
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_self=True,
            allow_store_admin=True,
            allow_viewer=True,
            as_vendor=as_vendor,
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
            rows = uow.professional_development.latest(staff.id, cutoff)
            result: list[ProfessionalDevelopmentView] = []
            for audited in rows:
                item = audited.aggregate
                if category is not None and item.category.value != category:
                    continue
                if (
                    verification_status is not None
                    and item.verification_status.value != verification_status
                ):
                    continue
                if verified_only and as_of is not None:
                    if not item.is_verified_at(as_of):
                        continue
                else:
                    if verified_only and item.verification_status != VerificationStatus.VERIFIED:
                        continue
                    if as_of is not None and not item.period.contains(as_of):
                        continue
                result.append(_view(item, audited.audit_for(item.recorded_at)))
            return tuple(result)

    def _save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str | None,
        data: ProfessionalDevelopmentInput,
        *,
        as_vendor: bool,
    ) -> ProfessionalDevelopmentView:
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_self=True,
            allow_store_admin=True,
            allow_viewer=False,
            as_vendor=as_vendor,
        ) as (uow, staff, now, audit):
            latest = uow.professional_development.latest(staff.id, None)
            if record_id is not None and not any(item.aggregate.id == record_id for item in latest):
                raise ApplicationNotFoundError("資格更新・研修・地域活動実績が見つかりません。")
            stamp = _next_recorded_at(tuple(item.aggregate for item in latest), now)
            evidence = (
                EvidenceReference.parse(data.evidence_reference)
                if data.evidence_reference is not None and data.evidence_reference.strip()
                else None
            )
            item = ProfessionalDevelopmentRecord(
                id=record_id if record_id is not None else self._ids.new_id(),
                staff_id=staff.id,
                category=DevelopmentCategory(data.category),
                title=DevelopmentTitle.parse(data.title),
                organizer=OrganizerName.parse(data.organizer),
                occurred_on=data.occurred_on,
                period=EffectiveDateRange(data.valid_from, data.valid_to),
                evaluation_framework=EvaluationFramework.parse(data.evaluation_framework),
                evidence_reference=evidence,
                verification_status=VerificationStatus.UNVERIFIED,
                verified_by=None,
                verified_at=None,
                verification_note=None,
                recorded_at=stamp,
            )
            uow.set_audit(audit)
            uow.professional_development.append(item)
            uow.commit()
            return _view(item, audit)

    def _verify(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: VerifyProfessionalDevelopmentInput,
        *,
        as_vendor: bool,
    ) -> ProfessionalDevelopmentView:
        with self._authorized(
            actor_id,
            tenant_id,
            staff_id,
            allow_self=False,
            allow_store_admin=True,
            allow_viewer=False,
            as_vendor=as_vendor,
        ) as (uow, staff, now, audit):
            if not as_vendor and staff.user_id.value == actor_id:
                raise ApplicationAuthorizationError(
                    "自身の資格更新・研修・地域活動実績は確認操作できません。"
                )
            latest = uow.professional_development.latest(staff.id, None)
            target = next(
                (item.aggregate for item in latest if item.aggregate.id == record_id), None
            )
            if target is None:
                raise ApplicationNotFoundError("資格更新・研修・地域活動実績が見つかりません。")
            stamp = _next_recorded_at(tuple(item.aggregate for item in latest), now)
            note = (
                VerificationNote.parse(data.verification_note)
                if data.verification_note is not None and data.verification_note.strip()
                else None
            )
            updated = ProfessionalDevelopmentRecord(
                id=target.id,
                staff_id=target.staff_id,
                category=target.category,
                title=target.title,
                organizer=target.organizer,
                occurred_on=target.occurred_on,
                period=target.period,
                evaluation_framework=target.evaluation_framework,
                evidence_reference=target.evidence_reference,
                verification_status=VerificationStatus(data.verification_status),
                verified_by=UserId.parse(actor_id),
                verified_at=stamp,
                verification_note=note,
                recorded_at=stamp,
            )
            uow.set_audit(audit)
            uow.professional_development.append(updated)
            uow.commit()
            return _view(updated, audit)

    def list_records(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]:
        """スタッフの資格更新・研修・地域活動実績を一覧取得する。"""
        return self._list(
            actor_id,
            tenant_id,
            staff_id,
            category=category,
            verification_status=verification_status,
            as_of=as_of,
            verified_only=verified_only,
            recorded_as_of=recorded_as_of,
            as_vendor=False,
        )

    def list_my_records(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]:
        """アカウント本人の資格更新・研修・地域活動実績を一覧取得する。"""
        staff_id = self._resolve_my_staff_id(actor_id, tenant_id)
        return self.list_records(
            actor_id,
            tenant_id,
            staff_id,
            category=category,
            verification_status=verification_status,
            as_of=as_of,
            verified_only=verified_only,
            recorded_as_of=recorded_as_of,
        )

    def register(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """資格更新・研修・地域活動実績を新規登録する。"""
        return self._save(actor_id, tenant_id, staff_id, None, data, as_vendor=False)

    def register_my_record(
        self,
        actor_id: str,
        tenant_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """アカウント本人が自身の資格更新・研修・地域活動実績を登録する。"""
        staff_id = self._resolve_my_staff_id(actor_id, tenant_id)
        return self.register(actor_id, tenant_id, staff_id, data)

    def correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """資格更新・研修・地域活動実績の訂正版を追記する（未確認状態へリセット）。"""
        return self._save(actor_id, tenant_id, staff_id, record_id, data, as_vendor=False)

    def correct_my_record(
        self,
        actor_id: str,
        tenant_id: str,
        record_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """アカウント本人が自身の資格更新・研修・地域活動実績を訂正する。"""
        staff_id = self._resolve_my_staff_id(actor_id, tenant_id)
        return self.correct(actor_id, tenant_id, staff_id, record_id, data)

    def verify(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: VerifyProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """管理者（店舗管理者・法人管理者）が実績の根拠確認状態を更新する。"""
        return self._verify(actor_id, tenant_id, staff_id, record_id, data, as_vendor=False)

    def list_vendor_records(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]:
        """ベンダー向けに対象法人のスタッフ実績を一覧取得する。"""
        return self._list(
            actor_id,
            corporation_id,
            staff_id,
            category=category,
            verification_status=verification_status,
            as_of=as_of,
            verified_only=verified_only,
            recorded_as_of=recorded_as_of,
            as_vendor=True,
        )

    def register_vendor_record(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """ベンダーが対象法人のスタッフ実績を登録する。"""
        return self._save(actor_id, corporation_id, staff_id, None, data, as_vendor=True)

    def verify_vendor_record(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        record_id: str,
        data: VerifyProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView:
        """ベンダーが対象法人のスタッフ実績の根拠確認状態を更新する。"""
        return self._verify(actor_id, corporation_id, staff_id, record_id, data, as_vendor=True)
