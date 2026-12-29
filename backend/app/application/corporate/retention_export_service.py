"""解約・廃業時の法定保存データ出力（承認→出力→引渡し→受領→復元確認）ユースケース。"""

from datetime import UTC

from app.application.corporate.contracts import (
    ApproveRetentionExportInput,
    ConfirmRestoreRetentionExportInput,
    CreateRetentionExportInput,
    ExportRetentionExportInput,
    HandoverRetentionExportInput,
    ListRetentionExportsQuery,
    ReceiveRetentionExportInput,
    RetentionExportItem,
)
from app.application.corporate.ports import (
    CorporationQueryGateway,
    RetentionExportQueryGateway,
    RetentionExportUnitOfWorkFactory,
)
from app.application.foundation.audit import normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import RetentionExportJob
from app.domain.corporate.identifiers import CorporationId, RetentionExportId
from app.domain.corporate.primitives import (
    CustodianName,
    RetentionExportIdempotencyKey,
)
from app.domain.corporate.value_objects import (
    RetentionExportStatus,
    RetentionRecordType,
    RetentionScope,
)
from app.domain.foundation import AwareDatetime, DomainError, DomainValidationError
from app.domain.store.identifiers import StoreId


def _parse_record_type(raw: str) -> RetentionRecordType:
    try:
        return RetentionRecordType(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "法定保存の対象記録種別が不正です。", details={"field": "record_types"}
        ) from exc


def _parse_status(raw: str) -> RetentionExportStatus:
    try:
        return RetentionExportStatus(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "法定保存出力の状態が不正です。", details={"field": "status"}
        ) from exc


def _to_item(
    job: RetentionExportJob,
    *,
    evidence: str | None = None,
    recorded_by: str | None = None,
) -> RetentionExportItem:
    approved_at = job.approved_at.value.astimezone(UTC) if job.approved_at is not None else None
    exported_at = job.exported_at.value.astimezone(UTC) if job.exported_at is not None else None
    handed_over_at = (
        job.handed_over_at.value.astimezone(UTC) if job.handed_over_at is not None else None
    )
    received_at = job.received_at.value.astimezone(UTC) if job.received_at is not None else None
    restore_verified_at = (
        job.restore_verified_at.value.astimezone(UTC)
        if job.restore_verified_at is not None
        else None
    )
    return RetentionExportItem(
        id=job.id.value,
        corporation_id=job.corporation_id.value,
        store_ids=tuple(sorted(item.value for item in job.scope.store_ids)),
        record_types=tuple(sorted(item.value for item in job.scope.record_types)),
        retention_until=job.scope.retention_until,
        custodian_name=job.scope.custodian_name.value,
        status=job.status.value,
        storage_contract_confirmed=job.storage_contract_confirmed,
        record_counts=tuple(
            sorted((item.value, count) for item, count in job.record_counts.items())
        ),
        approved_by=job.approved_by.value if job.approved_by is not None else None,
        approved_at=approved_at,
        exported_at=exported_at,
        idempotency_key=(job.idempotency_key.value if job.idempotency_key is not None else None),
        handed_over_at=handed_over_at,
        received_by=job.received_by.value if job.received_by is not None else None,
        received_at=received_at,
        restore_verified_by=(
            job.restore_verified_by.value if job.restore_verified_by is not None else None
        ),
        restore_verified_at=restore_verified_at,
        evidence=evidence,
        recorded_by=recorded_by,
    )


def _ensure_actor_allowed(
    *,
    scope_type: str,
    tenant_id: str | None,
    corporation_id: str,
) -> None:
    if scope_type == "vendor":
        return
    if scope_type != "tenant":
        raise ApplicationAuthorizationError("実行権限がありません。")
    if tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    if tenant_id != corporation_id:
        raise ApplicationAuthorizationError(
            "対象外法人の法定保存出力は実行できません。",
            conceal_as_not_found=True,
        )


