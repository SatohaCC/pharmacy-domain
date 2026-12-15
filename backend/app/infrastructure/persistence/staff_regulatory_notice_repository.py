"""薬剤師異動届出の追記専用永続化。"""

from datetime import UTC, date, datetime, timedelta
from types import TracebackType

from sqlalchemy import (
    Connection,
    Engine,
    RootTransaction,
    Subquery,
    func,
    insert,
    select,
)
from sqlalchemy.exc import IntegrityError

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import PharmacistRegulatoryNoticeId, StaffId
from app.domain.staff.regulatory_notices import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
    PharmacistRegulatoryNotice,
)
from app.domain.store.identifiers import StoreId
from app.domain.tenant_access.entities import AuditLog
from app.domain.tenant_access.identifiers import AuditLogId
from app.domain.tenant_access.value_objects import AuditOperationType, AuditOutcome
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
    pharmacist_regulatory_notice_revisions_table,
)
from app.infrastructure.persistence.staff_repository import SqlAlchemyStaffRepository
from app.infrastructure.persistence.store_location_repository import parse_iso_utc
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)

_notices = pharmacist_regulatory_notice_revisions_table


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _as_date(value: object) -> date:
    """日付列の値を日付へ変換する。"""
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _hydrate_notice(row: object, *, created_at: AwareDatetime) -> PharmacistRegulatoryNotice:
    """最新の改訂行から薬剤師異動届出を復元する。作成日時は初回改訂から求める。"""
    mapping = row  # type: ignore[union-attr]

    def _optional_time(field: str) -> AwareDatetime | None:
        raw = mapping[field]  # type: ignore[index]
        return parse_iso_utc(str(raw)) if raw is not None else None

    raw_copy = mapping["submission_copy"]  # type: ignore[index]
    raw_history = mapping["history"]  # type: ignore[index]
    return_reason = mapping["return_reason"]  # type: ignore[index]
    return PharmacistRegulatoryNotice(
        id=PharmacistRegulatoryNoticeId(str(mapping["notice_id"])),  # type: ignore[index]
        staff_id=StaffId(str(mapping["staff_id"])),  # type: ignore[index]
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        movement_kind=PharmacistMovementKind(str(mapping["movement_kind"])),  # type: ignore[index]
        recipient_kind=PharmacistNoticeRecipientKind(str(mapping["recipient_kind"])),  # type: ignore[index]
        recipient=str(mapping["recipient"]),  # type: ignore[index]
        effective_date=_as_date(mapping["effective_date"]),  # type: ignore[index]
        submission_deadline=_as_date(mapping["submission_deadline"]),  # type: ignore[index]
        status=PharmacistNoticeStatus(str(mapping["status"])),  # type: ignore[index]
        created_at=created_at,
        submission_copy_refs=tuple(str(item) for item in (raw_copy or [])),
        submitted_at=_optional_time("submitted_at"),
        accepted_at=_optional_time("accepted_at"),
        returned_at=_optional_time("returned_at"),
        return_reason=str(return_reason) if return_reason is not None else None,
        _history=tuple(str(item) for item in (raw_history or [])),
    )


