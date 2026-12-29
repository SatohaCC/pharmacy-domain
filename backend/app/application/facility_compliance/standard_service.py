"""施設基準の外部実績登録・適合性評価・行政届出ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC

from app.application.facility_compliance.contracts import (
    AssessComplianceInput,
    ComplianceAssessmentItem,
    DraftNotificationInput,
    ExternalSummaryItem,
    ListFacilityStandardsQuery,
    NotificationItem,
    RegisterExternalSummaryInput,
    SubmitNotificationInput,
)
from app.application.facility_compliance.ports import (
    FacilityAuthorizationReadGateway,
    FacilityComplianceUnitOfWork,
    FacilityComplianceUnitOfWorkFactory,
    FacilityStandardQueryGateway,
    FacilityStoreLookupPort,
    FacilityTenantRole,
    GroupAssessmentQueryGateway,
    is_tenant_scope,
)
from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.facility_compliance.entities import (
    ComplianceAssessment,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardRequirementVersion,
)
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.value_objects import (
    EvidenceReferenceSnapshot,
    FacilityStandardNotificationKind,
    FacilityStandardNotificationStatus,
    GroupAssessmentStatus,
)
from app.domain.foundation import AwareDatetime, DomainError
from app.domain.store.identifiers import StoreId


def _to_summary_item(summary: ExternalPerformanceSummary) -> ExternalSummaryItem:
    """外部実績サマリーを公開表現へ変換する。"""
    return ExternalSummaryItem(
        id=summary.id.value,
        store_id=summary.store_id.value,
        target_period_start=summary.target_period_start,
        target_period_end=summary.target_period_end,
        source_note=summary.source_note,
        confirmed_at=summary.confirmed_at.value.astimezone(UTC),
        summary_values=tuple(summary.summary_values),
    )


def _to_assessment_item(assessment: ComplianceAssessment) -> ComplianceAssessmentItem:
    """適合性評価を公開表現へ変換する。評価自体は算定有効にしない。"""
    return ComplianceAssessmentItem(
        id=assessment.id.value,
        store_id=assessment.store_id.value,
        requirement_version_id=assessment.requirement_version_id.value,
        result=assessment.result.value,
        assessed_at=assessment.assessed_at.value.astimezone(UTC),
        assessed_by=assessment.assessed_by,
        reasons=tuple(assessment.reasons),
        evidence_refs=tuple(snapshot.source_ref for snapshot in assessment.evidence_snapshots),
        external_summary_id=(
            assessment.external_performance_summary_id.value
            if assessment.external_performance_summary_id is not None
            else None
        ),
        group_assessment_id=(
            assessment.group_assessment_id.value
            if assessment.group_assessment_id is not None
            else None
        ),
        verified_evidence_ids=tuple(assessment.verified_evidence_ids),
        effective_for_billing=False,
    )


def _to_notification_item(notification: FacilityStandardNotification) -> NotificationItem:
    """行政届出を公開表現へ変換する。算定有効は確認済み・適用期間内のみである。"""
    return NotificationItem(
        id=notification.id.value,
        kind=notification.kind.value,
        status=notification.status.value,
        store_id=notification.store_id.value,
        requirement_version_id=notification.requirement_version_id.value,
        assessment_id=(
            notification.assessment_id.value if notification.assessment_id is not None else None
        ),
        evidence_refs=tuple(snapshot.source_ref for snapshot in notification.evidence_snapshots),
        applicable_from=notification.applicable_from,
        applicable_to=notification.applicable_to,
        submitted_at=(
            notification.submitted_at.value.astimezone(UTC)
            if notification.submitted_at is not None
            else None
        ),
        confirmed_at=(
            notification.confirmed_at.value.astimezone(UTC)
            if notification.confirmed_at is not None
            else None
        ),
        withdrawn_at=(
            notification.withdrawn_at.value.astimezone(UTC)
            if notification.withdrawn_at is not None
            else None
        ),
        history=tuple(notification.history),
        effective_for_billing=notification.is_effective_for_billing(),
    )


class FacilityStandardService:
    """外部実績登録・適合性評価・行政届出の確定と履歴参照を管理する。"""

    def __init__(
        self,
        *,
        uow_factory: FacilityComplianceUnitOfWorkFactory,
        queries: FacilityStandardQueryGateway,
        group_queries: GroupAssessmentQueryGateway,
        store_queries: FacilityStoreLookupPort,
        read_gateway: FacilityAuthorizationReadGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._queries = queries
        self._group_queries = group_queries
        self._store_queries = store_queries
        self._read_gateway = read_gateway
        self._clock = clock
        self._ids = id_generator

    @contextmanager
    def _authorized(
        self,
        actor_id: str,
        scope_type: str,
        tenant_id: str | None,
        target_store_id: StoreId | None,
        *,
        allow_write: bool,
    ) -> Iterator[tuple[FacilityComplianceUnitOfWork, AwareDatetime, AuditMetadata]]:
        """法人管理者・担当店舗の店舗管理者（書込時）として認可し作業単位を返す。

        参照時は法人管理者・法人一般者に加え、担当店舗の店舗管理者と
        ベンダーを参照専用として許可する。権限外店舗の操作は拒否し、
        一般スタッフ・他法人は対象外として扱う。
        """
        try:
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if scope_type == "vendor":
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "ベンダーは施設基準を参照のみ利用できます。"
                        )
                    yield uow, now, AuditMetadata(recorded_by=actor_id)
                    return
                if scope_type != "tenant" or tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                parsed_tenant = TenantId.parse(tenant_id)
                tenant_actor = uow.users.get_by_id(UserId.parse(actor_id))
                if (
                    tenant_actor is None
                    or not tenant_actor.is_active_at(now)
                    or not is_tenant_scope(tenant_actor.affiliation, parsed_tenant)
                ):
                    raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
                roles = {
                    role.role
                    for role in uow.role_assignments.list_active_for_user(tenant_actor.id, now)
                    if is_tenant_scope(role.scope, parsed_tenant)
                }
                if FacilityTenantRole.TENANT_ADMIN in roles:
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if FacilityTenantRole.TENANT_VIEWER in roles:
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "閲覧専用アカウントは施設基準の更新操作を実行できません。"
                        )
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                if (
                    target_store_id is not None
                    and uow.tenant_access.get_active_store_admin(
                        parsed_tenant, tenant_actor.id, target_store_id
                    )
                    is not None
                ):
                    yield uow, now, AuditMetadata(recorded_by=tenant_actor.id.value)
                    return
                raise ApplicationAuthorizationError("施設基準を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_tenant_store(self, store_id: StoreId, tenant_id: str) -> None:
        """対象店舗が所属法人の店舗であることを検証する。他法人は404で遮断する。"""
        store = self._store_queries.get_store(store_id.value)
        if store is None or store.corporation_id != tenant_id:
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")

    def _require_version(
        self,
        uow: FacilityComplianceUnitOfWork,
        requirement_version_id: str,
        *,
        standard_code: str | None,
        now: AwareDatetime,
    ) -> FacilityStandardRequirementVersion:
        """要件版を取得し、存在しない場合は評価起点として登録する。"""
        version_id = FacilityStandardRequirementVersionId.parse(requirement_version_id)
        existing = uow.facility.get_version(version_id)
        if existing is not None:
            return existing
        version = FacilityStandardRequirementVersion(
            id=version_id,
            regime_version=ReimbursementRegimeVersion("2026-04"),
            standard_code=standard_code or requirement_version_id,
            applicable_from=now.value.astimezone(UTC).date(),
        )
        uow.facility.add_version(version)
        return version

    def _require_group_evidence(
        self, group_assessment_id: str | None, tenant_id: str
    ) -> GroupAssessmentId | None:
        """同一グループ参照が確定済みであることを検証する。"""
        if group_assessment_id is None:
            return None
        parsed = GroupAssessmentId.parse(group_assessment_id)
        assessment = self._group_queries.get(parsed)
        if assessment is None:
            raise ApplicationNotFoundError("指定された同一グループ判定が見つかりません。")
        allowed = {item.value for item in assessment.targets} | {
            item.value for item in assessment.members
        }
        if tenant_id not in allowed:
            raise ApplicationNotFoundError("指定された同一グループ判定が見つかりません。")
        if assessment.status is not GroupAssessmentStatus.CONFIRMED:
            raise ApplicationValidationError(
                "未確定の同一グループ判定は根拠にできません。",
                details={"field": "group_assessment_id"},
            )
        return parsed

    def _missing_verified(
        self,
        uow: FacilityComplianceUnitOfWork,
        corporation_id: str,
        evidence_ids: tuple[str, ...],
    ) -> tuple[str, ...]:
        """自法人の確認済み（VERIFIED）でない実績IDを不足理由として返す。"""
        missing: list[str] = []
        for evidence_id in evidence_ids:
            if not uow.facility.is_verified_evidence(evidence_id, corporation_id):
                missing.append(f"確認済み実績 {evidence_id} が未確認のため根拠不足")
        return tuple(missing)

    def _audit(
        self,
        uow: FacilityComplianceUnitOfWork,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object] | None,
        now: AwareDatetime,
    ) -> None:
        """包括監査ログへ追記する。"""
        uow.add_audit_log(
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            operation=operation,
            resource_type=resource_type,
            resource_id=resource_id,
            store_id=store_id,
            after_summary=after_summary,
            occurred_at=now,
            audit_id=self._ids.new_id(),
        )

    def register_external_summary(
        self,
        data: RegisterExternalSummaryInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ExternalSummaryItem:
        """施設基準用外部実績サマリーを登録する。"""
        try:
            store_id = StoreId.parse(data.store_id)
            if scope_type != "tenant" or tenant_id is None:
                if scope_type == "vendor":
                    raise ApplicationAuthorizationError(
                        "ベンダーは施設基準を参照のみ利用できます。"
                    )
                raise ApplicationAuthorizationError("所属法人が必要です。")
            self._require_tenant_store(store_id, tenant_id)
            with self._authorized(
                actor_user_id, scope_type, tenant_id, store_id, allow_write=True
            ) as (uow, now, _audit):
                summary = ExternalPerformanceSummary(
                    id=ExternalPerformanceSummaryId(self._ids.new_id()),
                    store_id=store_id,
                    target_period_start=data.target_period_start,
                    target_period_end=data.target_period_end,
                    source_note=data.source_note,
                    confirmed_at=now,
                    summary_values=tuple(data.summary_values),
                )
                uow.facility.add_summary(summary)
                self._audit(
                    uow,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="facility_standard_external_summary",
                    resource_id=summary.id.value,
                    store_id=store_id.value,
                    after_summary={"store_id": store_id.value},
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_summary_item(summary)

    def assess_compliance(
        self,
        data: AssessComplianceInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ComplianceAssessmentItem:
        """適合性評価を実行する。根拠不足時は indeterminate を明示する。"""
        try:
            store_id = StoreId.parse(data.store_id)
            if scope_type != "tenant" or tenant_id is None:
                if scope_type == "vendor":
                    raise ApplicationAuthorizationError(
                        "ベンダーは施設基準を参照のみ利用できます。"
                    )
                raise ApplicationAuthorizationError("所属法人が必要です。")
            self._require_tenant_store(store_id, tenant_id)
            with self._authorized(
                actor_user_id, scope_type, tenant_id, store_id, allow_write=True
            ) as (uow, now, _audit):
                version = self._require_version(
                    uow,
                    data.requirement_version_id,
                    standard_code=data.standard_code,
                    now=now,
                )
                group_id = self._require_group_evidence(data.group_assessment_id, tenant_id)
                missing = list(data.reasons)
                external_id = (
                    ExternalPerformanceSummaryId.parse(data.external_summary_id)
                    if data.external_summary_id is not None
                    else None
                )
                if external_id is not None:
                    summary = uow.facility.get_summary(external_id)
                    if summary is None or summary.store_id != store_id:
                        missing.append("外部実績サマリーが未確認のため根拠不足")
                    else:
                        for ref in data.evidence_refs:
                            if ref.startswith("summary:"):
                                key = ref[len("summary:") :]
                                if summary.value_for(key) is None:
                                    missing.append(f"外部実績 {key} が未確認のため根拠不足")
                elif any(ref.startswith("summary:") for ref in data.evidence_refs):
                    # サマリー参照を根拠に含むのにサマリー自体が未指定の場合は充足としない。
                    missing.append("外部実績サマリーが未確認のため根拠不足")
                missing.extend(self._missing_verified(uow, tenant_id, data.verified_evidence_ids))
                snapshots = tuple(
                    EvidenceReferenceSnapshot(source_ref=ref, captured_at=now)
                    for ref in data.evidence_refs
                )
                assessed_by = data.assessed_by or actor_user_id
                assessment_id = ComplianceAssessmentId(self._ids.new_id())
                if missing:
                    if any("未確認のため根拠不足" in reason for reason in missing):
                        assessment = ComplianceAssessment.indeterminate(
                            id=assessment_id,
                            requirement_version_id=version.id,
                            store_id=store_id,
                            assessed_at=now,
                            assessed_by=assessed_by,
                            reasons=tuple(missing),
                            evidence_snapshots=snapshots,
                            external_performance_summary_id=external_id,
                            group_assessment_id=group_id,
                            verified_evidence_ids=tuple(data.verified_evidence_ids),
                        )
                    else:
                        assessment = ComplianceAssessment.insufficient(
                            id=assessment_id,
                            requirement_version_id=version.id,
                            store_id=store_id,
                            assessed_at=now,
                            assessed_by=assessed_by,
                            reasons=tuple(missing),
                            evidence_snapshots=snapshots,
                            external_performance_summary_id=external_id,
                            group_assessment_id=group_id,
                            verified_evidence_ids=tuple(data.verified_evidence_ids),
                        )
                else:
                    assessment = ComplianceAssessment.satisfied(
                        id=assessment_id,
                        requirement_version_id=version.id,
                        store_id=store_id,
                        assessed_at=now,
                        assessed_by=assessed_by,
                        evidence_snapshots=snapshots,
                        external_performance_summary_id=external_id,
                        group_assessment_id=group_id,
                        verified_evidence_ids=tuple(data.verified_evidence_ids),
                    )
                uow.facility.add_assessment(assessment)
                self._audit(
                    uow,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="facility_compliance_assessment",
                    resource_id=assessment.id.value,
                    store_id=store_id.value,
                    after_summary={
                        "result": assessment.result.value,
                        "requirement_version_id": version.id.value,
                    },
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_assessment_item(assessment)

    def _load_notification_for_write(
        self,
        uow: FacilityComplianceUnitOfWork,
        notification_id: str,
        store_id: StoreId,
    ) -> FacilityStandardNotification:
        """届出の最新改訂を取得し、対象店舗と一致することを検証する。"""
        parsed = FacilityStandardNotificationId.parse(notification_id)
        notification = uow.facility.get_notification(parsed)
        if notification is None or notification.store_id != store_id:
            raise ApplicationNotFoundError("対象の届出が見つかりません。")
        return notification

    def _load_assessment_for_notification(
        self,
        uow: FacilityComplianceUnitOfWork,
        assessment_id: str | None,
        store_id: StoreId,
        version_id: FacilityStandardRequirementVersionId,
    ) -> ComplianceAssessmentId | None:
        """届出に結び付ける評価を取得し、店舗・版の一致を検証する。"""
        if assessment_id is None:
            return None
        parsed = ComplianceAssessmentId.parse(assessment_id)
        assessment = uow.facility.get_assessment(parsed)
        if assessment is None:
            raise ApplicationNotFoundError("対象の適合性評価が見つかりません。")
        if assessment.store_id != store_id:
            raise ApplicationValidationError(
                "評価の対象店舗が届出の店舗と一致しません。",
                details={"field": "assessment_id"},
            )
        if assessment.requirement_version_id != version_id:
            raise ApplicationValidationError(
                "評価の要件版が届出の要件版と一致しません。",
                details={"field": "assessment_id"},
            )
        return parsed

    def _snapshots(
        self, refs: tuple[str, ...], now: AwareDatetime
    ) -> tuple[EvidenceReferenceSnapshot, ...]:
        """参照文字列から提出時点の根拠スナップショットを組み立てる。"""
        return tuple(EvidenceReferenceSnapshot(source_ref=ref, captured_at=now) for ref in refs)

    def draft_notification(
        self,
        data: DraftNotificationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem:
        """行政届出の下書きを作成する。評価・根拠は任意であり算定有効にしない。"""
        try:
            store_id = StoreId.parse(data.store_id)
            if scope_type != "tenant" or tenant_id is None:
                if scope_type == "vendor":
                    raise ApplicationAuthorizationError(
                        "ベンダーは施設基準を参照のみ利用できます。"
                    )
                raise ApplicationAuthorizationError("所属法人が必要です。")
            self._require_tenant_store(store_id, tenant_id)
            kind = FacilityStandardNotificationKind(data.kind)
            with self._authorized(
                actor_user_id, scope_type, tenant_id, store_id, allow_write=True
            ) as (uow, now, _audit):
                version = self._require_version(
                    uow, data.requirement_version_id, standard_code=None, now=now
                )
                assessment_id = self._load_assessment_for_notification(
                    uow, data.assessment_id, store_id, version.id
                )
                notification = FacilityStandardNotification.draft(
                    id=FacilityStandardNotificationId(self._ids.new_id()),
                    kind=kind,
                    store_id=store_id,
                    requirement_version_id=version.id,
                    created_at=now,
                    assessment_id=assessment_id,
                    evidence_snapshots=self._snapshots(data.evidence_refs, now),
                    applicable_from=data.applicable_from,
                    applicable_to=data.applicable_to,
                )
                uow.facility.append_notification(
                    notification, recorded_at=now, recorded_by=actor_user_id
                )
                self._audit(
                    uow,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="facility_standard_notification",
                    resource_id=notification.id.value,
                    store_id=store_id.value,
                    after_summary={"kind": kind.value, "status": "preparing"},
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notification_item(notification)

    def _transition_notification(
        self,
        notification_id: str,
        store_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
        operation: str,
        assessment_id: str | None = None,
        evidence_refs: tuple[str, ...] | None = None,
    ) -> NotificationItem:
        """届出の状態遷移を実行し、改訂として追記する。"""
        try:
            target_store = StoreId.parse(store_id)
            if scope_type != "tenant" or tenant_id is None:
                if scope_type == "vendor":
                    raise ApplicationAuthorizationError(
                        "ベンダーは施設基準を参照のみ利用できます。"
                    )
                raise ApplicationAuthorizationError("所属法人が必要です。")
            self._require_tenant_store(target_store, tenant_id)
            with self._authorized(
                actor_user_id, scope_type, tenant_id, target_store, allow_write=True
            ) as (uow, now, _audit):
                current = self._load_notification_for_write(uow, notification_id, target_store)
                assessment_ref = (
                    self._load_assessment_for_notification(
                        uow, assessment_id, target_store, current.requirement_version_id
                    )
                    if assessment_id is not None
                    else None
                )
                snapshots = (
                    self._snapshots(evidence_refs, now) if evidence_refs is not None else None
                )
                if operation == "submit":
                    target_assessment_id = assessment_ref or current.assessment_id
                    linked = (
                        uow.facility.get_assessment(target_assessment_id)
                        if target_assessment_id is not None
                        else None
                    )
                    if (
                        linked is not None
                        and current.kind is not FacilityStandardNotificationKind.WITHDRAWAL
                        and not linked.is_satisfied()
                    ):
                        raise ApplicationValidationError(
                            "適合性評価が充足していないため届出を提出できません。",
                            details={"field": "assessment_id"},
                        )
                    if snapshots is None and not current.evidence_snapshots and linked is not None:
                        # 下書きに既存根拠がある場合は、評価側の根拠が空でも上書きしない。
                        snapshots = tuple(
                            EvidenceReferenceSnapshot(source_ref=ref, captured_at=now)
                            for ref in linked.evidence_source_refs()
                        )
                    if (
                        snapshots is not None
                        and current.status is FacilityStandardNotificationStatus.PREPARING
                    ):
                        current = current.revise_draft_evidence(snapshots)
                        snapshots = None
                    updated = current.submit(
                        submitted_at=now,
                        evidence_snapshots=snapshots,
                        assessment=linked,
                    )
                    audit_operation = "update"
                    if linked is not None:
                        after_extra = {"assessment_satisfied": linked.is_satisfied()}
                    else:
                        after_extra = None
                elif operation == "confirm":
                    if (
                        current.assessment_id is not None
                        and current.kind is not FacilityStandardNotificationKind.WITHDRAWAL
                    ):
                        linked_on_confirm = uow.facility.get_assessment(current.assessment_id)
                        if linked_on_confirm is not None and not linked_on_confirm.is_satisfied():
                            raise ApplicationValidationError(
                                "適合性評価が充足していないため届出を確認済みにできません。",
                                details={"field": "assessment_id"},
                            )
                    updated = current.confirm(confirmed_at=now)
                    audit_operation = "confirm"
                elif operation == "correct":
                    updated = current.begin_correction()
                    audit_operation = "update"
                elif operation == "withdraw":
                    updated = current.withdraw(withdrawn_at=now)
                    audit_operation = "update"
                else:  # pragma: no cover - 内部呼び出しのみ
                    raise ApplicationValidationError("不明な届出操作です。")
                uow.facility.append_notification(
                    updated, recorded_at=now, recorded_by=actor_user_id
                )
                after_summary: dict[str, object] = {
                    "status": updated.status.value,
                    "operation": operation,
                }
                if operation == "submit" and after_extra is not None:
                    after_summary.update(after_extra)
                self._audit(
                    uow,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    operation=audit_operation,
                    resource_type="facility_standard_notification",
                    resource_id=updated.id.value,
                    store_id=target_store.value,
                    after_summary=after_summary,
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notification_item(updated)

    def _notification_store(
        self, notification_id: str, scope_type: str, tenant_id: str | None
    ) -> str:
        """届出の対象店舗IDを解決し、他法人への漏えいを404で遮断する。"""
        parsed = FacilityStandardNotificationId.parse(notification_id)
        notification = self._queries.get_notification(parsed)
        if notification is None:
            raise ApplicationNotFoundError("対象の届出が見つかりません。")
        if scope_type == "tenant":
            if tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            store = self._store_queries.get_store(notification.store_id.value)
            if store is None or store.corporation_id != tenant_id:
                raise ApplicationNotFoundError("対象の届出が見つかりません。")
        return notification.store_id.value

    def submit_notification(
        self,
        notification_id: str,
        data: SubmitNotificationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem:
        """届出を提出し、提出時点の根拠スナップショットを固定する。"""
        store_id = self._notification_store(notification_id, scope_type, tenant_id)
        return self._transition_notification(
            notification_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="submit",
            assessment_id=data.assessment_id,
            evidence_refs=data.evidence_refs,
        )

    def confirm_notification(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem:
        """提出済みの届出を提出先の確認済みとして確定する。"""
        store_id = self._notification_store(notification_id, scope_type, tenant_id)
        return self._transition_notification(
            notification_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="confirm",
        )

    def begin_correction(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem:
        """提出済みの届出を補正中へ移す。再提出まで提出内容は固定される。"""
        store_id = self._notification_store(notification_id, scope_type, tenant_id)
        return self._transition_notification(
            notification_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="correct",
        )

    def withdraw_notification(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem:
        """届出を取り下げる。"""
        store_id = self._notification_store(notification_id, scope_type, tenant_id)
        return self._transition_notification(
            notification_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="withdraw",
        )

    def _verify_read(
        self,
        actor_id: str,
        scope_type: str,
        tenant_id: str | None,
        target_store_id: StoreId | None,
    ) -> None:
        """参照権限を読取専用接続で検証する。書込ロックは取得しない。

        店舗未指定の場合は法人管理者・閲覧者・店舗管理者（権限がある店舗に
        結果を絞る）に限り許可し、一般スタッフは拒否する。
        """
        try:
            if scope_type == "vendor":
                return
            if scope_type != "tenant" or tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            parsed_tenant = TenantId.parse(tenant_id)
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            actor_id_value = UserId.parse(actor_id).value
            tenant_actor = self._read_gateway.get_user(actor_id_value)
            if (
                tenant_actor is None
                or not tenant_actor.is_active_at(now)
                or not is_tenant_scope(tenant_actor.affiliation, parsed_tenant)
            ):
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            roles = {
                role.role
                for role in self._read_gateway.list_active_roles_for_user(actor_id_value, now.value)
                if is_tenant_scope(role.scope, parsed_tenant)
            }
            if (
                FacilityTenantRole.TENANT_ADMIN in roles
                or FacilityTenantRole.TENANT_VIEWER in roles
            ):
                return
            if target_store_id is not None and (
                self._read_gateway.get_active_store_admin(
                    tenant_id, actor_id_value, target_store_id.value
                )
                is not None
            ):
                return
            if target_store_id is None and self._read_gateway.list_active_store_admins_for_user(
                tenant_id, actor_id_value
            ):
                return
            raise ApplicationAuthorizationError("施設基準を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _allowed_read_store_ids(
        self,
        items: tuple[StoreId, ...],
        *,
        tenant_id: str,
        actor_user_id: str | None,
    ) -> set[str]:
        """参照者の権限（法人管理者/閲覧者 vs 店舗管理者）に応じて参照可能な店舗 ID を絞る。"""
        tenant_stores = self._tenant_store_ids(items, tenant_id)
        if actor_user_id is None or not tenant_stores:
            return tenant_stores
        try:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            parsed_tenant = TenantId.parse(tenant_id)
            actor_id_value = UserId.parse(actor_user_id).value
            actor = self._read_gateway.get_user(actor_id_value)
            if (
                actor is None
                or not actor.is_active_at(now)
                or not is_tenant_scope(actor.affiliation, parsed_tenant)
            ):
                raise ApplicationAuthorizationError("所属法人の有効なアカウントが必要です。")
            roles = {
                role.role
                for role in self._read_gateway.list_active_roles_for_user(actor_id_value, now.value)
                if is_tenant_scope(role.scope, parsed_tenant)
            }
            if (
                FacilityTenantRole.TENANT_ADMIN in roles
                or FacilityTenantRole.TENANT_VIEWER in roles
            ):
                return tenant_stores
            return {
                sid
                for sid in tenant_stores
                if self._read_gateway.get_active_store_admin(tenant_id, actor_id_value, sid)
                is not None
            }
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def list_external_summaries(
        self,
        store_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[ExternalSummaryItem, ...]:
        """対象店舗の外部実績サマリーを参照する。"""
        try:
            target = StoreId.parse(store_id)
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                # 他法人の存在漏えいを防ぐため、所属検証（404）を権限検証（403）より先に行う。
                self._require_tenant_store(target, tenant_id)
                if actor_user_id is not None:
                    self._verify_read(actor_user_id, scope_type, tenant_id, target)
            summaries = self._queries.list_summaries_for_store(target)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return tuple(_to_summary_item(item) for item in summaries)

    def _tenant_store_ids(self, items: tuple[StoreId, ...], tenant_id: str) -> set[str]:
        """一覧結果から自法人店舗のみを残す。"""
        allowed: set[str] = set()
        for store_id in set(items):
            store = self._store_queries.get_store(store_id.value)
            if store is not None and store.corporation_id == tenant_id:
                allowed.add(store_id.value)
        return allowed

    def list_assessments(
        self,
        query: ListFacilityStandardsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[ComplianceAssessmentItem, ...]:
        """適合性評価の履歴を参照する。"""
        try:
            store_id = StoreId.parse(query.store_id) if query.store_id is not None else None
            version_id = (
                FacilityStandardRequirementVersionId.parse(query.requirement_version_id)
                if query.requirement_version_id is not None
                else None
            )
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if store_id is not None:
                    self._require_tenant_store(store_id, tenant_id)
                    if actor_user_id is not None:
                        self._verify_read(actor_user_id, scope_type, tenant_id, store_id)
                elif actor_user_id is not None:
                    # 店舗未指定でも一般スタッフは拒否する（結果は下で担当権限に絞る）。
                    self._verify_read(actor_user_id, scope_type, tenant_id, None)
            items = self._queries.list_assessments(
                store_id=store_id, requirement_version_id=version_id
            )
            if scope_type == "tenant" and store_id is None:
                assert tenant_id is not None  # 直上で検証済み
                allowed = self._allowed_read_store_ids(
                    tuple(item.store_id for item in items),
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                )
                items = tuple(item for item in items if item.store_id.value in allowed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return tuple(_to_assessment_item(item) for item in items)

    def list_notifications(
        self,
        query: ListFacilityStandardsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[NotificationItem, ...]:
        """行政届出の履歴を参照する。"""
        try:
            store_id = StoreId.parse(query.store_id) if query.store_id is not None else None
            version_id = (
                FacilityStandardRequirementVersionId.parse(query.requirement_version_id)
                if query.requirement_version_id is not None
                else None
            )
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if store_id is not None:
                    self._require_tenant_store(store_id, tenant_id)
                    if actor_user_id is not None:
                        self._verify_read(actor_user_id, scope_type, tenant_id, store_id)
                elif actor_user_id is not None:
                    # 店舗未指定でも一般スタッフは拒否する（結果は下で担当権限に絞る）。
                    self._verify_read(actor_user_id, scope_type, tenant_id, None)
            items = self._queries.list_notifications(
                store_id=store_id, requirement_version_id=version_id
            )
            if scope_type == "tenant" and store_id is None:
                assert tenant_id is not None  # 直上で検証済み
                allowed = self._allowed_read_store_ids(
                    tuple(item.store_id for item in items),
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                )
                items = tuple(item for item in items if item.store_id.value in allowed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return tuple(_to_notification_item(item) for item in items)

    def get_notification(
        self,
        notification_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> NotificationItem:
        """行政届出1件の最新改訂を参照する。"""
        try:
            parsed = FacilityStandardNotificationId.parse(notification_id)
            notification = self._queries.get_notification(parsed)
            if notification is None:
                raise ApplicationNotFoundError("対象の届出が見つかりません。")
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                # 他法人の存在漏えいを防ぐため、所属検証（404）を権限検証（403）より先に行う。
                self._require_tenant_store(notification.store_id, tenant_id)
                if actor_user_id is not None:
                    self._verify_read(actor_user_id, scope_type, tenant_id, notification.store_id)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_notification_item(notification)