class RetentionExportService:
    """法定保存出力の作成・承認・出力・引渡し・受領・復元確認を担う。"""

    def __init__(
        self,
        *,
        uow_factory: RetentionExportUnitOfWorkFactory,
        query_gateway: RetentionExportQueryGateway,
        corporation_gateway: CorporationQueryGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._queries = query_gateway
        self._corporations = corporation_gateway
        self._clock = clock
        self._ids = id_generator

    def create_export(
        self,
        data: CreateRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """法定保存出力の準備状態を作成する。"""
        try:
            _ensure_actor_allowed(
                scope_type=scope_type,
                tenant_id=tenant_id,
                corporation_id=data.corporation_id,
            )
            if not data.store_ids:
                raise ApplicationValidationError(
                    "法定保存の対象店舗を 1 つ以上指定してください。",
                    details={"field": "store_ids"},
                )
            if not data.record_types:
                raise ApplicationValidationError(
                    "法定保存の対象記録種別を 1 つ以上指定してください。",
                    details={"field": "record_types"},
                )
            scope = RetentionScope(
                corporation_id=CorporationId.parse(data.corporation_id),
                store_ids=frozenset(StoreId.parse(raw) for raw in data.store_ids),
                record_types=frozenset(_parse_record_type(raw) for raw in data.record_types),
                retention_until=data.retention_until,
                custodian_name=CustodianName(data.custodian_name),
            )
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            if self._corporations.get_corporation(data.corporation_id) is None:
                raise ApplicationNotFoundError("指定された法人が見つかりません。")
            job = RetentionExportJob.initiate(
                id=RetentionExportId(self._ids.new_id()),
                corporation_id=CorporationId.parse(data.corporation_id),
                scope=scope,
                storage_contract_confirmed=data.storage_contract_confirmed,
            )
            now = AwareDatetime(self._clock.now())
            with self._uow_factory() as uow:
                # TOCTOU 回避: 書き込みロック内で所属を再読込して検証する。
                for store_id in sorted(scope.store_ids, key=lambda item: item.value):
                    scope.ensure_contains_store(store_id)
                    owner_corp = uow.retention_exports.get_store_corporation_id(store_id.value)
                    if owner_corp is None:
                        raise ApplicationNotFoundError(
                            "出力対象の店舗が見つかりません。",
                            details={"store_id": store_id.value, "field": "store_ids"},
                        )
                    if owner_corp != data.corporation_id:
                        raise ApplicationValidationError(
                            "出力対象の店舗は出力対象法人に所属している必要があります。",
                            details={"store_id": store_id.value, "field": "store_ids"},
                        )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=data.corporation_id,
                        at=now,
                    )
                uow.retention_exports.add(job, recorded_by=recorded_by, evidence=evidence)
                uow.add_audit_log(
                    tenant_id=data.corporation_id,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="create",
                    resource_type="retention_export",
                    resource_id=job.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "status": "preparing",
                        "store_ids": sorted(data.store_ids),
                        "record_types": sorted(data.record_types),
                        "retention_until": data.retention_until.isoformat(),
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(job, evidence=evidence, recorded_by=recorded_by)

    def approve_export(
        self,
        export_id: str,
        data: ApproveRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """準備状態の出力手続を承認済みにする。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            now = AwareDatetime(self._clock.now())
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                # TOCTOU 回避: 書き込みロック内で最新状態を再読込してから遷移する。
                current = uow.retention_exports.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    corporation_id=current.corporation_id.value,
                )
                approved = current.approve(
                    approved_by=UserId(actor_user_id),
                    approved_at=now,
                )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.corporation_id.value,
                        at=now,
                    )
                uow.retention_exports.save(approved, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="confirm",
                    resource_type="retention_export",
                    resource_id=approved.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={"status": "approved"},
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(approved, evidence=evidence, recorded_by=recorded_by)

    def export_output(
        self,
        export_id: str,
        data: ExportRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """承認済みの手続を出力済みにする。同じ冪等キーの再試行は同一結果を返す。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            now = AwareDatetime(self._clock.now())
            key = RetentionExportIdempotencyKey(data.idempotency_key)
            counts = {_parse_record_type(raw): count for raw, count in data.record_counts}
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.retention_exports.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    corporation_id=current.corporation_id.value,
                )
                exported = current.export(
                    idempotency_key=key, exported_at=now, record_counts=counts
                )
                if exported is current:
                    stored_evidence, stored_recorded_by = uow.retention_exports.get_audit_fields(
                        parsed
                    )
                    return _to_item(
                        exported, evidence=stored_evidence, recorded_by=stored_recorded_by
                    )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.corporation_id.value,
                        at=now,
                    )
                uow.retention_exports.save(exported, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="export",
                    resource_type="retention_export",
                    resource_id=exported.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "status": "exported",
                        "idempotency_key": key.value,
                        "record_counts": sorted(
                            (record_type.value, count) for record_type, count in counts.items()
                        ),
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(exported, evidence=evidence, recorded_by=recorded_by)

    def hand_over_output(
        self,
        export_id: str,
        data: HandoverRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """出力済みデータを保管担当者へ引き渡す。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            now = AwareDatetime(self._clock.now())
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.retention_exports.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    corporation_id=current.corporation_id.value,
                )
                handed_over = current.hand_over(handed_over_at=now)
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.corporation_id.value,
                        at=now,
                    )
                uow.retention_exports.save(handed_over, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="update",
                    resource_type="retention_export",
                    resource_id=handed_over.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={"status": "handed_over"},
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(handed_over, evidence=evidence, recorded_by=recorded_by)

    def receive_output(
        self,
        export_id: str,
        data: ReceiveRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """保管担当者の受領を記録する。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            now = AwareDatetime(self._clock.now())
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.retention_exports.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    corporation_id=current.corporation_id.value,
                )
                received = current.receive(received_by=UserId(actor_user_id), received_at=now)
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.corporation_id.value,
                        at=now,
                    )
                uow.retention_exports.save(received, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="update",
                    resource_type="retention_export",
                    resource_id=received.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={"status": "received"},
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(received, evidence=evidence, recorded_by=recorded_by)

    def confirm_restore(
        self,
        export_id: str,
        data: ConfirmRestoreRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """復元確認を記録する。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            now = AwareDatetime(self._clock.now())
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.retention_exports.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    corporation_id=current.corporation_id.value,
                )
                restored = current.confirm_restore(
                    verified_by=UserId(actor_user_id), verified_at=now
                )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.corporation_id.value,
                        at=now,
                    )
                uow.retention_exports.save(restored, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="update",
                    resource_type="retention_export",
                    resource_id=restored.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={"status": "restored"},
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(restored, evidence=evidence, recorded_by=recorded_by)

    def get_export(
        self,
        export_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem:
        """出力手続1件を取得し、対象外法人の参照を拒否する。"""
        try:
            parsed = RetentionExportId.parse(export_id)
            job = self._queries.get(parsed)
            if job is None:
                raise ApplicationNotFoundError("指定された法定保存出力が見つかりません。")
            _ensure_actor_allowed(
                scope_type=scope_type,
                tenant_id=tenant_id,
                corporation_id=job.corporation_id.value,
            )
            evidence, recorded_by = self._queries.get_audit_fields(parsed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(job, evidence=evidence, recorded_by=recorded_by)

    def list_exports(
        self,
        query: ListRetentionExportsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[RetentionExportItem, ...]:
        """条件に一致する出力手続を作成順に取得し、テナント境界で絞り込む。"""
        try:
            if scope_type not in ("vendor", "tenant"):
                raise ApplicationAuthorizationError("実行権限がありません。")
            corporation = (
                CorporationId.parse(query.corporation_id)
                if query.corporation_id is not None
                else None
            )
            status = _parse_status(query.status) if query.status is not None else None
            if scope_type == "tenant":
                if tenant_id is None:
                    raise ApplicationAuthorizationError("所属法人が必要です。")
                corporation = CorporationId.parse(tenant_id)
            items = self._queries.list_history(
                corporation_id=corporation,
                status=status.value if status is not None else None,
            )
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        allowed: tuple[RetentionExportJob, ...] = items
        if scope_type == "tenant" and tenant_id is not None:
            allowed = tuple(item for item in items if tenant_id == item.corporation_id.value)
        results: list[RetentionExportItem] = []
        for item in allowed:
            evidence, recorded_by = self._queries.get_audit_fields(item.id)
            results.append(_to_item(item, evidence=evidence, recorded_by=recorded_by))
        return tuple(results)