class SqlAlchemyPharmacistNoticeRepository:
    """薬剤師異動届出の追記・復元を担う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def _latest_notice_subquery(self) -> Subquery:
        """届出ごとの改訂に最新順位を付けた副問合せを組み立てる。"""
        return (
            select(
                *_notices.c,
                func.row_number()
                .over(
                    partition_by=_notices.c.notice_id,
                    order_by=_notices.c.recorded_at.desc(),
                )
                .label("revision_rank"),
            )
        ).subquery()

    def append_notice(
        self,
        notice: PharmacistRegulatoryNotice,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str,
    ) -> None:
        """薬剤師異動届出の改訂を追記する。提出控えの暗黙変更は行わない。"""
        stmt = select(func.max(_notices.c.recorded_at)).where(
            _notices.c.notice_id == notice.id.value
        )
        latest = self._connection.execute(stmt).scalar_one_or_none()
        base = recorded_at.value.astimezone(UTC)
        if latest is not None:
            latest_at = datetime.fromisoformat(str(latest).replace("Z", "+00:00"))
            if latest_at.tzinfo is None:
                latest_at = latest_at.replace(tzinfo=UTC)
            if latest_at >= base:
                base = latest_at + timedelta(microseconds=1)
        stamp = base.isoformat(timespec="microseconds")
        try:
            self._connection.execute(
                insert(_notices).values(
                    notice_id=notice.id.value,
                    recorded_at=stamp,
                    staff_id=notice.staff_id.value,
                    store_id=notice.store_id.value,
                    movement_kind=notice.movement_kind.value,
                    recipient_kind=notice.recipient_kind.value,
                    recipient=notice.recipient,
                    effective_date=notice.effective_date,
                    submission_deadline=notice.submission_deadline,
                    status=notice.status.value,
                    submission_copy=list(notice.submission_copy_refs),
                    submitted_at=(
                        _time(notice.submitted_at) if notice.submitted_at is not None else None
                    ),
                    accepted_at=(
                        _time(notice.accepted_at) if notice.accepted_at is not None else None
                    ),
                    returned_at=(
                        _time(notice.returned_at) if notice.returned_at is not None else None
                    ),
                    return_reason=notice.return_reason,
                    history=list(notice.history),
                    recorded_by=recorded_by,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "薬剤師異動届出は改訂の追記のみ可能です。",
                details={"notice_id": notice.id.value},
            ) from exc

    def _created_at_for(self, notice_id: str) -> AwareDatetime | None:
        stmt = select(func.min(_notices.c.recorded_at)).where(_notices.c.notice_id == notice_id)
        earliest = self._connection.execute(stmt).scalar_one_or_none()
        return parse_iso_utc(str(earliest)) if earliest is not None else None

    def get_notice(
        self, notice_id: PharmacistRegulatoryNoticeId
    ) -> PharmacistRegulatoryNotice | None:
        """IDに一致する薬剤師異動届出の最新改訂を復元する。"""
        ranked = self._latest_notice_subquery()
        stmt = select(ranked).where(
            ranked.c.revision_rank == 1,
            ranked.c.notice_id == notice_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        created_at = self._created_at_for(notice_id.value)
        assert created_at is not None  # noqa: S101 - 最新改訂がある場合は初回改訂も存在する
        return _hydrate_notice(row, created_at=created_at)

    def list_notices(
        self,
        *,
        store_id: StoreId | None = None,
        staff_id: StaffId | None = None,
        movement_kind: PharmacistMovementKind | None = None,
        recipient_kind: PharmacistNoticeRecipientKind | None = None,
        status: PharmacistNoticeStatus | None = None,
    ) -> tuple[PharmacistRegulatoryNotice, ...]:
        """条件に一致する薬剤師異動届出の最新改訂を記録日時の新しい順に復元する。"""
        ranked = self._latest_notice_subquery()
        stmt = select(ranked).where(ranked.c.revision_rank == 1)
        if store_id is not None:
            stmt = stmt.where(ranked.c.store_id == store_id.value)
        if staff_id is not None:
            stmt = stmt.where(ranked.c.staff_id == staff_id.value)
        if movement_kind is not None:
            stmt = stmt.where(ranked.c.movement_kind == movement_kind.value)
        if recipient_kind is not None:
            stmt = stmt.where(ranked.c.recipient_kind == recipient_kind.value)
        if status is not None:
            stmt = stmt.where(ranked.c.status == status.value)
        stmt = stmt.order_by(ranked.c.recorded_at.desc(), ranked.c.notice_id)
        rows = self._connection.execute(stmt).mappings().all()
        result: list[PharmacistRegulatoryNotice] = []
        for row in rows:
            created_at = self._created_at_for(str(row["notice_id"]))
            assert created_at is not None  # noqa: S101 - 最新改訂がある場合は初回改訂も存在する
            result.append(_hydrate_notice(row, created_at=created_at))
        return tuple(result)


class SqlAlchemyPharmacistNoticeUnitOfWork:
    """届出の追記と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._notices: SqlAlchemyPharmacistNoticeRepository | None = None

    @property
    def notices(self) -> SqlAlchemyPharmacistNoticeRepository:
        """同一トランザクション内の届出リポジトリを返す。"""
        if self._notices is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._notices

    @property
    def staff(self) -> SqlAlchemyStaffRepository:
        """同一トランザクション内のスタッフリポジトリを返す。"""
        if self._connection is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return SqlAlchemyStaffRepository(self._connection)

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

    def __enter__(self) -> SqlAlchemyPharmacistNoticeUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=STORE_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                from app.application.foundation.errors import ApplicationConflictError

                raise ApplicationConflictError(
                    "薬剤師異動届出データの書き込みが競合しました。再試行してください。",
                    code="PHARMACIST_NOTICE_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._notices = SqlAlchemyPharmacistNoticeRepository(connection)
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
            self._notices = None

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


class SqlAlchemyPharmacistNoticeUnitOfWorkFactory:
    """操作ごとの SqlAlchemyPharmacistNoticeUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyPharmacistNoticeUnitOfWork:
        return SqlAlchemyPharmacistNoticeUnitOfWork(self._engine)


class SqlAlchemyPharmacistNoticeQueryGateway:
    """薬剤師異動届出の読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _read(self) -> tuple[Connection, SqlAlchemyPharmacistNoticeRepository]:
        connection = self._engine.connect()
        return connection, SqlAlchemyPharmacistNoticeRepository(connection)

    def get_notice(
        self, notice_id: PharmacistRegulatoryNoticeId
    ) -> PharmacistRegulatoryNotice | None:
        """IDに一致する薬剤師異動届出の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_notice(notice_id)
        finally:
            connection.close()

    def list_notices(
        self,
        *,
        store_id: StoreId | None = None,
        staff_id: StaffId | None = None,
        movement_kind: PharmacistMovementKind | None = None,
        recipient_kind: PharmacistNoticeRecipientKind | None = None,
        status: PharmacistNoticeStatus | None = None,
    ) -> tuple[PharmacistRegulatoryNotice, ...]:
        """条件に一致する薬剤師異動届出の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_notices(
                store_id=store_id,
                staff_id=staff_id,
                movement_kind=movement_kind,
                recipient_kind=recipient_kind,
                status=status,
            )
        finally:
            connection.close()


class SqlAlchemyPharmacistNoticeReadAuditWriter:
    """薬剤師異動届出の参照時監査ログを書込ロックなしで追記する。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def append_read_audit(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        operation: str,
        resource_id: str | None,
        store_id: str | None,
        after_summary: dict[str, object],
        occurred_at: AwareDatetime,
        audit_id: str,
    ) -> None:
        """参照監査ログを通常接続で追記して確定する。"""
        log = AuditLog(
            id=AuditLogId(audit_id),
            tenant_id=TenantId(tenant_id),
            actor_user_id=UserId(actor_user_id),
            operation_type=AuditOperationType(operation),
            resource_type="pharmacist_regulatory_notice",
            outcome=AuditOutcome.SUCCESS,
            occurred_at=occurred_at,
            resource_id=resource_id,
            store_id=StoreId(store_id) if store_id is not None else None,
            after_summary=after_summary,
        )
        with self._engine.connect() as connection:
            SqlAlchemyTenantAccessRepository(connection).add_comprehensive_audit_log(log)
            connection.commit()
