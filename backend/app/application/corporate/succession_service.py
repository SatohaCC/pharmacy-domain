"""データ承継の下書き・承認・実行・店舗コピー記録ユースケース。"""

from datetime import UTC, date, timedelta
from zoneinfo import ZoneInfo

from app.application.corporate.commands import (
    _effective_date as _corp_effective_date,
)
from app.application.corporate.commands import (
    _next_recorded_time as _corp_next_recorded_time,
)
from app.application.corporate.commands import (
    parse_status,
    to_application_error,
    to_corporation_item,
)
from app.application.corporate.contracts import (
    ApproveSuccessionInput,
    ChangeCorporationStatusInput,
    CorporationItem,
    ExecuteSuccessionInput,
    InitiateSuccessionInput,
    ListSuccessionsQuery,
    RecordSuccessionCopyInput,
    SuccessionItem,
)
from app.application.corporate.ports import (
    CorporationQueryGateway,
    DataSuccessionQueryGateway,
    DataSuccessionUnitOfWorkFactory,
)
from app.application.foundation.audit import AuditMetadata, normalize_evidence
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import CorporationStatus
from app.domain.corporate.exceptions import (
    CorporateRelationNotFoundError,
    CorporationNotFoundError,
    InvalidCorporationTransitionError,
)
from app.domain.corporate.identifiers import CorporationId, DataSuccessionId
from app.domain.corporate.succession import (
    ConsentPolicy,
    DataSuccession,
    StoreIdContinuity,
    SuccessionIdempotencyKey,
    SuccessionKind,
    SuccessionRecordType,
    SuccessionScope,
    SuccessionStatus,
    guard_no_retroactive_modification,
)
from app.domain.foundation import AwareDatetime, DomainError, DomainValidationError
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import StoreChangeKind

_JAPAN_TIME = ZoneInfo("Asia/Tokyo")


def _parse_kind(raw: str) -> SuccessionKind:
    try:
        return SuccessionKind(raw)
    except ValueError as exc:
        raise DomainValidationError("承継種別が不正です。", details={"field": "kind"}) from exc


def _parse_continuity(raw: str) -> StoreIdContinuity:
    try:
        return StoreIdContinuity(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "店舗ID継続判断が不正です。", details={"field": "store_id_continuity"}
        ) from exc


def _parse_record_type(raw: str) -> SuccessionRecordType:
    try:
        return SuccessionRecordType(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "承継対象の記録種別が不正です。", details={"field": "record_types"}
        ) from exc


def _parse_consent(raw: str) -> ConsentPolicy:
    try:
        return ConsentPolicy(raw)
    except ValueError as exc:
        raise DomainValidationError(
            "同意・共同利用方針が不正です。", details={"field": "consent_policy"}
        ) from exc


def _parse_status(raw: str) -> SuccessionStatus:
    try:
        return SuccessionStatus(raw)
    except ValueError as exc:
        raise DomainValidationError("承継状態が不正です。", details={"field": "status"}) from exc


def _to_item(
    succession: DataSuccession,
    *,
    evidence: str | None = None,
    recorded_by: str | None = None,
) -> SuccessionItem:
    approved_at = (
        succession.approved_at.value.astimezone(UTC) if succession.approved_at is not None else None
    )
    executed_at = (
        succession.executed_at.value.astimezone(UTC) if succession.executed_at is not None else None
    )
    return SuccessionItem(
        id=succession.id.value,
        kind=succession.kind.value,  # type: ignore[typeddict-item]
        source_corporation_id=succession.source_corporation_id.value,
        target_corporation_id=succession.target_corporation_id.value,
        migration_date=succession.migration_date,
        store_id_continuity=succession.store_id_continuity.value,  # type: ignore[typeddict-item]
        store_ids=tuple(sorted(item.value for item in succession.scope.store_ids)),
        record_types=tuple(sorted(item.value for item in succession.scope.record_types)),
        consent_policy=succession.scope.consent_policy.value,  # type: ignore[typeddict-item]
        status=succession.status.value,  # type: ignore[typeddict-item]
        approved_by=succession.approved_by.value if succession.approved_by is not None else None,
        approved_at=approved_at,
        executed_at=executed_at,
        idempotency_key=(
            succession.idempotency_key.value if succession.idempotency_key is not None else None
        ),
        copied_store_ids=tuple(sorted(item.value for item in succession.id_mapping)),
        pending_store_ids=tuple(sorted(item.value for item in succession.pending_store_ids)),
        id_mapping=tuple(
            sorted((source.value, target.value) for source, target in succession.id_mapping.items())
        ),
        evidence=evidence,
        recorded_by=recorded_by,
    )


