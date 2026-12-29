"""施設基準・同一グループ判定ユースケース。"""

from datetime import UTC, date, datetime

from app.application.corporate.ports import CorporateRelationQueryGateway
from app.application.corporate.ports import CorporationQueryGateway as CorporateQueryGateway
from app.application.facility_compliance.contracts import (
    ConfirmGroupAssessmentInput,
    FourPointSetView,
    GroupAssessmentItem,
    ListGroupAssessmentsQuery,
)
from app.application.facility_compliance.ports import (
    GroupAssessmentQueryGateway,
    GroupAssessmentUnitOfWorkFactory,
)
from app.application.foundation.audit import normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.value_objects import (
    CorporateRelationEvidence,
    GroupRelationKind,
)
from app.domain.foundation import AwareDatetime, DomainError


def _to_item(
    assessment: GroupAssessment,
    *,
    evidence: str | None,
    recorded_by: str | None,
) -> GroupAssessmentItem:
    confirmed_at = (
        assessment.confirmed_at.value.astimezone(UTC) if assessment.confirmed_at else None
    )
    created_at = assessment.created_at.value.astimezone(UTC)
    return GroupAssessmentItem(
        id=assessment.id.value,
        regime_version=assessment.regime_version.value,
        basis_date=assessment.basis_date,
        target_corporation_ids=tuple(sorted(item.value for item in assessment.targets)),
        member_corporation_ids=tuple(sorted(item.value for item in assessment.members)),
        status=assessment.status.value,
        created_at=created_at,
        confirmed_at=confirmed_at,
        confirmed_by=assessment.confirmed_by,
        evidence=evidence,
        recorded_by=recorded_by,
    )


