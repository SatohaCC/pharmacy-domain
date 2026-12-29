"""SQLAlchemy による法定保存出力の永続化と参照。"""

import uuid
from datetime import UTC, datetime, timedelta
from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.errors import ApplicationConflictError
from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import RetentionExportJob
from app.domain.corporate.identifiers import CorporationId, RetentionExportId
from app.domain.corporate.primitives import (
    CustodianName,
    RetentionExportIdempotencyKey,
)
from app.domain.corporate.value_objects import (
    RetentionExportManifest,
    RetentionExportStatus,
    RetentionRecordType,
    RetentionScope,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import is_off_hours_jst
from app.domain.tenant_access.value_objects import AuditAnomalyType
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.corporate_relation_repository import (
    SqlAlchemyCorporateRelationRepository,
)
from app.infrastructure.persistence.corporation_repository import SqlAlchemyCorporationRepository
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
    retention_export_idempotency_table,
    retention_export_jobs_table,
    retention_export_receipts_table,
    retention_export_revisions_table,
    retention_export_scopes_table,
    stores_table,
    tenant_audit_logs_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time
from app.infrastructure.persistence.store_repository import SqlAlchemyStoreRepository

_jobs = retention_export_jobs_table
_scopes = retention_export_scopes_table
_idempotency = retention_export_idempotency_table
_receipts = retention_export_receipts_table
_revisions = retention_export_revisions_table

_RECEIPT_EVENTS = {
    RetentionExportStatus.HANDED_OVER: "handed_over",
    RetentionExportStatus.RECEIVED: "received",
    RetentionExportStatus.RESTORED: "restored",
}


def _next_recorded_time(connection: Connection, table, export_id: str, candidate: str) -> str:
    """同一出力手続に対する連続保存で主キー衝突しないよう単調増加時刻を返す。"""
    latest = connection.execute(
        select(table.c.recorded_at)
        .where(table.c.export_id == export_id)
        .order_by(table.c.recorded_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None or candidate > str(latest):
        return candidate
    latest_dt = parse_iso_utc(str(latest)).value + timedelta(microseconds=1)
    return latest_dt.astimezone(UTC).isoformat(timespec="microseconds")


def _builders_to_json(job: RetentionExportJob) -> dict[str, str]:
    return {record_type.value: builder for record_type, builder in job.manifest.builders.items()}


def _counts_to_json(job: RetentionExportJob) -> dict[str, int]:
    return {record_type.value: count for record_type, count in job.record_counts.items()}


def _record_revision(
    connection: Connection,
    job: RetentionExportJob,
    *,
    evidence: str | None,
    recorded_by: str | None,
    recorded_at: str,
) -> str:
    """状態遷移の追記履歴を残す。"""
    resolved_at = _next_recorded_time(connection, _revisions, job.id.value, recorded_at)
    connection.execute(
        insert(_revisions).values(
            export_id=job.id.value,
            recorded_at=resolved_at,
            status=job.status.value,
            approved_by=(job.approved_by.value if job.approved_by is not None else None),
            approved_at=(stored_time(job.approved_at) if job.approved_at is not None else None),
            exported_at=(stored_time(job.exported_at) if job.exported_at is not None else None),
            idempotency_key=(
                job.idempotency_key.value if job.idempotency_key is not None else None
            ),
            handed_over_at=(
                stored_time(job.handed_over_at) if job.handed_over_at is not None else None
            ),
            received_by=(job.received_by.value if job.received_by is not None else None),
            received_at=(stored_time(job.received_at) if job.received_at is not None else None),
            restore_verified_by=(
                job.restore_verified_by.value if job.restore_verified_by is not None else None
            ),
            restore_verified_at=(
                stored_time(job.restore_verified_at)
                if job.restore_verified_at is not None
                else None
            ),
            evidence=evidence,
            recorded_by=recorded_by,
        )
    )
    return resolved_at


def _record_receipts(
    connection: Connection,
    job: RetentionExportJob,
    *,
    recorded_at: str,
) -> None:
    """引渡し・受領・復元確認の受領証跡を追記する（破壊・上書きなし）。"""
    existing = {
        str(row["event"])
        for row in connection.execute(
            select(_receipts.c.event).where(_receipts.c.export_id == job.id.value)
        )
        .mappings()
        .all()
    }
    expected = [
        (_RECEIPT_EVENTS[status], actor)
        for status, actor in (
            (RetentionExportStatus.HANDED_OVER, None),
            (
                RetentionExportStatus.RECEIVED,
                job.received_by.value if job.received_by is not None else None,
            ),
            (
                RetentionExportStatus.RESTORED,
                job.restore_verified_by.value if job.restore_verified_by is not None else None,
            ),
        )
        if _status_reached(job.status, status)
    ]
    candidate = recorded_at
    for event, actor in expected:
        if event in existing:
            continue
        candidate = _next_recorded_time(connection, _receipts, job.id.value, candidate)
        connection.execute(
            insert(_receipts).values(
                export_id=job.id.value,
                recorded_at=candidate,
                event=event,
                actor_user_id=actor,
                note=None,
            )
        )
        existing.add(event)


def _status_reached(current: RetentionExportStatus, target: RetentionExportStatus) -> bool:
    order = list(RetentionExportStatus)
    return order.index(current) >= order.index(target)


def _hydrate(
    row: object,
    store_ids: frozenset[StoreId],
    manifest_builders: dict[str, str],
    record_counts: dict[str, int],
) -> RetentionExportJob:
    mapping = row
    approved_by_raw = mapping["approved_by"]  # type: ignore[index]
    approved_at_raw = mapping["approved_at"]  # type: ignore[index]
    exported_at_raw = mapping["exported_at"]  # type: ignore[index]
    key_raw = mapping["idempotency_key"]  # type: ignore[index]
    handed_over_at_raw = mapping["handed_over_at"]  # type: ignore[index]
    received_by_raw = mapping["received_by"]  # type: ignore[index]
    received_at_raw = mapping["received_at"]  # type: ignore[index]
    restore_verified_by_raw = mapping["restore_verified_by"]  # type: ignore[index]
    restore_verified_at_raw = mapping["restore_verified_at"]  # type: ignore[index]
    record_types = frozenset(
        RetentionRecordType(item)
        for item in str(mapping["record_types"]).split(",")  # type: ignore[index]
        if item
    )
    return RetentionExportJob(
        id=RetentionExportId(str(mapping["id"])),  # type: ignore[index]
        corporation_id=CorporationId(str(mapping["corporation_id"])),  # type: ignore[index]
        scope=RetentionScope(
            corporation_id=CorporationId(str(mapping["corporation_id"])),  # type: ignore[index]
            store_ids=store_ids,
            record_types=record_types,
            retention_until=mapping["retention_until"],  # type: ignore[index]
            custodian_name=CustodianName(str(mapping["custodian_name"])),  # type: ignore[index]
        ),
        status=RetentionExportStatus(str(mapping["status"])),  # type: ignore[index]
        manifest=RetentionExportManifest(
            builders={RetentionRecordType(key): value for key, value in manifest_builders.items()}
        ),
        storage_contract_confirmed=bool(mapping["storage_contract_confirmed"]),  # type: ignore[index]
        record_counts={
            RetentionRecordType(key): int(value) for key, value in record_counts.items()
        },
        approved_by=UserId(str(approved_by_raw)) if approved_by_raw is not None else None,
        approved_at=parse_iso_utc(str(approved_at_raw)) if approved_at_raw is not None else None,
        exported_at=parse_iso_utc(str(exported_at_raw)) if exported_at_raw is not None else None,
        idempotency_key=(
            RetentionExportIdempotencyKey(str(key_raw)) if key_raw is not None else None
        ),
        handed_over_at=(
            parse_iso_utc(str(handed_over_at_raw)) if handed_over_at_raw is not None else None
        ),
        received_by=UserId(str(received_by_raw)) if received_by_raw is not None else None,
        received_at=parse_iso_utc(str(received_at_raw)) if received_at_raw is not None else None,
        restore_verified_by=(
            UserId(str(restore_verified_by_raw)) if restore_verified_by_raw is not None else None
        ),
        restore_verified_at=(
            parse_iso_utc(str(restore_verified_at_raw))
            if restore_verified_at_raw is not None
            else None
        ),
    )


class SqlAlchemyRetentionExportRepository:
    """法定保存出力集約の追記・更新・復元を担う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(
        self,
        job: RetentionExportJob,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None:
        """出力手続の準備状態を追記する。"""
        now = datetime.now(UTC).isoformat(timespec="microseconds")
        try:
            self._connection.execute(
                insert(_jobs).values(
                    id=job.id.value,
                    corporation_id=job.corporation_id.value,
                    retention_until=job.scope.retention_until,
                    custodian_name=job.scope.custodian_name.value,
                    record_types=",".join(sorted(item.value for item in job.scope.record_types)),
                    manifest_builders=_builders_to_json(job),
                    record_counts=_counts_to_json(job),
                    status=job.status.value,
                    storage_contract_confirmed=job.storage_contract_confirmed,
                    approved_by=None,
                    approved_at=None,
                    exported_at=None,
                    idempotency_key=None,
                    handed_over_at=None,
                    received_by=None,
                    received_at=None,
                    restore_verified_by=None,
                    restore_verified_at=None,
                    evidence=evidence,
                    recorded_by=recorded_by,
                    created_at=now,
                    updated_at=now,
                )
            )
            for store_id in job.scope.store_ids:
                self._connection.execute(
                    insert(_scopes).values(
                        export_id=job.id.value,
                        store_id=store_id.value,
                    )
                )
            _record_revision(
                self._connection,
                job,
                evidence=evidence,
                recorded_by=recorded_by,
                recorded_at=now,
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "法定保存出力は追記のみ可能です。",
                details={"retention_export_id": job.id.value},
            ) from exc

    def save(
        self,
        job: RetentionExportJob,
        *,
        evidence: str | None = None,
        recorded_by: str | None = None,
    ) -> None:
        """出力手続の状態遷移を保存し、引渡し以降の受領証跡を追記する。"""
        now = datetime.now(UTC).isoformat(timespec="microseconds")
        if job.idempotency_key is not None:
            existing = (
                self._connection.execute(
                    select(_idempotency.c.export_id).where(
                        _idempotency.c.idempotency_key == job.idempotency_key.value
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing is None:
                try:
                    self._connection.execute(
                        insert(_idempotency).values(
                            idempotency_key=job.idempotency_key.value,
                            export_id=job.id.value,
                            created_at=now,
                        )
                    )
                except IntegrityError as exc:
                    raise DomainConflictError(
                        "冪等キーが競合しました。",
                        details={"idempotency_key": job.idempotency_key.value},
                    ) from exc
            elif str(existing["export_id"]) != job.id.value:
                raise DomainConflictError(
                    "冪等キーは他の出力手続で使用済みです。",
                    details={"idempotency_key": job.idempotency_key.value},
                )
        resolved_now = _record_revision(
            self._connection,
            job,
            evidence=evidence,
            recorded_by=recorded_by,
            recorded_at=now,
        )
        _record_receipts(self._connection, job, recorded_at=resolved_now)
        self._connection.execute(
            update(_jobs)
            .where(_jobs.c.id == job.id.value)
            .values(
                status=job.status.value,
                storage_contract_confirmed=job.storage_contract_confirmed,
                record_counts=_counts_to_json(job),
                approved_by=(job.approved_by.value if job.approved_by is not None else None),
                approved_at=(stored_time(job.approved_at) if job.approved_at is not None else None),
                exported_at=(stored_time(job.exported_at) if job.exported_at is not None else None),
                idempotency_key=(
                    job.idempotency_key.value if job.idempotency_key is not None else None
                ),
                handed_over_at=(
                    stored_time(job.handed_over_at) if job.handed_over_at is not None else None
                ),
                received_by=(job.received_by.value if job.received_by is not None else None),
                received_at=(stored_time(job.received_at) if job.received_at is not None else None),
                restore_verified_by=(
                    job.restore_verified_by.value if job.restore_verified_by is not None else None
                ),
                restore_verified_at=(
                    stored_time(job.restore_verified_at)
                    if job.restore_verified_at is not None
                    else None
                ),
                evidence=evidence,
                recorded_by=recorded_by,
                updated_at=resolved_now,
            )
        )

    def get(self, export_id: RetentionExportId) -> RetentionExportJob | None:
        """ID に一致する出力手続を復元する。"""
        row = (
            self._connection.execute(select(_jobs).where(_jobs.c.id == export_id.value))
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return _hydrate(
            row,
            self._load_store_ids(export_id.value),
            dict(row["manifest_builders"] or {}),
            {key: int(value) for key, value in dict(row["record_counts"] or {}).items()},
        )

    def list_by_corporation(
        self,
        corporation_id: CorporationId | None = None,
    ) -> tuple[RetentionExportJob, ...]:
        """法人で絞り込んだ出力手続を作成順に復元する。"""
        stmt = select(_jobs).order_by(_jobs.c.created_at, _jobs.c.id)
        if corporation_id is not None:
            stmt = stmt.where(_jobs.c.corporation_id == corporation_id.value)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            _hydrate(
                row,
                self._load_store_ids(str(row["id"])),
                dict(row["manifest_builders"] or {}),
                {key: int(value) for key, value in dict(row["record_counts"] or {}).items()},
            )
            for row in rows
        )

    def _load_store_ids(self, export_id: str) -> frozenset[StoreId]:
        rows = (
            self._connection.execute(
                select(_scopes.c.store_id).where(_scopes.c.export_id == export_id)
            )
            .mappings()
            .all()
        )
        return frozenset(StoreId(str(row["store_id"])) for row in rows)

    def get_audit_fields(
        self,
        export_id: RetentionExportId,
    ) -> tuple[str | None, str | None]:
        """出力手続に記録された根拠と記録者を返す。"""
        row = (
            self._connection.execute(
                select(_jobs.c.evidence, _jobs.c.recorded_by).where(_jobs.c.id == export_id.value)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None, None
        evidence = str(row["evidence"]) if row["evidence"] is not None else None
        recorded_by = str(row["recorded_by"]) if row["recorded_by"] is not None else None
        return evidence, recorded_by

    def get_store_corporation_id(self, store_id: str) -> str | None:
        """店舗の現在所属法人 ID を返す。存在しない場合は None。"""
        row = self._connection.execute(
            select(stores_table.c.corporation_id).where(stores_table.c.id == store_id)
        ).first()
        return str(row[0]) if row is not None else None


class SqlAlchemyRetentionExportUnitOfWork:
    """法定保存出力の更新と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._audit_context = AuditContext()
        self._retention_exports: SqlAlchemyRetentionExportRepository | None = None
        self._corporations: SqlAlchemyCorporationRepository | None = None
        self._relations: SqlAlchemyCorporateRelationRepository | None = None
        self._stores: SqlAlchemyStoreRepository | None = None

    @property
    def retention_exports(self) -> SqlAlchemyRetentionExportRepository:
        """同一トランザクション内の法定保存出力リポジトリを返す。"""
        if self._retention_exports is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._retention_exports

    def __enter__(self) -> SqlAlchemyRetentionExportUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=CORPORATION_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "法定保存出力の書き込みが競合しました。再試行してください。",
                    code="RETENTION_EXPORT_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._audit_context = AuditContext()
        self._retention_exports = SqlAlchemyRetentionExportRepository(connection)
        self._corporations = SqlAlchemyCorporationRepository(connection, self._audit_context)
        self._relations = SqlAlchemyCorporateRelationRepository(connection, self._audit_context)
        self._stores = SqlAlchemyStoreRepository(connection, self._audit_context)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        try:
            transaction = self._transaction
            if not self._committed and transaction is not None and transaction.is_active:
                transaction.rollback()
        finally:
            if self._connection is not None:
                self._connection.close()
            self._transaction = None
            self._connection = None
            self._retention_exports = None
            self._corporations = None
            self._relations = None
            self._stores = None

    def commit(self) -> None:
        """現在のトランザクションを確定する。"""
        if self._transaction is None:
            raise RuntimeError("トランザクションが開始されていません。")
        self._transaction.commit()
        self._committed = True

    def rollback(self) -> None:
        """現在のトランザクションを破棄する。"""
        if self._transaction is not None and self._transaction.is_active:
            self._transaction.rollback()

    def set_audit(self, audit) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
        self._audit_context.current = audit

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        on_behalf_of_user_id: str | None,
        operation_type: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        outcome: str,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
    ) -> None:
        """包括監査ログへ追記する。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        self._connection.execute(
            insert(tenant_audit_logs_table).values(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                on_behalf_of_user_id=on_behalf_of_user_id,
                operation_type=operation_type,
                resource_type=resource_type,
                resource_id=resource_id,
                store_id=store_id,
                patient_id=None,
                outcome=outcome,
                before_summary=None,
                after_summary=after_summary,
                anomaly_flags=(
                    [AuditAnomalyType.OFF_HOURS_ACCESS.value]
                    if is_off_hours_jst(occurred_at)
                    else []
                ),
                occurred_at=stored_time(occurred_at),
            )
        )

    def find_active_delegated_session(
        self, *, vendor_user_id: str, tenant_id: str, at: AwareDatetime
    ) -> str | None:
        """有効な保守代行セッションの代行元を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        from app.infrastructure.persistence.database import delegated_support_sessions_table

        table = delegated_support_sessions_table
        row = (
            self._connection.execute(
                select(table.c.requested_by)
                .where(table.c.tenant_id == tenant_id)
                .where(table.c.vendor_user_id == vendor_user_id)
                .where(table.c.status == "active")
                .where(table.c.valid_from <= stored_time(at))
                .where(table.c.valid_to > stored_time(at))
                .order_by(table.c.requested_at.desc())
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
        return str(row["requested_by"]) if row is not None else None


class SqlAlchemyRetentionExportUnitOfWorkFactory:
    """操作ごとの法定保存出力 Unit of Work を生成する。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyRetentionExportUnitOfWork:
        return SqlAlchemyRetentionExportUnitOfWork(self._engine)


class SqlAlchemyRetentionExportQueryGateway:
    """法定保存出力履歴の読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get(self, export_id: RetentionExportId) -> RetentionExportJob | None:
        """ID に一致する出力手続を返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyRetentionExportRepository(connection)
            return repo.get(export_id)

    def list_history(
        self,
        *,
        corporation_id: CorporationId | None = None,
        status: str | None = None,
    ) -> tuple[RetentionExportJob, ...]:
        """条件に一致する出力手続を作成順に返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyRetentionExportRepository(connection)
            items = repo.list_by_corporation(corporation_id)
        if status is None:
            return items
        return tuple(item for item in items if item.status.value == status)

    def get_audit_fields(
        self,
        export_id: RetentionExportId,
    ) -> tuple[str | None, str | None]:
        """出力手続に記録された根拠と記録者を返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyRetentionExportRepository(connection)
            return repo.get_audit_fields(export_id)