def _ensure_actor_allowed(
    *,
    scope_type: str,
    tenant_id: str | None,
    source_corporation_id: str,
    target_corporation_id: str,
    require_participant: bool = True,
    require_source: bool = False,
) -> None:
    """書込操作は承継元法人の管理者（またはベンダー管理者）のみ許可する。

    承継先法人は当事者として参照はできるが、承継元への同意・関与なしに
    下書き作成・承認・実行・コピー記録を単独で行うことはできない。
    非当事者法人には存在を隠蔽する。
    """
    if scope_type == "vendor":
        return
    if scope_type != "tenant":
        raise ApplicationAuthorizationError("実行権限がありません。")
    if tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    if tenant_id not in {source_corporation_id, target_corporation_id}:
        if require_participant:
            raise ApplicationAuthorizationError(
                "当事者法人以外の承継は実行できません。",
                conceal_as_not_found=True,
            )
        return
    if require_source and tenant_id != source_corporation_id:
        raise ApplicationAuthorizationError(
            "データ承継の書込操作は承継元法人の管理者のみ実行できます。"
        )


class DataSuccessionService:
    """データ承継の下書き・承認・実行・照合を担う。"""

    def __init__(
        self,
        *,
        uow_factory: DataSuccessionUnitOfWorkFactory,
        query_gateway: DataSuccessionQueryGateway,
        corporation_gateway: CorporationQueryGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._queries = query_gateway
        self._corporations = corporation_gateway
        self._clock = clock
        self._ids = id_generator

    def initiate_succession(
        self,
        data: InitiateSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem:
        """承継の下書きを作成する。"""
        try:
            _ensure_actor_allowed(
                scope_type=scope_type,
                tenant_id=tenant_id,
                source_corporation_id=data.source_corporation_id,
                target_corporation_id=data.target_corporation_id,
                require_source=True,
            )
            kind = _parse_kind(data.kind)
            continuity = _parse_continuity(data.store_id_continuity)
            consent = _parse_consent(data.consent_policy)
            if not data.store_ids:
                raise ApplicationValidationError(
                    "承継対象の店舗を 1 つ以上指定してください。",
                    details={"field": "store_ids"},
                )
            if not data.record_types:
                raise ApplicationValidationError(
                    "承継対象の記録種別を 1 つ以上指定してください。",
                    details={"field": "record_types"},
                )
            scope = SuccessionScope(
                store_ids=frozenset(StoreId.parse(raw) for raw in data.store_ids),
                record_types=frozenset(_parse_record_type(raw) for raw in data.record_types),
                consent_policy=consent,
            )
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            if self._corporations.get_corporation(data.source_corporation_id) is None:
                raise ApplicationNotFoundError("承継元法人が見つかりません。")
            if self._corporations.get_corporation(data.target_corporation_id) is None:
                raise ApplicationNotFoundError("承継先法人が見つかりません。")
            succession = DataSuccession.initiate(
                id=DataSuccessionId(self._ids.new_id()),
                kind=kind,
                source_corporation_id=CorporationId.parse(data.source_corporation_id),
                target_corporation_id=CorporationId.parse(data.target_corporation_id),
                migration_date=data.migration_date,
                store_id_continuity=continuity,
                scope=scope,
            )
            now = AwareDatetime(self._clock.now())
            with self._uow_factory() as uow:
                for store_id in sorted(scope.store_ids, key=lambda item: item.value):
                    owner_corp = uow.successions.get_store_corporation_id(store_id.value)
                    if owner_corp is None:
                        raise ApplicationNotFoundError(
                            "承継対象の店舗が見つかりません。",
                            details={"store_id": store_id.value, "field": "store_ids"},
                        )
                    if owner_corp != data.source_corporation_id:
                        raise ApplicationValidationError(
                            "承継対象の店舗は承継元法人に所属している必要があります。",
                            details={"store_id": store_id.value, "field": "store_ids"},
                        )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=data.source_corporation_id,
                        at=now,
                    )
                uow.successions.add(succession, recorded_by=recorded_by, evidence=evidence)
                uow.add_audit_log(
                    tenant_id=data.source_corporation_id,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="create",
                    resource_type="data_succession",
                    resource_id=succession.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "kind": kind.value,
                        "target_corporation_id": data.target_corporation_id,
                        "migration_date": data.migration_date.isoformat(),
                        "store_id_continuity": continuity.value,
                        "store_ids": sorted(data.store_ids),
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(succession, evidence=evidence, recorded_by=recorded_by)

    def approve_succession(
        self,
        succession_id: str,
        data: ApproveSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem:
        """下書きの承継を承認済みにする。"""
        try:
            parsed = DataSuccessionId.parse(succession_id)
            now = AwareDatetime(self._clock.now())
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.successions.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定されたデータ承継が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    source_corporation_id=current.source_corporation_id.value,
                    target_corporation_id=current.target_corporation_id.value,
                    require_source=True,
                )
                approved = current.approve(
                    approved_by=UserId(actor_user_id),
                    approved_at=now,
                )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.source_corporation_id.value,
                        at=now,
                    )
                uow.successions.save(approved, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.source_corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="confirm",
                    resource_type="data_succession",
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

    def execute_succession(
        self,
        succession_id: str,
        data: ExecuteSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem:
        """承認済みの承継を実行済みにする。同じ冪等キーの再試行は同一結果を返す。"""
        try:
            parsed = DataSuccessionId.parse(succession_id)
            now = AwareDatetime(self._clock.now())
            key = SuccessionIdempotencyKey(data.idempotency_key)
            evidence = normalize_evidence(data.evidence)
            recorded_by = data.recorded_by or actor_user_id
            with self._uow_factory() as uow:
                current = uow.successions.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定されたデータ承継が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    source_corporation_id=current.source_corporation_id.value,
                    target_corporation_id=current.target_corporation_id.value,
                    require_source=True,
                )
                executed = current.execute(idempotency_key=key, executed_at=now)
                if executed is current:
                    stored_evidence, stored_recorded_by = uow.successions.get_audit_fields(parsed)
                    return _to_item(
                        executed,
                        evidence=stored_evidence,
                        recorded_by=stored_recorded_by,
                    )
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.source_corporation_id.value,
                        at=now,
                    )
                uow.successions.save(executed, evidence=evidence, recorded_by=recorded_by)
                uow.add_audit_log(
                    tenant_id=current.source_corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="update",
                    resource_type="data_succession",
                    resource_id=executed.id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "status": "executed",
                        "idempotency_key": key.value,
                        "pending_store_ids": sorted(
                            item.value for item in executed.pending_store_ids
                        ),
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(executed, evidence=evidence, recorded_by=recorded_by)

    def record_store_copy(
        self,
        succession_id: str,
        data: RecordSuccessionCopyInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem:
        """店舗単位のコピー結果を記録する。範囲外・重複を拒否し、再開対象を残す。"""
        try:
            parsed = DataSuccessionId.parse(succession_id)
            source_store_id = StoreId.parse(data.source_store_id)
            target_store_id = StoreId.parse(data.target_store_id)
            now = AwareDatetime(self._clock.now())
            with self._uow_factory() as uow:
                current = uow.successions.get(parsed)
                if current is None:
                    raise ApplicationNotFoundError("指定されたデータ承継が見つかりません。")
                _ensure_actor_allowed(
                    scope_type=scope_type,
                    tenant_id=tenant_id,
                    source_corporation_id=current.source_corporation_id.value,
                    target_corporation_id=current.target_corporation_id.value,
                    require_source=True,
                )
                if current.status != SuccessionStatus.EXECUTED:
                    raise ApplicationValidationError(
                        "実行済みの承継にのみコピー結果を記録できます。",
                        details={"field": "status"},
                    )
                target_owner = uow.successions.get_store_corporation_id(target_store_id.value)
                if target_owner is None:
                    raise ApplicationNotFoundError(
                        "コピー先店舗が見つかりません。",
                        details={"store_id": data.target_store_id, "field": "target_store_id"},
                    )
                if (
                    current.store_id_continuity == StoreIdContinuity.ISSUE_NEW
                    and target_owner != current.target_corporation_id.value
                ):
                    raise ApplicationValidationError(
                        "新規店舗IDは承継先法人に所属している必要があります。",
                        details={"store_id": data.target_store_id, "field": "target_store_id"},
                    )
                updated = current.record_store_copy(source_store_id, target_store_id)
                stored_evidence, _ = uow.successions.get_audit_fields(parsed)
                on_behalf = None
                if scope_type == "vendor":
                    on_behalf = uow.find_active_delegated_session(
                        vendor_user_id=actor_user_id,
                        tenant_id=current.source_corporation_id.value,
                        at=now,
                    )
                uow.successions.save(updated, evidence=stored_evidence, recorded_by=actor_user_id)
                uow.add_audit_log(
                    tenant_id=current.source_corporation_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=on_behalf,
                    operation_type="update",
                    resource_type="data_succession",
                    resource_id=updated.id.value,
                    store_id=data.source_store_id,
                    outcome="success",
                    after_summary={
                        "source_store_id": data.source_store_id,
                        "target_store_id": data.target_store_id,
                        "pending_store_ids": sorted(
                            item.value for item in updated.pending_store_ids
                        ),
                    },
                    occurred_at=now,
                )
                uow.commit()
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(updated, evidence=stored_evidence, recorded_by=actor_user_id)

    def get_succession(
        self,
        succession_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem:
        """承継1件を取得し、承認済み範囲外の参照を拒否する。"""
        try:
            parsed = DataSuccessionId.parse(succession_id)
            succession = self._queries.get(parsed)
            if succession is None:
                raise ApplicationNotFoundError("指定されたデータ承継が見つかりません。")
            _ensure_actor_allowed(
                scope_type=scope_type,
                tenant_id=tenant_id,
                source_corporation_id=succession.source_corporation_id.value,
                target_corporation_id=succession.target_corporation_id.value,
            )
            evidence, recorded_by = self._queries.get_audit_fields(parsed)
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return _to_item(succession, evidence=evidence, recorded_by=recorded_by)

    def list_successions(
        self,
        query: ListSuccessionsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[SuccessionItem, ...]:
        """条件に一致する承継を追記順に取得し、テナント境界で絞り込む。"""
        try:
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
            allowed: tuple[DataSuccession, ...] = items
            if scope_type == "tenant" and tenant_id is not None:
                allowed = tuple(
                    item
                    for item in items
                    if tenant_id
                    in {item.source_corporation_id.value, item.target_corporation_id.value}
                )
            audit_fields_by_id = self._queries.list_audit_fields(tuple(item.id for item in allowed))
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        results: list[SuccessionItem] = []
        for item in allowed:
            evidence, recorded_by = audit_fields_by_id.get(item.id, (None, None))
            results.append(_to_item(item, evidence=evidence, recorded_by=recorded_by))
        return tuple(results)

    def check_retroactive_modification(
        self,
        succession_id: str,
        *,
        record_date: date,
        confirmed: bool,
        scope_type: str,
        tenant_id: str | None,
    ) -> bool:
        """遡及修正の可否を判定する。拒否対象の場合は例外を送出する。"""
        succession = self.get_succession(succession_id, scope_type=scope_type, tenant_id=tenant_id)
        try:
            guard_no_retroactive_modification(
                record_date, succession.migration_date, confirmed=confirmed
            )
        except DomainError as exc:
            raise from_domain_error(exc) from exc
        return True

    def merge_corporation(
        self,
        corporation_id: str,
        data: ChangeCorporationStatusInput,
        *,
        actor_user_id: str,
    ) -> CorporationItem:
        """合併確定・監査記録・関係終了・店舗所属切替を単一トランザクションで原子的に実行する。"""
        next_status = parse_status(data.status)
        try:
            dissolved_id = CorporationId.parse(corporation_id)
            if data.surviving_corporation_id is None:
                raise ApplicationValidationError(
                    "合併先の存続法人を指定してください。",
                    details={"field": "surviving_corporation_id"},
                )
            surviving_id = CorporationId.parse(data.surviving_corporation_id)
            evidence_text = normalize_evidence(data.evidence, required=True)
            audit = AuditMetadata(
                evidence=evidence_text, recorded_by=data.recorded_by or actor_user_id
            )
            with self._uow_factory() as uow:
                current = uow.corporations.get(dissolved_id)
                if current is None:
                    raise CorporationNotFoundError()
                clock_time = AwareDatetime(self._clock.now())
                today = clock_time.value.astimezone(_JAPAN_TIME).date()
                resolved_now = _corp_next_recorded_time(clock_time, current)
                effective_date = _corp_effective_date(data.effective_date, today)
                revision = current.change_status(
                    next_status,
                    baseline=uow.corporations.get_at(current, effective_date),
                    effective_date=effective_date,
                    recorded_at=resolved_now,
                    surviving_corporation_id=surviving_id,
                )
                surviving = uow.corporations.get(surviving_id)
                if surviving is None:
                    raise CorporationNotFoundError()
                surviving_snapshot = uow.corporations.get_at(surviving, effective_date)
                if surviving.status != CorporationStatus.ACTIVE or (
                    surviving_snapshot is not None
                    and surviving_snapshot.status != CorporationStatus.ACTIVE
                ):
                    raise InvalidCorporationTransitionError(
                        "合併先の存続法人は存続（active）状態である必要があります。",
                        details={"surviving_corporation_id": surviving_id.value},
                    )
                uow.set_audit(audit)
                current_snapshot = uow.corporations.save(
                    current, as_of_today=today, revision=revision
                )
                for relation_id in uow.list_active_relation_ids(dissolved_id, effective_date):
                    relation = uow.relations.get(relation_id)
                    if relation is None:
                        raise CorporateRelationNotFoundError()
                    rel_now = clock_time.value.astimezone(UTC)
                    previous_rel = relation.recorded_at.value.astimezone(UTC)
                    if rel_now <= previous_rel:
                        rel_now = previous_rel + timedelta(microseconds=1)
                    ended = relation.end(
                        end_date=effective_date, recorded_at=AwareDatetime(rel_now)
                    )
                    uow.relations.save(ended)
                for raw_store_id in uow.list_store_ids_by_corporation(dissolved_id):
                    target_store_id = StoreId(raw_store_id)
                    store = uow.stores.get(target_store_id)
                    if store is None:
                        raise StoreNotFoundError(raw_store_id)
                    store_now = AwareDatetime(clock_time.value)
                    if store_now.value <= store.updated_at.value:
                        store_now = AwareDatetime(
                            store.updated_at.value + timedelta(microseconds=1)
                        )
                    effective_store = uow.stores.get_at(target_store_id, effective_date)
                    if effective_store is None:
                        raise StoreNotFoundError(raw_store_id)
                    event = effective_store.transfer_corporation(
                        surviving_id,
                        effective_date=effective_date,
                        recorded_at=store_now,
                        latest_transfer_date=uow.stores.latest_effective_date(
                            target_store_id, StoreChangeKind.CORPORATION_CHANGE
                        ),
                    )
                    uow.stores.save(target_store_id, event, as_of_today=today)
                uow.add_audit_log(
                    tenant_id=dissolved_id.value,
                    actor_user_id=actor_user_id,
                    on_behalf_of_user_id=None,
                    operation_type="update",
                    resource_type="corporation",
                    resource_id=dissolved_id.value,
                    store_id=None,
                    outcome="success",
                    after_summary={
                        "surviving_corporation_id": surviving_id.value,
                        "effective_date": effective_date.isoformat(),
                        "evidence": evidence_text,
                        "follow_up": "corporate_relations_end,store_transfer,group_reassessment",
                    },
                    occurred_at=clock_time,
                )
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return to_corporation_item(current_snapshot, include_period=False)