class GroupAssessmentService:
    """同一グループ判定の確定と履歴・4点セット参照を担う。"""

    def __init__(
        self,
        *,
        uow_factory: GroupAssessmentUnitOfWorkFactory,
        query_gateway: GroupAssessmentQueryGateway,
        relation_gateway: CorporateRelationQueryGateway,
        corporation_gateway: CorporateQueryGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._queries = query_gateway
        self._relations = relation_gateway
        self._corporations = corporation_gateway
        self._clock = clock
        self._ids = id_generator

    def confirm_assessment(
        self,
        data: ConfirmGroupAssessmentInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> GroupAssessmentItem:
        """対象法人集合の同一グループを確定する。"""
        try:
            regime = ReimbursementRegimeVersion.parse(data.regime_version)
            targets = frozenset(CorporationId.parse(raw) for raw in data.target_corporation_ids)
            if not targets:
                raise ApplicationValidationError(
                    "対象法人を1件以上指定してください。",
                    details={"field": "targets"},
                )
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if tenant_id not in {item.value for item in targets}:
                    raise ApplicationAuthorizationError(
                        "自法人を含まない判定は確定できません。",
                    )
            evidence_text = normalize_evidence(data.evidence, required=True)
            audit_recorded_by = data.recorded_by or actor_user_id
            now = AwareDatetime(self._clock.now())
            audit_tenant = tenant_id or sorted(item.value for item in targets)[0]
            # 法人・法人関係の読込から確定・追記までを書込ロック境界内で行い、
            # 同一ロックを共有する法人関係更新・合併と直列化する（TOCTOU防止）。
            with self._uow_factory() as uow:
                for target in targets:
                    if self._corporations.get_corporation(target.value) is None:
                        raise ApplicationNotFoundError("対象の法人が見つかりません。")
                relations = self._relations.list_relations(
                    None,
                    data.basis_date,
                    None,
                    None,
                )
                evidences = tuple(
                    CorporateRelationEvidence(
                        relation_id=item.aggregate.id,
                        source_corporation_id=item.aggregate.source_corporation_id,
                        target_corporation_id=item.aggregate.target_corporation_id,
                        relation_type=GroupRelationKind(item.aggregate.relation_type.value),
                        valid_from=item.aggregate.period.valid_from,
                        valid_to=item.aggregate.period.valid_to,
                        recorded_at=item.aggregate.recorded_at,
                    )
                    for item in relations
                )
                draft = GroupAssessment.draft(
                    id=GroupAssessmentId(self._ids.new_id()),
                    regime_version=regime,
                    basis_date=data.basis_date,
                    targets=targets,
                    evidences=evidences,
                    created_at=now,
                )
                confirmed = draft.confirm(confirmed_by=actor_user_id, confirmed_at=now)
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id, tenant_id=audit_tenant, at=now
                    )
                uow.assessments.add(
                    confirmed, recorded_by=audit_recorded_by, evidence=evidence_text
                )
                uow.add_audit_log(
                    tenant_id=audit_tenant,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="confirm",
                    resource_type="group_assessment",
                    resource_id=confirmed.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "regime_version": regime.value,
                        "basis_date": data.basis_date.isoformat(),
                        "members": sorted(item.value for item in confirmed.members),
                        "evidence": evidence_text,
                        "recorded_by": audit_recorded_by,
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(confirmed, evidence=evidence_text, recorded_by=audit_recorded_by)

    def get_assessment(
        self,
        assessment_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> GroupAssessmentItem:
        """判定1件を取得し、テナント境界を検証する。"""
        try:
            parsed = GroupAssessmentId.parse(assessment_id)
            assessment = self._queries.get(parsed)
            if assessment is None:
                raise ApplicationNotFoundError("指定された同一グループ判定が見つかりません。")
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                allowed = {item.value for item in assessment.targets} | {
                    item.value for item in assessment.members
                }
                if tenant_id not in allowed:
                    raise ApplicationAuthorizationError(
                        "他法人の判定は参照できません。",
                        conceal_as_not_found=True,
                    )
            evidence, recorded_by = self._queries.get_audit_fields(parsed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(assessment, evidence=evidence, recorded_by=recorded_by)

    def list_assessments(
        self,
        query: ListGroupAssessmentsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[GroupAssessmentItem, ...]:
        """履歴を追記順に取得し、テナント境界で絞り込む。"""
        try:
            regime = (
                ReimbursementRegimeVersion.parse(query.regime_version)
                if query.regime_version is not None
                else None
            )
            corporation = (
                CorporationId.parse(query.corporation_id)
                if query.corporation_id is not None
                else None
            )
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                corporation = CorporationId.parse(tenant_id)
            items = self._queries.list_history(
                regime_version=regime,
                basis_date=query.basis_date,
                corporation_id=corporation,
            )
            audit_fields_by_id = self._queries.list_audit_fields(tuple(item.id for item in items))
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        results: list[GroupAssessmentItem] = []
        for item in items:
            evidence, recorded_by = audit_fields_by_id.get(item.id, (None, None))
            results.append(_to_item(item, evidence=evidence, recorded_by=recorded_by))
        return tuple(results)

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: datetime | None,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str,
    ) -> FourPointSetView:
        """調剤実施日時点の4点セットを復元する。"""
        try:
            cutoff = AwareDatetime(recorded_as_of) if recorded_as_of is not None else None
            view = self._queries.get_four_point_set(store_id, as_of=as_of, recorded_as_of=cutoff)
            if view is None:
                raise ApplicationNotFoundError("対象の店舗が見つかりません。")
            if isinstance(view, FourPointSetView):
                result = view
            else:
                result = FourPointSetView(
                    store_id=view.store_id,
                    as_of=view.as_of,
                    recorded_as_of=(
                        view.recorded_as_of.astimezone(UTC)
                        if view.recorded_as_of is not None
                        else None
                    ),
                    opener_corporation_id=view.opener_corporation_id,
                    opener_corporation_name=view.opener_corporation_name,
                    managing_pharmacist_staff_id=view.managing_pharmacist_staff_id,
                    managing_pharmacist_name=view.managing_pharmacist_name,
                    insurance_pharmacy_code=view.insurance_pharmacy_code,
                    confirmed_facility_standards=tuple(view.confirmed_facility_standards),
                )
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if result.opener_corporation_id != tenant_id:
                    raise ApplicationAuthorizationError(
                        "他法人の店舗情報は参照できません。",
                        conceal_as_not_found=True,
                    )
            now = AwareDatetime(self._clock.now())
            with self._uow_factory() as uow:
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=result.opener_corporation_id,
                        at=now,
                    )
                uow.add_audit_log(
                    tenant_id=result.opener_corporation_id,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="read",
                    resource_type="dispensing_point_in_time",
                    resource_id=store_id,
                    store_id=store_id,
                    outcome="success",
                    after_summary={"as_of": as_of.isoformat()},
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return result
