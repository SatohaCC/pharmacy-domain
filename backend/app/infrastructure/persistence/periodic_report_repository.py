"""定期行政報告・医療安全点検の追記専用永続化。"""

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
from app.domain.facility_compliance.identifiers import (
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.periodic import (
    MedicalSafetyInspection,
    MedicalSafetyInspectionItem,
    MedicalSafetyInspectionItemResult,
    PeriodicRegulatoryReport,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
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
    medical_safety_inspections_table,
    periodic_regulatory_report_revisions_table,
)
from app.infrastructure.persistence.store_location_repository import (
    parse_iso_utc,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)

_reports = periodic_regulatory_report_revisions_table
_inspections = medical_safety_inspections_table


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _as_date(value: object) -> date:
    """日付列の値を日付へ変換する。"""
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _hydrate_report(row: object, *, created_at: AwareDatetime) -> PeriodicRegulatoryReport:
    """最新の改訂行から定期行政報告を復元する。作成日時は初回改訂から求める。"""
    mapping = row  # type: ignore[union-attr]

    def _optional_time(field: str) -> AwareDatetime | None:
        raw = mapping[field]  # type: ignore[index]
        return parse_iso_utc(str(raw)) if raw is not None else None

    raw_copy = mapping["submission_copy"]  # type: ignore[index]
    raw_history = mapping["history"]  # type: ignore[index]
    return_reason = mapping["return_reason"]  # type: ignore[index]
    return PeriodicRegulatoryReport(
        id=PeriodicRegulatoryReportId(str(mapping["report_id"])),  # type: ignore[index]
        kind=PeriodicReportKind(str(mapping["kind"])),  # type: ignore[index]
        status=PeriodicReportStatus(str(mapping["status"])),  # type: ignore[index]
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        target_period_start=_as_date(mapping["target_period_start"]),  # type: ignore[index]
        target_period_end=_as_date(mapping["target_period_end"]),  # type: ignore[index]
        submission_deadline=_as_date(mapping["submission_deadline"]),  # type: ignore[index]
        recipient=str(mapping["recipient"]),  # type: ignore[index]
        created_at=created_at,
        submission_copy_refs=tuple(str(item) for item in (raw_copy or [])),
        submitted_at=_optional_time("submitted_at"),
        accepted_at=_optional_time("accepted_at"),
        returned_at=_optional_time("returned_at"),
        return_reason=str(return_reason) if return_reason is not None else None,
        _history=tuple(str(item) for item in (raw_history or [])),
    )


def _hydrate_inspection(row: object) -> MedicalSafetyInspection:
    """行から医療安全点検記録を復元する。"""
    mapping = row  # type: ignore[union-attr]
    raw_items = mapping["items"]  # type: ignore[index]
    raw_procedures = mapping["procedure_refs"]  # type: ignore[index]
    raw_findings = mapping["findings"]  # type: ignore[index]
    items: list[MedicalSafetyInspectionItem] = []
    for raw in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(raw, dict):
            continue
        note = raw.get("note")
        items.append(
            MedicalSafetyInspectionItem(
                item_code=str(raw["item_code"]),
                item_name=str(raw["item_name"]),
                result=MedicalSafetyInspectionItemResult(str(raw["result"])),
                note=str(note) if note is not None else None,
            )
        )
    return MedicalSafetyInspection(
        id=MedicalSafetyInspectionId(str(mapping["id"])),  # type: ignore[index]
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        target_period_start=_as_date(mapping["target_period_start"]),  # type: ignore[index]
        target_period_end=_as_date(mapping["target_period_end"]),  # type: ignore[index]
        inspected_at=parse_iso_utc(str(mapping["inspected_at"])),  # type: ignore[index]
        inspected_by=str(mapping["inspected_by"]),  # type: ignore[index]
        guideline_ref=str(mapping["guideline_ref"]),  # type: ignore[index]
        items=tuple(items),
        procedure_refs=tuple(str(item) for item in (raw_procedures or [])),
        findings=tuple(str(item) for item in (raw_findings or [])),
    )


class SqlAlchemyPeriodicReportRepository:
    """定期行政報告・医療安全点検の追記・復元を担う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def _latest_report_subquery(self) -> Subquery:
        """報告ごとの改訂に最新順位を付けた副問合せを組み立てる。"""
        return (
            select(
                *_reports.c,
                func.row_number()
                .over(
                    partition_by=_reports.c.report_id,
                    order_by=_reports.c.recorded_at.desc(),
                )
                .label("revision_rank"),
            )
        ).subquery()

    def append_report(
        self,
        report: PeriodicRegulatoryReport,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str,
    ) -> None:
        """定期行政報告の改訂を追記する。提出控えの暗黙変更は行わない。"""
        stmt = select(func.max(_reports.c.recorded_at)).where(
            _reports.c.report_id == report.id.value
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
                insert(_reports).values(
                    report_id=report.id.value,
                    recorded_at=stamp,
                    kind=report.kind.value,
                    status=report.status.value,
                    store_id=report.store_id.value,
                    target_period_start=report.target_period_start,
                    target_period_end=report.target_period_end,
                    submission_deadline=report.submission_deadline,
                    recipient=report.recipient,
                    submission_copy=list(report.submission_copy_refs),
                    submitted_at=(
                        _time(report.submitted_at) if report.submitted_at is not None else None
                    ),
                    accepted_at=(
                        _time(report.accepted_at) if report.accepted_at is not None else None
                    ),
                    returned_at=(
                        _time(report.returned_at) if report.returned_at is not None else None
                    ),
                    return_reason=report.return_reason,
                    history=list(report.history),
                    recorded_by=recorded_by,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "定期行政報告は改訂の追記のみ可能です。",
                details={"report_id": report.id.value},
            ) from exc

    def _created_at_for(self, report_id: str) -> AwareDatetime | None:
        stmt = select(func.min(_reports.c.recorded_at)).where(_reports.c.report_id == report_id)
        earliest = self._connection.execute(stmt).scalar_one_or_none()
        return parse_iso_utc(str(earliest)) if earliest is not None else None

    def _created_at_map(self, report_ids: list[str]) -> dict[str, AwareDatetime]:
        """複数報告の初回改訂日時を一括取得する（500件ずつ条件を分ける）。"""
        result: dict[str, AwareDatetime] = {}
        for start in range(0, len(report_ids), 500):
            chunk = report_ids[start : start + 500]
            stmt = (
                select(_reports.c.report_id, func.min(_reports.c.recorded_at))
                .where(_reports.c.report_id.in_(chunk))
                .group_by(_reports.c.report_id)
            )
            for report_id, earliest in self._connection.execute(stmt).all():
                result[str(report_id)] = parse_iso_utc(str(earliest))
        return result

    def get_report(self, report_id: PeriodicRegulatoryReportId) -> PeriodicRegulatoryReport | None:
        """IDに一致する定期行政報告の最新改訂を復元する。"""
        ranked = self._latest_report_subquery()
        stmt = select(ranked).where(
            ranked.c.revision_rank == 1,
            ranked.c.report_id == report_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        created_at = self._created_at_for(report_id.value)
        assert created_at is not None  # noqa: S101 - 最新改訂がある場合は初回改訂も存在する
        return _hydrate_report(row, created_at=created_at)

    def list_reports(
        self,
        *,
        store_id: StoreId | None = None,
        kind: PeriodicReportKind | None = None,
        status: PeriodicReportStatus | None = None,
    ) -> tuple[PeriodicRegulatoryReport, ...]:
        """条件に一致する定期行政報告の最新改訂を記録日時の新しい順に復元する。"""
        ranked = self._latest_report_subquery()
        stmt = select(ranked).where(ranked.c.revision_rank == 1)
        if store_id is not None:
            stmt = stmt.where(ranked.c.store_id == store_id.value)
        if kind is not None:
            stmt = stmt.where(ranked.c.kind == kind.value)
        if status is not None:
            stmt = stmt.where(ranked.c.status == status.value)
        stmt = stmt.order_by(ranked.c.recorded_at.desc(), ranked.c.report_id)
        rows = self._connection.execute(stmt).mappings().all()
        created_at_map = self._created_at_map([str(row["report_id"]) for row in rows])
        result: list[PeriodicRegulatoryReport] = []
        for row in rows:
            created_at = created_at_map.get(str(row["report_id"]))
            assert created_at is not None  # noqa: S101 - 最新改訂がある場合は初回改訂も存在する
            result.append(_hydrate_report(row, created_at=created_at))
        return tuple(result)

    def add_inspection(self, inspection: MedicalSafetyInspection) -> None:
        """医療安全点検記録を追記する。"""
        try:
            self._connection.execute(
                insert(_inspections).values(
                    id=inspection.id.value,
                    store_id=inspection.store_id.value,
                    target_period_start=inspection.target_period_start,
                    target_period_end=inspection.target_period_end,
                    inspected_at=_time(inspection.inspected_at),
                    inspected_by=inspection.inspected_by,
                    guideline_ref=inspection.guideline_ref,
                    procedure_refs=list(inspection.procedure_refs),
                    findings=list(inspection.findings),
                    items=[
                        {
                            "item_code": item.item_code,
                            "item_name": item.item_name,
                            "result": item.result.value,
                            "note": item.note,
                        }
                        for item in inspection.items
                    ],
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "医療安全点検記録は追記のみ可能です。",
                details={"inspection_id": inspection.id.value},
            ) from exc

    def get_inspection(
        self, inspection_id: MedicalSafetyInspectionId
    ) -> MedicalSafetyInspection | None:
        """IDに一致する医療安全点検記録を復元する。"""
        row = (
            self._connection.execute(
                select(_inspections).where(_inspections.c.id == inspection_id.value)
            )
            .mappings()
            .one_or_none()
        )
        return _hydrate_inspection(row) if row is not None else None

    def list_inspections(
        self,
        *,
        store_id: StoreId | None = None,
    ) -> tuple[MedicalSafetyInspection, ...]:
        """条件に一致する医療安全点検記録を点検日時の新しい順に復元する。"""
        stmt = select(_inspections).order_by(_inspections.c.inspected_at.desc(), _inspections.c.id)
        if store_id is not None:
            stmt = stmt.where(_inspections.c.store_id == store_id.value)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_hydrate_inspection(row) for row in rows)


class SqlAlchemyPeriodicReportUnitOfWork:
    """定期報告・点検の追記と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._periodic: SqlAlchemyPeriodicReportRepository | None = None

    @property
    def periodic(self) -> SqlAlchemyPeriodicReportRepository:
        """同一トランザクション内の定期報告リポジトリを返す。"""
        if self._periodic is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._periodic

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

    def __enter__(self) -> SqlAlchemyPeriodicReportUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=STORE_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                from app.application.foundation.errors import ApplicationConflictError

                raise ApplicationConflictError(
                    "定期行政報告データの書き込みが競合しました。再試行してください。",
                    code="PERIODIC_REPORT_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._periodic = SqlAlchemyPeriodicReportRepository(connection)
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
            self._periodic = None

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


class SqlAlchemyPeriodicReportUnitOfWorkFactory:
    """操作ごとの SqlAlchemyPeriodicReportUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyPeriodicReportUnitOfWork:
        return SqlAlchemyPeriodicReportUnitOfWork(self._engine)


class SqlAlchemyPeriodicReportQueryGateway:
    """定期行政報告・医療安全点検の読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _read(self) -> tuple[Connection, SqlAlchemyPeriodicReportRepository]:
        connection = self._engine.connect()
        return connection, SqlAlchemyPeriodicReportRepository(connection)

    def get_report(self, report_id: PeriodicRegulatoryReportId) -> PeriodicRegulatoryReport | None:
        """IDに一致する定期行政報告の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_report(report_id)
        finally:
            connection.close()

    def list_reports(
        self,
        *,
        store_id: StoreId | None = None,
        kind: PeriodicReportKind | None = None,
        status: PeriodicReportStatus | None = None,
    ) -> tuple[PeriodicRegulatoryReport, ...]:
        """条件に一致する定期行政報告の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_reports(store_id=store_id, kind=kind, status=status)
        finally:
            connection.close()

    def get_inspection(
        self, inspection_id: MedicalSafetyInspectionId
    ) -> MedicalSafetyInspection | None:
        """IDに一致する医療安全点検記録を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_inspection(inspection_id)
        finally:
            connection.close()

    def list_inspections(
        self,
        *,
        store_id: StoreId | None = None,
    ) -> tuple[MedicalSafetyInspection, ...]:
        """条件に一致する医療安全点検記録を復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_inspections(store_id=store_id)
        finally:
            connection.close()
