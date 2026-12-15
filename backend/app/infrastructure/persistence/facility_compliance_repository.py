"""施設基準の要件版・外部実績・適合性評価・行政届出の追記専用永続化。"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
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
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.standards import (
    ComplianceAssessment,
    ComplianceResult,
    EvidenceReferenceSnapshot,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardNotificationKind,
    FacilityStandardNotificationStatus,
    FacilityStandardRequirementVersion,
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
    facility_compliance_assessments_table,
    facility_standard_external_summaries_table,
    facility_standard_notification_revisions_table,
    facility_standard_requirement_versions_table,
    is_write_lock_conflict,
    staff_professional_development_revisions_table,
    staff_table,
)
from app.infrastructure.persistence.store_location_repository import (
    parse_iso_utc,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)

_versions = facility_standard_requirement_versions_table
_summaries = facility_standard_external_summaries_table
_assessments = facility_compliance_assessments_table
_notifications = facility_standard_notification_revisions_table
_prof_dev = staff_professional_development_revisions_table


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _as_date(value: object) -> date:
    """日付列の値を日付へ変換する。"""
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _evidence_to_json(
    snapshots: tuple[EvidenceReferenceSnapshot, ...],
) -> list[dict[str, str]]:
    """根拠スナップショットをJSON列へ変換する。"""
    return [
        {"source_ref": item.source_ref, "captured_at": _time(item.captured_at)}
        for item in snapshots
    ]


def _evidence_from_json(raw: object) -> tuple[EvidenceReferenceSnapshot, ...]:
    """JSON列から根拠スナップショットを復元する。"""
    items = raw if isinstance(raw, list) else []
    return tuple(
        EvidenceReferenceSnapshot(
            source_ref=str(item["source_ref"]),
            captured_at=parse_iso_utc(str(item["captured_at"])),
        )
        for item in items
        if isinstance(item, dict) and "source_ref" in item and "captured_at" in item
    )


def _hydrate_version(row: object) -> FacilityStandardRequirementVersion:
    """行から施設基準要件の版を復元する。"""
    mapping = row  # type: ignore[union-attr]
    return FacilityStandardRequirementVersion(
        id=FacilityStandardRequirementVersionId(str(mapping["id"])),  # type: ignore[index]
        regime_version=ReimbursementRegimeVersion(str(mapping["regime_version"])),  # type: ignore[index]
        standard_code=str(mapping["standard_code"]),  # type: ignore[index]
        applicable_from=_as_date(mapping["applicable_from"]),  # type: ignore[index]
        applicable_to=(
            _as_date(mapping["applicable_to"])  # type: ignore[index]
            if mapping["applicable_to"] is not None  # type: ignore[index]
            else None
        ),
    )


def _hydrate_summary(row: object) -> ExternalPerformanceSummary:
    """行から外部実績サマリーを復元する。"""
    mapping = row  # type: ignore[union-attr]
    raw_values = mapping["summary_values"]  # type: ignore[index]
    pairs = raw_values if isinstance(raw_values, list) else []
    return ExternalPerformanceSummary(
        id=ExternalPerformanceSummaryId(str(mapping["id"])),  # type: ignore[index]
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        target_period_start=_as_date(mapping["target_period_start"]),  # type: ignore[index]
        target_period_end=_as_date(mapping["target_period_end"]),  # type: ignore[index]
        source_note=str(mapping["source_note"]),  # type: ignore[index]
        confirmed_at=parse_iso_utc(str(mapping["confirmed_at"])),  # type: ignore[index]
        summary_values=tuple(
            (str(key), Decimal(str(value))) for key, value in (tuple(item) for item in pairs)
        ),
    )


def _hydrate_assessment(row: object) -> ComplianceAssessment:
    """行から適合性評価を復元する。"""
    mapping = row  # type: ignore[union-attr]
    raw_reasons = mapping["reasons"]  # type: ignore[index]
    raw_verified = mapping["verified_evidence_ids"]  # type: ignore[index]
    group_id = mapping["group_assessment_id"]  # type: ignore[index]
    external_id = mapping["external_summary_id"]  # type: ignore[index]
    return ComplianceAssessment(
        id=ComplianceAssessmentId(str(mapping["id"])),  # type: ignore[index]
        requirement_version_id=FacilityStandardRequirementVersionId(
            str(mapping["requirement_version_id"])  # type: ignore[index]
        ),
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        result=ComplianceResult(str(mapping["result"])),  # type: ignore[index]
        assessed_at=parse_iso_utc(str(mapping["assessed_at"])),  # type: ignore[index]
        assessed_by=str(mapping["assessed_by"]),  # type: ignore[index]
        reasons=tuple(str(item) for item in (raw_reasons or [])),
        evidence_snapshots=_evidence_from_json(mapping["evidence"]),  # type: ignore[index]
        external_performance_summary_id=(
            ExternalPerformanceSummaryId(str(external_id)) if external_id is not None else None
        ),
        group_assessment_id=(GroupAssessmentId(str(group_id)) if group_id is not None else None),
        verified_evidence_ids=tuple(str(item) for item in (raw_verified or [])),
    )


def _hydrate_notification(
    row: object, *, created_at: AwareDatetime
) -> FacilityStandardNotification:
    """最新の改訂行から行政届出を復元する。作成日時は初回改訂から求める。"""
    mapping = row  # type: ignore[union-attr]

    def _optional_time(field: str) -> AwareDatetime | None:
        raw = mapping[field]  # type: ignore[index]
        return parse_iso_utc(str(raw)) if raw is not None else None

    raw_history = mapping["history"]  # type: ignore[index]
    assessment_id = mapping["assessment_id"]  # type: ignore[index]
    applicable_from = mapping["applicable_from"]  # type: ignore[index]
    applicable_to = mapping["applicable_to"]  # type: ignore[index]
    return FacilityStandardNotification(
        id=FacilityStandardNotificationId(str(mapping["notification_id"])),  # type: ignore[index]
        kind=FacilityStandardNotificationKind(str(mapping["kind"])),  # type: ignore[index]
        status=FacilityStandardNotificationStatus(str(mapping["status"])),  # type: ignore[index]
        store_id=StoreId(str(mapping["store_id"])),  # type: ignore[index]
        requirement_version_id=FacilityStandardRequirementVersionId(
            str(mapping["requirement_version_id"])  # type: ignore[index]
        ),
        created_at=created_at,
        assessment_id=(
            ComplianceAssessmentId(str(assessment_id)) if assessment_id is not None else None
        ),
        evidence_snapshots=_evidence_from_json(mapping["evidence"]),  # type: ignore[index]
        applicable_from=_as_date(applicable_from) if applicable_from is not None else None,
        applicable_to=_as_date(applicable_to) if applicable_to is not None else None,
        submitted_at=_optional_time("submitted_at"),
        confirmed_at=_optional_time("confirmed_at"),
        withdrawn_at=_optional_time("withdrawn_at"),
        _history=tuple(str(item) for item in (raw_history or [])),
    )


class SqlAlchemyFacilityComplianceRepository:
    """施設基準の要件版・外部実績・評価・届出の追記・復元を担う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add_version(self, version: FacilityStandardRequirementVersion) -> None:
        """要件版を登録する。"""
        try:
            self._connection.execute(
                insert(_versions).values(
                    id=version.id.value,
                    regime_version=version.regime_version.value,
                    standard_code=version.standard_code,
                    applicable_from=version.applicable_from,
                    applicable_to=version.applicable_to,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "施設基準要件の版は追記のみ可能です。",
                details={"requirement_version_id": version.id.value},
            ) from exc

    def get_version(
        self, version_id: FacilityStandardRequirementVersionId
    ) -> FacilityStandardRequirementVersion | None:
        """IDに一致する要件版を復元する。"""
        row = (
            self._connection.execute(select(_versions).where(_versions.c.id == version_id.value))
            .mappings()
            .one_or_none()
        )
        return _hydrate_version(row) if row is not None else None

    def add_summary(self, summary: ExternalPerformanceSummary) -> None:
        """外部実績サマリーを登録する。"""
        try:
            self._connection.execute(
                insert(_summaries).values(
                    id=summary.id.value,
                    store_id=summary.store_id.value,
                    target_period_start=summary.target_period_start,
                    target_period_end=summary.target_period_end,
                    source_note=summary.source_note,
                    confirmed_at=_time(summary.confirmed_at),
                    summary_values=[[key, str(value)] for key, value in summary.summary_values],
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "外部実績サマリーは追記のみ可能です。",
                details={"summary_id": summary.id.value},
            ) from exc

    def get_summary(
        self, summary_id: ExternalPerformanceSummaryId
    ) -> ExternalPerformanceSummary | None:
        """IDに一致する外部実績サマリーを復元する。"""
        row = (
            self._connection.execute(select(_summaries).where(_summaries.c.id == summary_id.value))
            .mappings()
            .one_or_none()
        )
        return _hydrate_summary(row) if row is not None else None

    def list_summaries_for_store(self, store_id: StoreId) -> tuple[ExternalPerformanceSummary, ...]:
        """対象店舗の外部実績サマリーをID順に復元する。"""
        rows = (
            self._connection.execute(
                select(_summaries)
                .where(_summaries.c.store_id == store_id.value)
                .order_by(_summaries.c.id)
            )
            .mappings()
            .all()
        )
        return tuple(_hydrate_summary(row) for row in rows)

    def add_assessment(self, assessment: ComplianceAssessment) -> None:
        """適合性評価を追記する。"""
        try:
            self._connection.execute(
                insert(_assessments).values(
                    id=assessment.id.value,
                    requirement_version_id=assessment.requirement_version_id.value,
                    store_id=assessment.store_id.value,
                    result=assessment.result.value,
                    assessed_at=_time(assessment.assessed_at),
                    assessed_by=assessment.assessed_by,
                    reasons=list(assessment.reasons),
                    evidence=_evidence_to_json(assessment.evidence_snapshots),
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
                    verified_evidence_ids=list(assessment.verified_evidence_ids),
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "適合性評価は追記のみ可能です。",
                details={"assessment_id": assessment.id.value},
            ) from exc

    def get_assessment(self, assessment_id: ComplianceAssessmentId) -> ComplianceAssessment | None:
        """IDに一致する適合性評価を復元する。"""
        row = (
            self._connection.execute(
                select(_assessments).where(_assessments.c.id == assessment_id.value)
            )
            .mappings()
            .one_or_none()
        )
        return _hydrate_assessment(row) if row is not None else None

    def list_assessments(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[ComplianceAssessment, ...]:
        """条件に一致する適合性評価を評価日時の新しい順に復元する。"""
        stmt = select(_assessments).order_by(_assessments.c.assessed_at.desc(), _assessments.c.id)
        if store_id is not None:
            stmt = stmt.where(_assessments.c.store_id == store_id.value)
        if requirement_version_id is not None:
            stmt = stmt.where(_assessments.c.requirement_version_id == requirement_version_id.value)
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_hydrate_assessment(row) for row in rows)

    def _latest_notification_subquery(self) -> Subquery:
        """届出ごとの改訂に最新順位を付けた副問合せを組み立てる。"""
        return (
            select(
                *_notifications.c,
                func.row_number()
                .over(
                    partition_by=_notifications.c.notification_id,
                    order_by=_notifications.c.recorded_at.desc(),
                )
                .label("revision_rank"),
            )
        ).subquery()

    def append_notification(
        self,
        notification: FacilityStandardNotification,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str,
    ) -> None:
        """行政届出の改訂を追記する。提出済み内容の暗黙変更は行わない。"""
        stmt = select(func.max(_notifications.c.recorded_at)).where(
            _notifications.c.notification_id == notification.id.value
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
                insert(_notifications).values(
                    notification_id=notification.id.value,
                    recorded_at=stamp,
                    kind=notification.kind.value,
                    status=notification.status.value,
                    store_id=notification.store_id.value,
                    requirement_version_id=notification.requirement_version_id.value,
                    assessment_id=(
                        notification.assessment_id.value
                        if notification.assessment_id is not None
                        else None
                    ),
                    evidence=_evidence_to_json(notification.evidence_snapshots),
                    applicable_from=notification.applicable_from,
                    applicable_to=notification.applicable_to,
                    submitted_at=(
                        _time(notification.submitted_at)
                        if notification.submitted_at is not None
                        else None
                    ),
                    confirmed_at=(
                        _time(notification.confirmed_at)
                        if notification.confirmed_at is not None
                        else None
                    ),
                    withdrawn_at=(
                        _time(notification.withdrawn_at)
                        if notification.withdrawn_at is not None
                        else None
                    ),
                    history=list(notification.history),
                    recorded_by=recorded_by,
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError(
                "行政届出は改訂の追記のみ可能です。",
                details={"notification_id": notification.id.value},
            ) from exc

    def _created_at_for(self, notification_id: str) -> AwareDatetime | None:
        stmt = select(func.min(_notifications.c.recorded_at)).where(
            _notifications.c.notification_id == notification_id
        )
        earliest = self._connection.execute(stmt).scalar_one_or_none()
        return parse_iso_utc(str(earliest)) if earliest is not None else None

    def _created_at_map(self, notification_ids: tuple[str, ...]) -> dict[str, AwareDatetime]:
        """届出ID一覧の初回記録日時を一括で取得する。"""
        if not notification_ids:
            return {}
        result: dict[str, AwareDatetime] = {}
        # SQLite の変数上限を避けるため分割して取得する。
        for start in range(0, len(notification_ids), 500):
            chunk = notification_ids[start : start + 500]
            rows = (
                self._connection.execute(
                    select(
                        _notifications.c.notification_id,
                        func.min(_notifications.c.recorded_at).label("earliest_recorded_at"),
                    )
                    .where(_notifications.c.notification_id.in_(list(chunk)))
                    .group_by(_notifications.c.notification_id)
                )
                .mappings()
                .all()
            )
            for row in rows:
                result[str(row["notification_id"])] = parse_iso_utc(
                    str(row["earliest_recorded_at"])
                )
        return result

    def get_notification(
        self, notification_id: FacilityStandardNotificationId
    ) -> FacilityStandardNotification | None:
        """IDに一致する行政届出の最新改訂を復元する。"""
        ranked = self._latest_notification_subquery()
        stmt = select(ranked).where(
            ranked.c.revision_rank == 1,
            ranked.c.notification_id == notification_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        created_at = self._created_at_for(notification_id.value)
        assert created_at is not None  # noqa: S101 - 最新改訂がある場合は初回改訂も存在する
        return _hydrate_notification(row, created_at=created_at)

    def list_notifications(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[FacilityStandardNotification, ...]:
        """条件に一致する行政届出の最新改訂を記録日時の新しい順に復元する。"""
        ranked = self._latest_notification_subquery()
        stmt = select(ranked).where(ranked.c.revision_rank == 1)
        if store_id is not None:
            stmt = stmt.where(ranked.c.store_id == store_id.value)
        if requirement_version_id is not None:
            stmt = stmt.where(ranked.c.requirement_version_id == requirement_version_id.value)
        stmt = stmt.order_by(ranked.c.recorded_at.desc(), ranked.c.notification_id)
        rows = self._connection.execute(stmt).mappings().all()
        created_at_by_id = self._created_at_map(tuple(str(row["notification_id"]) for row in rows))
        result: list[FacilityStandardNotification] = []
        for row in rows:
            created_at = created_at_by_id[str(row["notification_id"])]
            result.append(_hydrate_notification(row, created_at=created_at))
        return tuple(result)

    def is_verified_evidence(self, evidence_id: str, corporation_id: str) -> bool:
        """自法人の研修・地域活動実績の最新改訂が確認済み（VERIFIED）かを返す。"""
        ranked = (
            select(
                _prof_dev.c.verification_status,
                func.row_number()
                .over(order_by=_prof_dev.c.recorded_at.desc())
                .label("revision_rank"),
            )
            .select_from(_prof_dev.join(staff_table, staff_table.c.id == _prof_dev.c.staff_id))
            .where(_prof_dev.c.record_id == evidence_id)
            .where(staff_table.c.corporation_id == corporation_id)
            .subquery()
        )
        row = (
            self._connection.execute(select(ranked).where(ranked.c.revision_rank == 1))
            .mappings()
            .one_or_none()
        )
        return row is not None and str(row["verification_status"]) == "verified"


class SqlAlchemyFacilityComplianceUnitOfWork:
    """施設基準の追記と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._facility: SqlAlchemyFacilityComplianceRepository | None = None

    @property
    def facility(self) -> SqlAlchemyFacilityComplianceRepository:
        """同一トランザクション内の施設基準リポジトリを返す。"""
        if self._facility is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._facility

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

    def __enter__(self) -> SqlAlchemyFacilityComplianceUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=STORE_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                from app.application.foundation.errors import ApplicationConflictError

                raise ApplicationConflictError(
                    "施設基準データの書き込みが競合しました。再試行してください。",
                    code="FACILITY_COMPLIANCE_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._facility = SqlAlchemyFacilityComplianceRepository(connection)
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
            self._facility = None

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


class SqlAlchemyFacilityComplianceUnitOfWorkFactory:
    """操作ごとの SqlAlchemyFacilityComplianceUnitOfWork を生成するファクトリ。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyFacilityComplianceUnitOfWork:
        return SqlAlchemyFacilityComplianceUnitOfWork(self._engine)


class SqlAlchemyFacilityComplianceQueryGateway:
    """施設基準の読取と確認済み実績の判定を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _read(self) -> tuple[Connection, SqlAlchemyFacilityComplianceRepository]:
        connection = self._engine.connect()
        return connection, SqlAlchemyFacilityComplianceRepository(connection)

    def get_version(
        self, version_id: FacilityStandardRequirementVersionId
    ) -> FacilityStandardRequirementVersion | None:
        """IDに一致する要件版を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_version(version_id)
        finally:
            connection.close()

    def get_summary(
        self, summary_id: ExternalPerformanceSummaryId
    ) -> ExternalPerformanceSummary | None:
        """IDに一致する外部実績サマリーを復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_summary(summary_id)
        finally:
            connection.close()

    def list_summaries_for_store(self, store_id: StoreId) -> tuple[ExternalPerformanceSummary, ...]:
        """対象店舗の外部実績サマリーを復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_summaries_for_store(store_id)
        finally:
            connection.close()

    def get_assessment(self, assessment_id: ComplianceAssessmentId) -> ComplianceAssessment | None:
        """IDに一致する適合性評価を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_assessment(assessment_id)
        finally:
            connection.close()

    def list_assessments(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[ComplianceAssessment, ...]:
        """条件に一致する適合性評価を復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_assessments(
                store_id=store_id, requirement_version_id=requirement_version_id
            )
        finally:
            connection.close()

    def get_notification(
        self, notification_id: FacilityStandardNotificationId
    ) -> FacilityStandardNotification | None:
        """IDに一致する行政届出の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.get_notification(notification_id)
        finally:
            connection.close()

    def list_notifications(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[FacilityStandardNotification, ...]:
        """条件に一致する行政届出の最新改訂を復元する。"""
        connection, repo = self._read()
        try:
            return repo.list_notifications(
                store_id=store_id, requirement_version_id=requirement_version_id
            )
        finally:
            connection.close()

    def is_verified_evidence(self, evidence_id: str, corporation_id: str) -> bool:
        """自法人の研修・地域活動実績の最新改訂が確認済みかを返す。"""
        connection, repo = self._read()
        try:
            return repo.is_verified_evidence(evidence_id, corporation_id)
        finally:
            connection.close()
