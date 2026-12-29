"""SQLAlchemy によるデータ承継の永続化と参照。"""

from datetime import UTC, date, timedelta
from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError
from app.application.foundation.ports import Clock
from app.domain.auth.identifiers import UserId
from app.domain.corporate.entities import DataSuccession
from app.domain.corporate.identifiers import CorporateRelationId, CorporationId, DataSuccessionId
from app.domain.corporate.primitives import SuccessionIdempotencyKey
from app.domain.corporate.value_objects import (
    ConsentPolicy,
    StoreIdContinuity,
    SuccessionKind,
    SuccessionRecordType,
    SuccessionScope,
    SuccessionStatus,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import StoreChangeKind
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.corporate_relation_repository import (
    SqlAlchemyCorporateRelationRepository,
)
from app.infrastructure.persistence.corporation_repository import SqlAlchemyCorporationRepository
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    begin_write_transaction,
    corporate_relation_revisions_table,
    corporate_relations_table,
    data_succession_revisions_table,
    data_successions_table,
    is_write_lock_conflict,
    stores_table,
    succession_idempotency_table,
    succession_store_copies_table,
    succession_store_scopes_table,
    tenant_audit_logs_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time
from app.infrastructure.persistence.store_repository import SqlAlchemyStoreRepository

_successions = data_successions_table
_scopes = succession_store_scopes_table
_idempotency = succession_idempotency_table
_copies = succession_store_copies_table
_revisions = data_succession_revisions_table


def _next_revision_time(connection: Connection, succession_id: str, candidate: str) -> str:
    """同一承継に対する連続保存で主キー衝突しないよう単調増加時刻を返す。"""
    latest = connection.execute(
        select(_revisions.c.recorded_at)
        .where(_revisions.c.succession_id == succession_id)
        .order_by(_revisions.c.recorded_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None or candidate > str(latest):
        return candidate
    latest_dt = parse_iso_utc(str(latest)).value + timedelta(microseconds=1)
    return latest_dt.astimezone(UTC).isoformat(timespec="microseconds")


def _record_revision(
    connection: Connection,
    succession: DataSuccession,
    *,
    evidence: str | None,
    recorded_by: str | None,
    recorded_at: str,
) -> str:
    """状態遷移の追記履歴を残す。"""
    resolved_at = _next_revision_time(connection, succession.id.value, recorded_at)
    connection.execute(
        insert(_revisions).values(
            succession_id=succession.id.value,
            recorded_at=resolved_at,
            status=succession.status.value,
            approved_by=(
                succession.approved_by.value if succession.approved_by is not None else None
            ),
            approved_at=(
                stored_time(succession.approved_at) if succession.approved_at is not None else None
            ),
            executed_at=(
                stored_time(succession.executed_at) if succession.executed_at is not None else None
            ),
            idempotency_key=(
                succession.idempotency_key.value if succession.idempotency_key is not None else None
            ),
            evidence=evidence,
            recorded_by=recorded_by,
        )
    )
    return resolved_at


def _hydrate(
    row: object,
    store_ids: frozenset[StoreId],
    id_mapping: dict[StoreId, StoreId],
) -> DataSuccession:
    mapping = row
    approved_by_raw = mapping["approved_by"]  # type: ignore[index]
    approved_at_raw = mapping["approved_at"]  # type: ignore[index]
    executed_at_raw = mapping["executed_at"]  # type: ignore[index]
    key_raw = mapping["idempotency_key"]  # type: ignore[index]
    record_types = frozenset(
        SuccessionRecordType(item)
        for item in str(mapping["record_types"]).split(",")  # type: ignore[index]
        if item
    )
    return DataSuccession(
        id=DataSuccessionId(str(mapping["id"])),  # type: ignore[index]
        kind=SuccessionKind(str(mapping["kind"])),  # type: ignore[index]
        source_corporation_id=CorporationId(str(mapping["source_corporation_id"])),  # type: ignore[index]
        target_corporation_id=CorporationId(str(mapping["target_corporation_id"])),  # type: ignore[index]
        migration_date=mapping["migration_date"],  # type: ignore[index]
        store_id_continuity=StoreIdContinuity(str(mapping["store_id_continuity"])),  # type: ignore[index]
        scope=SuccessionScope(
            store_ids=store_ids,
            record_types=record_types,
            consent_policy=ConsentPolicy(str(mapping["consent_policy"])),  # type: ignore[index]
        ),
        status=SuccessionStatus(str(mapping["status"])),  # type: ignore[index]
        approved_by=UserId(str(approved_by_raw)) if approved_by_raw is not None else None,
        approved_at=parse_iso_utc(str(approved_at_raw)) if approved_at_raw is not None else None,
        executed_at=parse_iso_utc(str(executed_at_raw)) if executed_at_raw is not None else None,
        idempotency_key=(SuccessionIdempotencyKey(str(key_raw)) if key_raw is not None else None),
        id_mapping=dict(id_mapping),
    )


class SqlAlchemyDataSuccessionRepository:
    """承継集約の追記・更新・復元を担う。"""

    def __init__(self, connection: Connection, clock: Clock) -> None:
        self._connection = connection
        self._clock = clock

    def add(
        self,
        succession: DataSuccession,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None:
        """承継の下書きを追記する。"""
        now = stored_time(AwareDatetime(self._clock.now()))
        try:
            self._connection.execute(
                insert(_successions).values(
                    id=succession.id.value,
                    kind=succession.kind.value,
                    source_corporation_id=succession.source_corporation_id.value,
                    target_corporation_id=succession.target_corporation_id.value,
                    migration_date=succession.migration_date,
                    store_id_continuity=succession.store_id_continuity.value,
                    consent_policy=succession.scope.consent_policy.value,
                    record_types=",".join(
                        sorted(item.value for item in succession.scope.record_types)
                    ),
                    status=succession.status.value,
                    approved_by=None,
                    approved_at=None,
                    executed_at=None,
                    idempotency_key=None,
                    evidence=evidence,
                    recorded_by=recorded_by,
                    created_at=now,
                    updated_at=now,
                )
            )
            for store_id in succession.scope.store_ids:
                self._connection.execute(
                    insert(_scopes).values(
                        succession_id=succession.id.value,
                        store_id=store_id.value,
                    )
                )
            _record_revision(
                self._connection,
                succession,
                evidence=evidence,
                recorded_by=recorded_by,
                recorded_at=now,
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "データ承継は追記のみ可能です。",
                details={"succession_id": succession.id.value},
            ) from exc

    def save(
        self,
        succession: DataSuccession,
        *,
        evidence: str | None = None,
        recorded_by: str | None = None,
    ) -> None:
        """承継の状態遷移とコピー結果を保存する。"""
        now = stored_time(AwareDatetime(self._clock.now()))
        resolved_now = _record_revision(
            self._connection,
            succession,
            evidence=evidence,
            recorded_by=recorded_by,
            recorded_at=now,
        )
        self._connection.execute(
            update(_successions)
            .where(_successions.c.id == succession.id.value)
            .values(
                status=succession.status.value,
                approved_by=(
                    succession.approved_by.value if succession.approved_by is not None else None
                ),
                approved_at=(
                    stored_time(succession.approved_at)
                    if succession.approved_at is not None
                    else None
                ),
                executed_at=(
                    stored_time(succession.executed_at)
                    if succession.executed_at is not None
                    else None
                ),
                idempotency_key=(
                    succession.idempotency_key.value
                    if succession.idempotency_key is not None
                    else None
                ),
                evidence=evidence,
                recorded_by=recorded_by,
                updated_at=resolved_now,
            )
        )
        if succession.idempotency_key is not None:
            existing = (
                self._connection.execute(
                    select(_idempotency.c.succession_id).where(
                        _idempotency.c.idempotency_key == succession.idempotency_key.value
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing is None:
                try:
                    self._connection.execute(
                        insert(_idempotency).values(
                            idempotency_key=succession.idempotency_key.value,
                            succession_id=succession.id.value,
                            created_at=now,
                        )
                    )
                except IntegrityError as exc:
                    raise DomainConflictError(
                        "冪等キーが競合しました。",
                        details={"idempotency_key": succession.idempotency_key.value},
                    ) from exc
            elif str(existing["succession_id"]) != succession.id.value:
                raise DomainConflictError(
                    "冪等キーは他の承継で使用済みです。",
                    details={"idempotency_key": succession.idempotency_key.value},
                )
        current_copies = {
            str(row["source_store_id"]): str(row["target_store_id"])
            for row in self._connection.execute(
                select(
                    _copies.c.source_store_id,
                    _copies.c.target_store_id,
                ).where(_copies.c.succession_id == succession.id.value)
            )
            .mappings()
            .all()
        }
        for source, target in succession.id_mapping.items():
            if current_copies.get(source.value) == target.value:
                continue
            try:
                self._connection.execute(
                    insert(_copies).values(
                        succession_id=succession.id.value,
                        source_store_id=source.value,
                        target_store_id=target.value,
                        recorded_at=now,
                    )
                )
            except IntegrityError as exc:
                raise DomainConflictError(
                    "店舗コピーは追記のみ可能です。",
                    details={"store_id": source.value},
                ) from exc

    def get(self, succession_id: DataSuccessionId) -> DataSuccession | None:
        """ID に一致する承継を復元する。"""
        row = (
            self._connection.execute(
                select(_successions).where(_successions.c.id == succession_id.value)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return _hydrate(
            row,
            self._load_store_ids(succession_id.value),
            self._load_copies(succession_id.value),
        )

    def list_by_corporation(
        self,
        corporation_id: CorporationId | None = None,
    ) -> tuple[DataSuccession, ...]:
        """法人で絞り込んだ承継を作成順に復元する。"""
        stmt = select(_successions).order_by(_successions.c.created_at, _successions.c.id)
        if corporation_id is not None:
            stmt = stmt.where(
                (_successions.c.source_corporation_id == corporation_id.value)
                | (_successions.c.target_corporation_id == corporation_id.value)
            )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            _hydrate(
                row,
                self._load_store_ids(str(row["id"])),
                self._load_copies(str(row["id"])),
            )
            for row in rows
        )

    def _load_store_ids(self, succession_id: str) -> frozenset[StoreId]:
        rows = (
            self._connection.execute(
                select(_scopes.c.store_id).where(_scopes.c.succession_id == succession_id)
            )
            .mappings()
            .all()
        )
        return frozenset(StoreId(str(row["store_id"])) for row in rows)

    def _load_copies(self, succession_id: str) -> dict[StoreId, StoreId]:
        rows = (
            self._connection.execute(
                select(
                    _copies.c.source_store_id,
                    _copies.c.target_store_id,
                ).where(_copies.c.succession_id == succession_id)
            )
            .mappings()
            .all()
        )
        return {
            StoreId(str(row["source_store_id"])): StoreId(str(row["target_store_id"]))
            for row in rows
        }

    def get_audit_fields(
        self,
        succession_id: DataSuccessionId,
    ) -> tuple[str | None, str | None]:
        """承継に記録された根拠と記録者を返す。"""
        row = (
            self._connection.execute(
                select(_successions.c.evidence, _successions.c.recorded_by).where(
                    _successions.c.id == succession_id.value
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None, None
        evidence = str(row["evidence"]) if row["evidence"] is not None else None
        recorded_by = str(row["recorded_by"]) if row["recorded_by"] is not None else None
        return evidence, recorded_by

    def list_audit_fields(
        self,
        succession_ids: tuple[DataSuccessionId, ...],
    ) -> dict[DataSuccessionId, tuple[str | None, str | None]]:
        """承継ID一覧の根拠と記録者を一括で返す。"""
        if not succession_ids:
            return {}
        result: dict[DataSuccessionId, tuple[str | None, str | None]] = {}
        # SQLite の変数上限を避けるため分割して取得する。
        for start in range(0, len(succession_ids), 500):
            chunk = succession_ids[start : start + 500]
            rows = (
                self._connection.execute(
                    select(
                        _successions.c.id,
                        _successions.c.evidence,
                        _successions.c.recorded_by,
                    ).where(_successions.c.id.in_([item.value for item in chunk]))
                )
                .mappings()
                .all()
            )
            for row in rows:
                evidence = str(row["evidence"]) if row["evidence"] is not None else None
                recorded_by = str(row["recorded_by"]) if row["recorded_by"] is not None else None
                result[DataSuccessionId(str(row["id"]))] = (evidence, recorded_by)
        return result

    def get_store_corporation_id(self, store_id: str) -> str | None:
        """店舗の現在所属法人 ID を返す。存在しない場合は None。"""
        row = self._connection.execute(
            select(stores_table.c.corporation_id).where(stores_table.c.id == store_id)
        ).first()
        return str(row[0]) if row is not None else None


class SqlAlchemyDataSuccessionUnitOfWork:
    """承継の更新と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._audit_context = AuditContext()
        self._successions: SqlAlchemyDataSuccessionRepository | None = None
        self._corporations: SqlAlchemyCorporationRepository | None = None
        self._relations: SqlAlchemyCorporateRelationRepository | None = None
        self._stores: SqlAlchemyStoreRepository | None = None

    @property
    def successions(self) -> SqlAlchemyDataSuccessionRepository:
        """同一トランザクション内の承継リポジトリを返す。"""
        if self._successions is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._successions

    @property
    def corporations(self) -> SqlAlchemyCorporationRepository:
        """同一トランザクション内の法人リポジトリを返す。"""
        if self._corporations is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._corporations

    @property
    def relations(self) -> SqlAlchemyCorporateRelationRepository:
        """同一トランザクション内の法人関係リポジトリを返す。"""
        if self._relations is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._relations

    def __enter__(self) -> SqlAlchemyDataSuccessionUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=CORPORATION_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "承継データの書き込みが競合しました。再試行してください。",
                    code="DATA_SUCCESSION_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._audit_context = AuditContext()
        self._successions = SqlAlchemyDataSuccessionRepository(connection, self._clock)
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
            self._successions = None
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

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
        self._audit_context.current = audit

    def list_active_relation_ids(
        self,
        corporation_id: CorporationId,
        effective_date: date,
    ) -> tuple[CorporateRelationId, ...]:
        """合併効力日時点で終了対象となる法人関係 ID 一覧を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        rel = corporate_relations_table
        rev = corporate_relation_revisions_table
        rel_rows = (
            self._connection.execute(
                select(rel.c.id).where(
                    (rel.c.source_corporation_id == corporation_id.value)
                    | (rel.c.target_corporation_id == corporation_id.value)
                )
            )
            .scalars()
            .all()
        )
        targets: list[CorporateRelationId] = []
        for rel_id in rel_rows:
            latest = (
                self._connection.execute(
                    select(rev.c.valid_from, rev.c.valid_to)
                    .where(rev.c.relation_id == rel_id)
                    .order_by(rev.c.recorded_at.desc())
                    .limit(1)
                )
                .mappings()
                .one_or_none()
            )
            if latest is None:
                continue
            latest_valid_from = latest["valid_from"]
            latest_valid_to = latest["valid_to"]
            # 効力日以降に開始する関係は終了対象にしない（開始前に終了させる不変条件違反を防ぐ）。
            if latest_valid_from is not None and latest_valid_from >= effective_date:
                continue
            if latest_valid_to is None or latest_valid_to > effective_date:
                targets.append(CorporateRelationId(str(rel_id)))
        return tuple(targets)

    def list_store_ids_by_corporation(
        self,
        corporation_id: CorporationId,
    ) -> tuple[str, ...]:
        """法人に所属する店舗 ID 一覧を返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        rows = (
            self._connection.execute(
                select(stores_table.c.id)
                .where(stores_table.c.corporation_id == corporation_id.value)
                .order_by(stores_table.c.id)
            )
            .scalars()
            .all()
        )
        return tuple(str(row) for row in rows)

    def transfer_store_corporation(
        self,
        store_id: StoreId,
        *,
        surviving_corporation_id: CorporationId,
        effective_date: date,
        recorded_at: AwareDatetime,
        as_of_today: date,
    ) -> None:
        """同一トランザクション内で店舗の所属法人を切替日で切り替える。"""
        if self._stores is None:
            raise RuntimeError("トランザクションが開始されていません。")
        store = self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundError(store_id.value)
        store_now = recorded_at
        if store_now.value <= store.updated_at.value:
            store_now = AwareDatetime(store.updated_at.value + timedelta(microseconds=1))
        effective_store = self._stores.get_at(store_id, effective_date)
        if effective_store is None:
            raise StoreNotFoundError(store_id.value)
        event = effective_store.transfer_corporation(
            surviving_corporation_id,
            effective_date=effective_date,
            recorded_at=store_now,
            latest_transfer_date=self._stores.latest_effective_date(
                store_id, StoreChangeKind.CORPORATION_CHANGE
            ),
        )
        self._stores.save(store_id, event, as_of_today=as_of_today)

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
        import uuid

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
                anomaly_flags=[],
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


class SqlAlchemyDataSuccessionUnitOfWorkFactory:
    """操作ごとの承継 Unit of Work を生成する。"""

    def __init__(self, engine: Engine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock

    def __call__(self) -> SqlAlchemyDataSuccessionUnitOfWork:
        return SqlAlchemyDataSuccessionUnitOfWork(self._engine, self._clock)


class SqlAlchemyDataSuccessionQueryGateway:
    """承継履歴の読取を担う。"""

    def __init__(self, engine: Engine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock

    def get(self, succession_id: DataSuccessionId) -> DataSuccession | None:
        """ID に一致する承継を返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyDataSuccessionRepository(connection, self._clock)
            return repo.get(succession_id)

    def list_history(
        self,
        *,
        corporation_id: CorporationId | None = None,
        status: str | None = None,
    ) -> tuple[DataSuccession, ...]:
        """条件に一致する承継を作成順に返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyDataSuccessionRepository(connection, self._clock)
            items = repo.list_by_corporation(corporation_id)
        if status is None:
            return items
        return tuple(item for item in items if item.status.value == status)

    def get_audit_fields(
        self,
        succession_id: DataSuccessionId,
    ) -> tuple[str | None, str | None]:
        """承継に記録された根拠と記録者を返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyDataSuccessionRepository(connection, self._clock)
            return repo.get_audit_fields(succession_id)

    def list_audit_fields(
        self,
        succession_ids: tuple[DataSuccessionId, ...],
    ) -> dict[DataSuccessionId, tuple[str | None, str | None]]:
        """承継ID一覧の根拠と記録者を一括で返す。"""
        with self._engine.connect() as connection:
            repo = SqlAlchemyDataSuccessionRepository(connection, self._clock)
            return repo.list_audit_fields(succession_ids)
