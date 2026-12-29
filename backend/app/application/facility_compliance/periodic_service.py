"""定期行政報告・医療安全点検ユースケース。"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC

from app.application.facility_compliance.contracts import (
    DraftPeriodicReportInput,
    InspectionItemView,
    ListPeriodicReportsQuery,
    MedicalSafetyInspectionItemView,
    PeriodicReportItem,
    RecordInspectionInput,
    ReturnPeriodicReportInput,
    SubmitPeriodicReportInput,
)
from app.application.facility_compliance.ports import (
    FacilityAuthorizationReadGateway,
    FacilityStoreLookupPort,
    FacilityTenantRole,
    PeriodicReportQueryGateway,
    PeriodicReportUnitOfWork,
    PeriodicReportUnitOfWorkFactory,
    is_tenant_scope,
)
from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.facility_compliance.entities import (
    MedicalSafetyInspection,
    PeriodicRegulatoryReport,
)
from app.domain.facility_compliance.identifiers import (
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.value_objects import (
    MedicalSafetyInspectionItem,
    MedicalSafetyInspectionItemResult,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.foundation import AwareDatetime, DomainError
from app.domain.store.identifiers import StoreId


def _to_report_item(report: PeriodicRegulatoryReport) -> PeriodicReportItem:
    """定期行政報告を公開表現へ変換する。受理済みは提出控えがある場合のみである。"""
    return PeriodicReportItem(
        id=report.id.value,
        kind=report.kind.value,
        status=report.status.value,
        store_id=report.store_id.value,
        target_period_start=report.target_period_start,
        target_period_end=report.target_period_end,
        submission_deadline=report.submission_deadline,
        recipient=report.recipient,
        submission_copy_refs=tuple(report.submission_copy_refs),
        submitted_at=(
            report.submitted_at.value.astimezone(UTC) if report.submitted_at is not None else None
        ),
        accepted_at=(
            report.accepted_at.value.astimezone(UTC) if report.accepted_at is not None else None
        ),
        returned_at=(
            report.returned_at.value.astimezone(UTC) if report.returned_at is not None else None
        ),
        return_reason=report.return_reason,
        history=tuple(report.history),
        is_accepted=report.is_accepted(),
    )


def _to_inspection_item(inspection: MedicalSafetyInspection) -> MedicalSafetyInspectionItemView:
    """医療安全点検記録を公開表現へ変換する。"""
    return MedicalSafetyInspectionItemView(
        id=inspection.id.value,
        store_id=inspection.store_id.value,
        target_period_start=inspection.target_period_start,
        target_period_end=inspection.target_period_end,
        inspected_at=inspection.inspected_at.value.astimezone(UTC),
        inspected_by=inspection.inspected_by,
        guideline_ref=inspection.guideline_ref,
        procedure_refs=tuple(inspection.procedure_refs),
        findings=tuple(inspection.findings),
        items=tuple(
            InspectionItemView(
                item_code=item.item_code,
                item_name=item.item_name,
                result=item.result.value,
                note=item.note,
            )
            for item in inspection.items
        ),
        has_non_compliance=inspection.has_non_compliance(),
    )


class PeriodicReportService:
    """定期行政報告の提出・受理・差戻しと医療安全点検の記録・参照を管理する。"""

    def __init__(
        self,
        *,
        uow_factory: PeriodicReportUnitOfWorkFactory,
        queries: PeriodicReportQueryGateway,
        store_queries: FacilityStoreLookupPort,
        read_gateway: FacilityAuthorizationReadGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._read_gateway = read_gateway
        self._queries = queries
        self._store_queries = store_queries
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
    ) -> Iterator[tuple[PeriodicReportUnitOfWork, AwareDatetime, AuditMetadata]]:
        """法人管理者・担当店舗の店舗管理者（書込時）として認可し作業単位を返す。

        参照時は法人管理者・法人一般者に加え、担当店舗の店舗管理者と
        ベンダーを参照専用として許可する。権限外店舗の操作は拒否する。
        """
        try:
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                if scope_type == "vendor":
                    if allow_write:
                        raise ApplicationAuthorizationError(
                            "ベンダーは定期行政報告を参照のみ利用できます。"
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
                            "閲覧専用アカウントは定期行政報告の更新操作を実行できません。"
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
                raise ApplicationAuthorizationError("定期行政報告を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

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
            raise ApplicationAuthorizationError("定期行政報告を操作する権限がありません。")
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def _require_tenant_store(self, store_id: StoreId, tenant_id: str) -> None:
        """対象店舗が所属法人の店舗であることを検証する。他法人は404で遮断する。"""
        store = self._store_queries.get_store(store_id.value)
        if store is None or store.corporation_id != tenant_id:
            raise ApplicationNotFoundError("対象の店舗が見つかりません。")

    def _require_tenant(self, scope_type: str, tenant_id: str | None) -> str:
        """書込操作には所属法人を必須とする。"""
        if scope_type == "vendor":
            raise ApplicationAuthorizationError("ベンダーは定期行政報告を参照のみ利用できます。")
        if scope_type != "tenant" or tenant_id is None:
            raise ApplicationAuthorizationError("所属法人が必要です。")
        return tenant_id

    def _audit(
        self,
        uow: PeriodicReportUnitOfWork,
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

    def draft_report(
        self,
        data: DraftPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem:
        """定期行政報告の下書きを作成する。提出前は受理済みとして扱わない。"""
        try:
            tenant = self._require_tenant(scope_type, tenant_id)
            store_id = StoreId.parse(data.store_id)
            self._require_tenant_store(store_id, tenant)
            kind = PeriodicReportKind(data.kind)
            with self._authorized(
                actor_user_id, scope_type, tenant, store_id, allow_write=True
            ) as (uow, now, _audit):
                report = PeriodicRegulatoryReport.draft(
                    id=PeriodicRegulatoryReportId(self._ids.new_id()),
                    kind=kind,
                    store_id=store_id,
                    target_period_start=data.target_period_start,
                    target_period_end=data.target_period_end,
                    submission_deadline=data.submission_deadline,
                    recipient=data.recipient,
                    created_at=now,
                    submission_copy_refs=tuple(data.submission_copy_refs),
                )
                assert _audit.recorded_by is not None  # 認可時に記録者を設定済み
                uow.periodic.append_report(report, recorded_at=now, recorded_by=_audit.recorded_by)
                self._audit(
                    uow,
                    tenant_id=tenant,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="periodic_regulatory_report",
                    resource_id=report.id.value,
                    store_id=store_id.value,
                    after_summary={"kind": kind.value, "status": "preparing"},
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_report_item(report)

    def _report_store(self, report_id: str, scope_type: str, tenant_id: str | None) -> str:
        """報告の対象店舗IDを解決し、他法人への漏えいを404で遮断する。"""
        parsed = PeriodicRegulatoryReportId.parse(report_id)
        report = self._queries.get_report(parsed)
        if report is None:
            raise ApplicationNotFoundError("対象の報告が見つかりません。")
        if scope_type == "tenant":
            if tenant_id is None:
                raise ApplicationAuthorizationError("所属法人が必要です。")
            store = self._store_queries.get_store(report.store_id.value)
            if store is None or store.corporation_id != tenant_id:
                raise ApplicationNotFoundError("対象の報告が見つかりません。")
        return report.store_id.value

    def _transition_report(
        self,
        report_id: str,
        store_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
        operation: str,
        submission_copy_refs: tuple[str, ...] | None = None,
        return_reason: str | None = None,
    ) -> PeriodicReportItem:
        """報告の状態遷移を実行し、改訂として追記する。"""
        try:
            tenant = self._require_tenant(scope_type, tenant_id)
            target_store = StoreId.parse(store_id)
            self._require_tenant_store(target_store, tenant)
            with self._authorized(
                actor_user_id, scope_type, tenant, target_store, allow_write=True
            ) as (uow, now, _audit):
                parsed = PeriodicRegulatoryReportId.parse(report_id)
                current = uow.periodic.get_report(parsed)
                if current is None or current.store_id != target_store:
                    raise ApplicationNotFoundError("対象の報告が見つかりません。")
                if operation == "submit":
                    updated = current.submit(
                        submitted_at=now,
                        submission_copy_refs=submission_copy_refs,
                    )
                    audit_operation = "update"
                elif operation == "accept":
                    updated = current.accept(accepted_at=now)
                    audit_operation = "confirm"
                elif operation == "return":
                    assert return_reason is not None  # 差戻し時のみ参照する
                    updated = current.return_for_correction(
                        returned_at=now, return_reason=return_reason
                    )
                    audit_operation = "update"
                else:  # pragma: no cover - 内部呼び出しのみ
                    raise ApplicationAuthorizationError("不明な報告操作です。")
                assert _audit.recorded_by is not None  # 認可時に記録者を設定済み
                uow.periodic.append_report(updated, recorded_at=now, recorded_by=_audit.recorded_by)
                self._audit(
                    uow,
                    tenant_id=tenant,
                    actor_user_id=actor_user_id,
                    operation=audit_operation,
                    resource_type="periodic_regulatory_report",
                    resource_id=updated.id.value,
                    store_id=target_store.value,
                    after_summary={"status": updated.status.value, "operation": operation},
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_report_item(updated)

    def submit_report(
        self,
        report_id: str,
        data: SubmitPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem:
        """報告を提出し、提出控えを固定する。"""
        store_id = self._report_store(report_id, scope_type, tenant_id)
        return self._transition_report(
            report_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="submit",
            submission_copy_refs=data.submission_copy_refs,
        )

    def accept_report(
        self,
        report_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem:
        """提出済みの報告を提出先の受理済みとして確定する。"""
        store_id = self._report_store(report_id, scope_type, tenant_id)
        return self._transition_report(
            report_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="accept",
        )

    def return_report(
        self,
        report_id: str,
        data: ReturnPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem:
        """提出済みの報告を差戻し、差戻し理由を記録する。"""
        store_id = self._report_store(report_id, scope_type, tenant_id)
        return self._transition_report(
            report_id,
            store_id,
            actor_user_id=actor_user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
            operation="return",
            return_reason=data.return_reason,
        )

    def record_inspection(
        self,
        data: RecordInspectionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> MedicalSafetyInspectionItemView:
        """店舗ごと・対象期間ごとの医療安全点検結果を記録する。"""
        try:
            tenant = self._require_tenant(scope_type, tenant_id)
            store_id = StoreId.parse(data.store_id)
            self._require_tenant_store(store_id, tenant)
            with self._authorized(
                actor_user_id, scope_type, tenant, store_id, allow_write=True
            ) as (uow, now, _audit):
                inspection = MedicalSafetyInspection(
                    id=MedicalSafetyInspectionId(self._ids.new_id()),
                    store_id=store_id,
                    target_period_start=data.target_period_start,
                    target_period_end=data.target_period_end,
                    inspected_at=now,
                    inspected_by=(
                        data.inspected_by if data.inspected_by is not None else actor_user_id
                    ),
                    guideline_ref=data.guideline_ref,
                    items=tuple(
                        MedicalSafetyInspectionItem(
                            item_code=item.item_code,
                            item_name=item.item_name,
                            result=MedicalSafetyInspectionItemResult(item.result),
                            note=item.note,
                        )
                        for item in data.items
                    ),
                    procedure_refs=tuple(data.procedure_refs),
                    findings=tuple(data.findings),
                )
                uow.periodic.add_inspection(inspection)
                self._audit(
                    uow,
                    tenant_id=tenant,
                    actor_user_id=actor_user_id,
                    operation="create",
                    resource_type="medical_safety_inspection",
                    resource_id=inspection.id.value,
                    store_id=store_id.value,
                    after_summary={
                        "has_non_compliance": inspection.has_non_compliance(),
                        "non_compliant_count": len(inspection.non_compliant_items()),
                    },
                    now=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_inspection_item(inspection)

    def _tenant_store_ids(self, items: tuple[StoreId, ...], tenant_id: str) -> set[str]:
        """一覧結果から自法人店舗のみを残す。"""
        allowed: set[str] = set()
        for store_id in set(items):
            store = self._store_queries.get_store(store_id.value)
            if store is not None and store.corporation_id == tenant_id:
                allowed.add(store_id.value)
        return allowed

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

    def list_reports(
        self,
        query: ListPeriodicReportsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[PeriodicReportItem, ...]:
        """定期行政報告の履歴を参照する。"""
        try:
            store_id = StoreId.parse(query.store_id) if query.store_id is not None else None
            kind = PeriodicReportKind(query.kind) if query.kind is not None else None
            status = PeriodicReportStatus(query.status) if query.status is not None else None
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
            items = self._queries.list_reports(store_id=store_id, kind=kind, status=status)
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
        return tuple(_to_report_item(item) for item in items)

    def get_report(
        self,
        report_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> PeriodicReportItem:
        """定期行政報告1件の最新改訂を参照する。"""
        try:
            parsed = PeriodicRegulatoryReportId.parse(report_id)
            report = self._queries.get_report(parsed)
            if report is None:
                raise ApplicationNotFoundError("対象の報告が見つかりません。")
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                self._require_tenant_store(report.store_id, tenant_id)
                if actor_user_id is not None:
                    self._verify_read(actor_user_id, scope_type, tenant_id, report.store_id)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_report_item(report)

    def list_inspections(
        self,
        store_id: str | None,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[MedicalSafetyInspectionItemView, ...]:
        """医療安全点検の履歴を参照する。"""
        try:
            target = StoreId.parse(store_id) if store_id is not None else None
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                if target is not None:
                    self._require_tenant_store(target, tenant_id)
                    if actor_user_id is not None:
                        self._verify_read(actor_user_id, scope_type, tenant_id, target)
                elif actor_user_id is not None:
                    # 店舗未指定でも一般スタッフは拒否する（結果は下で担当権限に絞る）。
                    self._verify_read(actor_user_id, scope_type, tenant_id, None)
            items = self._queries.list_inspections(store_id=target)
            if scope_type == "tenant" and target is None:
                assert tenant_id is not None  # 直上で検証済み
                allowed = self._allowed_read_store_ids(
                    tuple(item.store_id for item in items),
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                )
                items = tuple(item for item in items if item.store_id.value in allowed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return tuple(_to_inspection_item(item) for item in items)
