"""算定用マスタ配信版と店舗別適用記録（改訂）の永続化と読取。"""

from datetime import UTC
from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction, RowMapping, func, insert, select
from sqlalchemy.exc import IntegrityError

from app.application.corporate.reimbursement_master_ports import (
    AuditedRollout,
    AuditedStoreApplication,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.entities import (
    ReimbursementMasterRollout,
    StoreMasterApplication,
)
from app.domain.corporate.identifiers import (
    CorporationId,
    ReimbursementMasterRolloutId,
    StoreMasterApplicationId,
)
from app.domain.corporate.primitives import (
    MasterFailureReason,
    MasterRegion,
    MasterVersion,
)
from app.domain.corporate.value_objects import (
    ReimbursementMasterKind,
    StoreMasterApplicationStatus,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import AuditLog
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import AuditOperationType, AuditOutcome
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.auth_user_repository import SqlAlchemyAuthUserRepository
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
    reimbursement_master_rollouts_table,
    store_master_application_revisions_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc
from app.infrastructure.persistence.store_repository import SqlAlchemyStoreRepository
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)

_rollouts = reimbursement_master_rollouts_table
_applications = store_master_application_revisions_table

# IN句の変数上限（SQLiteの旧来の上限999）に収めるための分割単位。
_IN_CLAUSE_CHUNK_SIZE = 500


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _hydrate_rollout(row: RowMapping) -> ReimbursementMasterRollout:
    """配信版の行をドメインモデルへ復元する。"""
    return ReimbursementMasterRollout(
        id=ReimbursementMasterRolloutId(row["id"]),
        kind=ReimbursementMasterKind(row["kind"]),
        version=MasterVersion(row["version"]),
        region=MasterRegion(row["region"]),
        effective_date=row["effective_date"],
        recorded_at=parse_iso_utc(row["recorded_at"]),
        source_reference=row["source_reference"],
    )


def _hydrate_application(row: RowMapping) -> StoreMasterApplication:
    """店舗別適用記録の行をドメインモデルへ復元する。"""
    applied_at = row["applied_at"]
    failure_reason = row["failure_reason"]
    return StoreMasterApplication(
        id=StoreMasterApplicationId(row["application_id"]),
        rollout_id=ReimbursementMasterRolloutId(row["rollout_id"]),
        store_id=StoreId(row["store_id"]),
        corporation_id=CorporationId(row["corporation_id"]),
        status=StoreMasterApplicationStatus(row["status"]),
        recorded_at=parse_iso_utc(row["recorded_at"]),
        failure_reason=MasterFailureReason(failure_reason) if failure_reason else None,
        applied_at=parse_iso_utc(applied_at) if applied_at else None,
    )


class SqlAlchemyReimbursementMasterRolloutRepository:
    """算定用マスタ配信版の登録と取得を扱う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(
        self,
        rollout: ReimbursementMasterRollout,
        *,
        recorded_by: str | None,
        evidence: str | None = None,
    ) -> None:
        """配信版を保存する。重複する一意キーは競合として拒否する。"""
        try:
            self._connection.execute(
                insert(_rollouts).values(
                    id=rollout.id.value,
                    kind=rollout.kind.value,
                    version=rollout.version.value,
                    region=rollout.region.value,
                    effective_date=rollout.effective_date,
                    source_reference=rollout.source_reference,
                    evidence=evidence,
                    recorded_by=recorded_by,
                    recorded_at=_time(rollout.recorded_at),
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "同じ種別・対象地域・バージョン識別子の算定用マスタ配信版が既に存在します。",
                code="DUPLICATE_REIMBURSEMENT_MASTER_ROLLOUT",
                details={"rollout_id": rollout.id.value},
            ) from exc

    def get(self, rollout_id: ReimbursementMasterRolloutId) -> ReimbursementMasterRollout | None:
        """IDに一致する配信版を取得する。"""
        cols = _rollouts.c
        row = (
            self._connection.execute(select(_rollouts).where(cols.id == rollout_id.value))
            .mappings()
            .one_or_none()
        )
        return _hydrate_rollout(row) if row is not None else None

    def list_all(self) -> tuple[ReimbursementMasterRollout, ...]:
        """配信版を適用日・バージョンの昇順で取得する。"""
        cols = _rollouts.c
        statement = select(_rollouts).order_by(
            cols.effective_date, cols.kind, cols.region, cols.version, cols.id
        )
        return tuple(
            _hydrate_rollout(row) for row in self._connection.execute(statement).mappings()
        )


class SqlAlchemyStoreMasterApplicationRepository:
    """店舗別適用記録の最新改訂の取得と追記を扱う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def append(self, item: StoreMasterApplication, *, recorded_by: str | None) -> None:
        """既存の改訂を保持したまま新しい改訂を保存する。"""
        try:
            self._connection.execute(
                insert(_applications).values(
                    application_id=item.id.value,
                    rollout_id=item.rollout_id.value,
                    store_id=item.store_id.value,
                    corporation_id=item.corporation_id.value,
                    status=item.status.value,
                    failure_reason=(item.failure_reason.value if item.failure_reason else None),
                    applied_at=_time(item.applied_at) if item.applied_at else None,
                    recorded_at=_time(item.recorded_at),
                    recorded_by=recorded_by,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "店舗別適用記録は改訂の追記のみ可能です。",
                details={"application_id": item.id.value},
            ) from exc

    def get(self, application_id: StoreMasterApplicationId) -> StoreMasterApplication | None:
        """店舗別適用記録の最新改訂を取得する。"""
        cols = _applications.c
        statement = (
            select(_applications)
            .where(cols.application_id == application_id.value)
            .order_by(cols.recorded_at.desc())
            .limit(1)
        )
        row = self._connection.execute(statement).mappings().one_or_none()
        return _hydrate_application(row) if row is not None else None


def _audited_application_rows(
    connection: Connection, where_clause: object
) -> tuple[AuditedStoreApplication, ...]:
    """監査情報（記録者）込みで店舗別適用記録の最新改訂を取得する。"""
    cols = _applications.c
    candidates = select(
        _applications,
        func.row_number()
        .over(partition_by=cols.application_id, order_by=cols.recorded_at.desc())
        .label("rank"),
    ).where(where_clause)  # type: ignore[arg-type]
    ranked = candidates.subquery()
    statement = select(ranked).where(ranked.c.rank == 1).order_by(ranked.c.application_id)
    return tuple(
        (_hydrate_application(row), row["recorded_by"])
        for row in connection.execute(statement).mappings()
    )


class SqlAlchemyReimbursementMasterUnitOfWork:
    """配信登録・適用結果記録と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._rollouts: SqlAlchemyReimbursementMasterRolloutRepository | None = None
        self._applications: SqlAlchemyStoreMasterApplicationRepository | None = None
        self._stores: SqlAlchemyStoreRepository | None = None

    @property
    def rollouts(self) -> SqlAlchemyReimbursementMasterRolloutRepository:
        """同一トランザクション内の配信版リポジトリを返す。"""
        if self._rollouts is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._rollouts

    @property
    def applications(self) -> SqlAlchemyStoreMasterApplicationRepository:
        """同一トランザクション内の店舗別適用リポジトリを返す。"""
        if self._applications is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._applications

    def get_store_corporation_id(self, store_id: StoreId) -> CorporationId | None:
        """同一トランザクション内で店舗の現在所属法人 ID を返す。存在しない場合は None。"""
        if self._stores is None:
            raise RuntimeError("トランザクションが開始されていません。")
        store = self._stores.get(store_id)
        return store.corporation_id if store is not None else None

    @property
    def users(self) -> SqlAlchemyAuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyAuthUserRepository(self._connection)

    def __enter__(self) -> SqlAlchemyReimbursementMasterUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=CORPORATION_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                from app.application.foundation.errors import ApplicationConflictError

                raise ApplicationConflictError(
                    "算定用マスタ配信データの書き込みが競合しました。再試行してください。",
                    code="REIMBURSEMENT_MASTER_ROLLOUT_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._stores = SqlAlchemyStoreRepository(connection, AuditContext())
        self._rollouts = SqlAlchemyReimbursementMasterRolloutRepository(connection)
        self._applications = SqlAlchemyStoreMasterApplicationRepository(connection)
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
            self._rollouts = None
            self._applications = None
            self._stores = None

    def commit(self) -> None:
        """現在のトランザクションを確定する。"""
        if self._transaction is None:
            raise RuntimeError("トランザクションが開始されていません。")
        self._transaction.commit()
        self._committed = True

    def add_audit_log(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_type: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object] | None,
        occurred_at: AwareDatetime,
        audit_id: str,
    ) -> None:
        """包括監査ログへ追記する。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        log = AuditLog(
            id=AuditLogId(audit_id),
            tenant_id=TenantId(tenant_id),
            actor_user_id=UserId(actor_user_id),
            operation_type=AuditOperationType(operation),
            resource_type=resource_type,
            outcome=AuditOutcome.SUCCESS,
            occurred_at=occurred_at,
            resource_id=resource_id,
            store_id=StoreId(store_id) if store_id is not None else None,
            after_summary=after_summary,
        )
        SqlAlchemyTenantAccessRepository(self._connection).add_comprehensive_audit_log(log)


class SqlAlchemyReimbursementMasterUnitOfWorkFactory:
    """操作ごとの SqlAlchemyReimbursementMasterUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyReimbursementMasterUnitOfWork:
        return SqlAlchemyReimbursementMasterUnitOfWork(self._engine)


class SqlAlchemyReimbursementMasterQueryGateway:
    """算定用マスタ配信と店舗別適用の読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_rollout(self, rollout_id: ReimbursementMasterRolloutId) -> AuditedRollout | None:
        """IDに一致する配信版を監査情報込みで復元する。"""
        with self._engine.connect() as connection:
            cols = _rollouts.c
            row = (
                connection.execute(select(_rollouts).where(cols.id == rollout_id.value))
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            return (_hydrate_rollout(row), row["recorded_by"], row["evidence"])

    def list_rollouts(self) -> tuple[AuditedRollout, ...]:
        """配信版を適用日・バージョンの昇順で取得する。"""
        return self.list_rollouts_filtered(kind=None, region=None)

    def list_rollouts_filtered(
        self, *, kind: ReimbursementMasterKind | None, region: str | None
    ) -> tuple[AuditedRollout, ...]:
        """配信版を種別・対象地域で絞り込み、適用日・バージョンの昇順で取得する。"""
        with self._engine.connect() as connection:
            cols = _rollouts.c
            statement = select(_rollouts)
            if kind is not None:
                statement = statement.where(cols.kind == kind.value)
            if region is not None:
                statement = statement.where(cols.region == region)
            statement = statement.order_by(
                cols.effective_date, cols.kind, cols.region, cols.version, cols.id
            )
            return tuple(
                (_hydrate_rollout(row), row["recorded_by"], row["evidence"])
                for row in connection.execute(statement).mappings()
            )

    def list_applications_for_rollout(
        self, rollout_id: ReimbursementMasterRolloutId
    ) -> tuple[AuditedStoreApplication, ...]:
        """配信版に紐づく店舗別適用記録の最新改訂を監査情報込みで取得する。"""
        return self.list_applications_for_rollouts((rollout_id,))

    def list_applications_for_rollouts(
        self, rollout_ids: tuple[ReimbursementMasterRolloutId, ...]
    ) -> tuple[AuditedStoreApplication, ...]:
        """複数配信版に紐づく店舗別適用記録の最新改訂を一括で取得する。"""
        if not rollout_ids:
            return ()
        collected: list[AuditedStoreApplication] = []
        with self._engine.connect() as connection:
            for offset in range(0, len(rollout_ids), _IN_CLAUSE_CHUNK_SIZE):
                chunk = rollout_ids[offset : offset + _IN_CLAUSE_CHUNK_SIZE]
                collected.extend(
                    _audited_application_rows(
                        connection,
                        _applications.c.rollout_id.in_([rollout_id.value for rollout_id in chunk]),
                    )
                )
        return tuple(collected)
