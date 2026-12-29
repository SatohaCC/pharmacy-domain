"""公費負担医療・労災・介護指定の追記専用永続化と読取。"""

from datetime import UTC
from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction, RowMapping, func, insert, select
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditMetadata
from app.application.store.public_program_designation_ports import (
    AuditedPublicProgramDesignation,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PublicProgramDesignation
from app.domain.store.identifiers import PublicProgramDesignationId, StoreId
from app.domain.store.primitives import (
    PublicProgramAuthority,
    PublicProgramDesignationNumber,
)
from app.domain.store.value_objects import PublicProgramKind
from app.domain.tenant_access.entities import AuditLog
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import AuditOperationType, AuditOutcome
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.auth_role_assignment_repository import (
    SqlAlchemyRoleAssignmentRepository,
)
from app.infrastructure.persistence.auth_user_repository import (
    SqlAlchemyAuthUserRepository,
)
from app.infrastructure.persistence.database import (
    STORE_WRITE_LOCK_KEY,
    begin_write_transaction,
    is_write_lock_conflict,
    public_program_designation_revisions_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time
from app.infrastructure.persistence.store_repository import (
    SqlAlchemyStoreRepository,
    load_store_history,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)

_revisions = public_program_designation_revisions_table


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _hydrate(row: RowMapping) -> AuditedPublicProgramDesignation:
    predecessor = row["predecessor_id"]
    return (
        PublicProgramDesignation(
            id=PublicProgramDesignationId(row["designation_id"]),
            store_id=StoreId(row["store_id"]),
            corporation_id=CorporationId(row["corporation_id"]),
            kind=PublicProgramKind(row["kind"]),
            number=PublicProgramDesignationNumber(row["number"]),
            authority=PublicProgramAuthority(row["authority"]),
            period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
            confirmed=bool(row["confirmed"]),
            recorded_at=parse_iso_utc(row["recorded_at"]),
            predecessor_id=PublicProgramDesignationId(predecessor) if predecessor else None,
        ),
        AuditMetadata(evidence=row["evidence"], recorded_by=row["recorded_by"]),
    )


class SqlAlchemyPublicProgramDesignationRepository:
    """指定の最新改訂と追記を扱う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get(
        self, designation_id: PublicProgramDesignationId
    ) -> AuditedPublicProgramDesignation | None:
        """指定 ID の最新改訂を店舗をまたいで取得する。"""
        cols = _revisions.c
        stmt = (
            select(_revisions)
            .where(cols.designation_id == designation_id.value)
            .order_by(cols.recorded_at.desc())
            .limit(1)
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _hydrate(row) if row is not None else None

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedPublicProgramDesignation, ...]:
        """各指定の記録時点に対応した改訂を取得する。"""
        cols = _revisions.c
        candidates = select(
            _revisions,
            func.row_number()
            .over(partition_by=cols.designation_id, order_by=cols.recorded_at.desc())
            .label("rank"),
        ).where(cols.store_id == store_id.value)
        if recorded_as_of is not None:
            candidates = candidates.where(cols.recorded_at <= stored_time(recorded_as_of))
        ranked = candidates.subquery()
        statement = (
            select(ranked)
            .where(ranked.c.rank == 1)
            .order_by(ranked.c.kind, ranked.c.valid_from, ranked.c.designation_id)
        )
        return tuple(_hydrate(row) for row in self._connection.execute(statement).mappings())

    def append(self, item: PublicProgramDesignation, audit: AuditMetadata) -> None:
        """既存の改訂を保持したまま新しい改訂を保存する。"""
        try:
            self._connection.execute(
                insert(_revisions).values(
                    designation_id=item.id.value,
                    store_id=item.store_id.value,
                    corporation_id=item.corporation_id.value,
                    kind=item.kind.value,
                    number=item.number.value,
                    authority=item.authority.value,
                    valid_from=item.period.valid_from,
                    valid_to=item.period.valid_to,
                    confirmed=item.confirmed,
                    predecessor_id=item.predecessor_id.value if item.predecessor_id else None,
                    recorded_at=_time(item.recorded_at),
                    evidence=audit.evidence,
                    recorded_by=audit.recorded_by,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "公費指定は改訂の追記のみ可能です。",
                details={"designation_id": item.id.value},
            ) from exc


class SqlAlchemyPublicProgramDesignationUnitOfWork:
    """指定の追記と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._designations: SqlAlchemyPublicProgramDesignationRepository | None = None
        self._stores: SqlAlchemyStoreRepository | None = None

    @property
    def stores(self) -> SqlAlchemyStoreRepository:
        """同一トランザクション内の店舗リポジトリを返す。"""
        if self._stores is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._stores

    @property
    def designations(self) -> SqlAlchemyPublicProgramDesignationRepository:
        """同一トランザクション内の指定リポジトリを返す。"""
        if self._designations is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._designations

    @property
    def users(self) -> SqlAlchemyAuthUserRepository:
        """同一トランザクション内の利用者リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyAuthUserRepository(self._connection)

    @property
    def role_assignments(self) -> SqlAlchemyRoleAssignmentRepository:
        """同一トランザクション内の権限割当リポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyRoleAssignmentRepository(self._connection)

    @property
    def tenant_access(self) -> SqlAlchemyTenantAccessRepository:
        """同一トランザクション内のテナントアクセスリポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyTenantAccessRepository(self._connection)

    def __enter__(self) -> SqlAlchemyPublicProgramDesignationUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=STORE_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                from app.application.foundation.errors import ApplicationConflictError

                raise ApplicationConflictError(
                    "公費指定データの書き込みが競合しました。再試行してください。",
                    code="PUBLIC_PROGRAM_DESIGNATION_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._stores = SqlAlchemyStoreRepository(connection, AuditContext())
        self._designations = SqlAlchemyPublicProgramDesignationRepository(connection)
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
            self._designations = None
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


class SqlAlchemyPublicProgramDesignationUnitOfWorkFactory:
    """操作ごとの SqlAlchemyPublicProgramDesignationUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyPublicProgramDesignationUnitOfWork:
        return SqlAlchemyPublicProgramDesignationUnitOfWork(self._engine)


class SqlAlchemyPublicProgramDesignationQueryGateway:
    """公費指定の読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_designation(
        self, designation_id: PublicProgramDesignationId
    ) -> AuditedPublicProgramDesignation | None:
        """IDに一致する公費指定の最新改訂を復元する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyPublicProgramDesignationRepository(connection).get(designation_id)

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedPublicProgramDesignation, ...] | None:
        """店舗が存在する場合に指定一覧を返す。"""
        with self._engine.connect() as connection:
            history = load_store_history(connection, store_id)
            if history is None or (
                recorded_as_of is not None
                and history.aggregate.events[0].recorded_at.value > recorded_as_of.value
            ):
                return None
            return SqlAlchemyPublicProgramDesignationRepository(connection).list_for_store(
                store_id, recorded_as_of=recorded_as_of
            )
