"""SQLAlchemy による同一グループ判定の永続化と4点セット復元。"""

from datetime import UTC, date
from types import TracebackType

from sqlalchemy import Connection, Engine, RootTransaction, func, insert, select
from sqlalchemy.exc import IntegrityError

from app.application.facility_compliance.contracts import FourPointSetView
from app.application.foundation.errors import ApplicationConflictError
from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.corporate.value_objects import CorporateRelationType
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.history import DispensingPointInTime
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.value_objects import (
    CorporateRelationEvidence,
    GroupAssessmentStatus,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    begin_write_transaction,
    group_assessment_evidences_table,
    group_assessment_members_table,
    group_assessment_targets_table,
    group_assessments_table,
    is_write_lock_conflict,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time

_assessments = group_assessments_table
_targets = group_assessment_targets_table
_members = group_assessment_members_table
_evidences = group_assessment_evidences_table


def _hydrate(
    row: object,
    targets: frozenset[CorporationId],
    members: frozenset[CorporationId],
    evidences: tuple[CorporateRelationEvidence, ...],
) -> GroupAssessment:
    mapping = row  # type: ignore[union-attr]
    created = parse_iso_utc(str(mapping["created_at"]))  # type: ignore[index]
    confirmed_raw = mapping["confirmed_at"]  # type: ignore[index]
    confirmed = parse_iso_utc(str(confirmed_raw)) if confirmed_raw is not None else None
    confirmed_by = mapping["confirmed_by"]  # type: ignore[index]
    return GroupAssessment(
        id=GroupAssessmentId(str(mapping["id"])),  # type: ignore[index]
        regime_version=ReimbursementRegimeVersion(str(mapping["regime_version"])),  # type: ignore[index]
        basis_date=mapping["basis_date"],  # type: ignore[index]
        targets=targets,
        evidences=evidences,
        members=members,
        status=GroupAssessmentStatus(str(mapping["status"])),  # type: ignore[index]
        created_at=created,
        confirmed_at=confirmed,
        confirmed_by=str(confirmed_by) if confirmed_by is not None else None,
    )


class SqlAlchemyGroupAssessmentRepository:
    """判定集約の追記・復元を担う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(
        self, assessment: GroupAssessment, *, recorded_by: str | None, evidence: str | None
    ) -> None:
        """確定済み判定を追記する。"""
        try:
            self._connection.execute(
                insert(_assessments).values(
                    id=assessment.id.value,
                    regime_version=assessment.regime_version.value,
                    basis_date=assessment.basis_date,
                    status=assessment.status.value,
                    created_at=stored_time(assessment.created_at),
                    confirmed_at=(
                        stored_time(assessment.confirmed_at)
                        if assessment.confirmed_at is not None
                        else None
                    ),
                    confirmed_by=assessment.confirmed_by,
                    recorded_by=recorded_by,
                    evidence=evidence,
                )
            )
            for target in assessment.targets:
                self._connection.execute(
                    insert(_targets).values(
                        assessment_id=assessment.id.value,
                        corporation_id=target.value,
                    )
                )
            for member in assessment.members:
                self._connection.execute(
                    insert(_members).values(
                        assessment_id=assessment.id.value,
                        corporation_id=member.value,
                    )
                )
            for relation_evidence in assessment.evidences:
                self._connection.execute(
                    insert(_evidences).values(
                        assessment_id=assessment.id.value,
                        relation_id=relation_evidence.relation_id.value,
                        recorded_at=stored_time(relation_evidence.recorded_at),
                        source_corporation_id=relation_evidence.source_corporation_id.value,
                        target_corporation_id=relation_evidence.target_corporation_id.value,
                        relation_type=relation_evidence.relation_type.value,
                        valid_from=relation_evidence.valid_from,
                        valid_to=relation_evidence.valid_to,
                    )
                )
        except IntegrityError as exc:
            raise DomainConflictError(
                "同一グループ判定は追記のみ可能です。",
                details={"assessment_id": assessment.id.value},
            ) from exc

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None:
        """ID に一致する判定を復元する。"""
        row = (
            self._connection.execute(
                select(_assessments).where(_assessments.c.id == assessment_id.value)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return _hydrate(
            row,
            self._load_targets(assessment_id.value),
            self._load_members(assessment_id.value),
            self._load_evidences(assessment_id.value),
        )

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]:
        """条件に一致する判定を追記順に復元する。"""
        stmt = select(_assessments).order_by(_assessments.c.created_at, _assessments.c.id)
        if regime_version is not None:
            stmt = stmt.where(_assessments.c.regime_version == regime_version.value)
        if basis_date is not None:
            stmt = stmt.where(_assessments.c.basis_date == basis_date)
        if corporation_id is not None:
            sub = (
                select(_targets.c.assessment_id)
                .where(_targets.c.corporation_id == corporation_id.value)
                .union(
                    select(_members.c.assessment_id).where(
                        _members.c.corporation_id == corporation_id.value
                    )
                )
            ).subquery()
            stmt = stmt.where(_assessments.c.id.in_(select(sub.c.assessment_id)))
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(
            _hydrate(
                row,
                self._load_targets(str(row["id"])),
                self._load_members(str(row["id"])),
                self._load_evidences(str(row["id"])),
            )
            for row in rows
        )

    def get_audit_fields(
        self,
        assessment_id: GroupAssessmentId,
    ) -> tuple[str | None, str | None]:
        """判定に記録された根拠と記録者を返す。"""
        row = (
            self._connection.execute(
                select(_assessments.c.evidence, _assessments.c.recorded_by).where(
                    _assessments.c.id == assessment_id.value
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
        assessment_ids: tuple[GroupAssessmentId, ...],
    ) -> dict[GroupAssessmentId, tuple[str | None, str | None]]:
        """判定ID一覧の根拠と記録者を一括で返す。"""
        if not assessment_ids:
            return {}
        result: dict[GroupAssessmentId, tuple[str | None, str | None]] = {}
        # SQLite の変数上限を避けるため分割して取得する。
        for start in range(0, len(assessment_ids), 500):
            chunk = assessment_ids[start : start + 500]
            rows = (
                self._connection.execute(
                    select(
                        _assessments.c.id, _assessments.c.evidence, _assessments.c.recorded_by
                    ).where(_assessments.c.id.in_([item.value for item in chunk]))
                )
                .mappings()
                .all()
            )
            for row in rows:
                evidence = str(row["evidence"]) if row["evidence"] is not None else None
                recorded_by = str(row["recorded_by"]) if row["recorded_by"] is not None else None
                result[GroupAssessmentId(str(row["id"]))] = (evidence, recorded_by)
        return result

    def _load_targets(self, assessment_id: str) -> frozenset[CorporationId]:
        rows = (
            self._connection.execute(
                select(_targets.c.corporation_id).where(_targets.c.assessment_id == assessment_id)
            )
            .mappings()
            .all()
        )
        return frozenset(CorporationId(str(row["corporation_id"])) for row in rows)

    def _load_members(self, assessment_id: str) -> frozenset[CorporationId]:
        rows = (
            self._connection.execute(
                select(_members.c.corporation_id).where(_members.c.assessment_id == assessment_id)
            )
            .mappings()
            .all()
        )
        return frozenset(CorporationId(str(row["corporation_id"])) for row in rows)

    def _load_evidences(self, assessment_id: str) -> tuple[CorporateRelationEvidence, ...]:
        rows = (
            self._connection.execute(
                select(_evidences).where(_evidences.c.assessment_id == assessment_id)
            )
            .mappings()
            .all()
        )
        return tuple(
            CorporateRelationEvidence(
                relation_id=CorporateRelationId(str(row["relation_id"])),
                source_corporation_id=CorporationId(str(row["source_corporation_id"])),
                target_corporation_id=CorporationId(str(row["target_corporation_id"])),
                relation_type=CorporateRelationType(str(row["relation_type"])),
                valid_from=row["valid_from"],
                valid_to=row["valid_to"],
                recorded_at=parse_iso_utc(str(row["recorded_at"])),
            )
            for row in rows
        )


class SqlAlchemyGroupAssessmentUnitOfWork:
    """判定の追記と監査ログを同じ書込境界に置く。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None
        self._transaction: RootTransaction | None = None
        self._committed = False
        self._assessments: SqlAlchemyGroupAssessmentRepository | None = None

    @property
    def assessments(self) -> SqlAlchemyGroupAssessmentRepository:
        """同一トランザクション内の判定リポジトリを返す。"""
        if self._assessments is None:
            raise RuntimeError("トランザクションが開始されていません。")
        return self._assessments

    def __enter__(self) -> SqlAlchemyGroupAssessmentUnitOfWork:
        connection = self._engine.connect()
        try:
            transaction = begin_write_transaction(connection, lock_key=CORPORATION_WRITE_LOCK_KEY)
        except BaseException as exc:
            connection.close()
            if is_write_lock_conflict(exc):
                raise ApplicationConflictError(
                    "判定データの書き込みが競合しました。再試行してください。",
                    code="GROUP_ASSESSMENT_CONFLICT",
                ) from exc
            raise
        self._connection = connection
        self._transaction = transaction
        self._committed = False
        self._assessments = SqlAlchemyGroupAssessmentRepository(connection)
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
            self._assessments = None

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

        from app.infrastructure.persistence.database import tenant_audit_logs_table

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


class SqlAlchemyGroupAssessmentUnitOfWorkFactory:
    """操作ごとの判定 Unit of Work を生成する。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def __call__(self) -> SqlAlchemyGroupAssessmentUnitOfWork:
        return SqlAlchemyGroupAssessmentUnitOfWork(self._engine)


class SqlAlchemyGroupAssessmentQueryGateway:
    """判定履歴と4点セットの読取を担う。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None:
        """ID に一致する判定を復元する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyGroupAssessmentRepository(connection).get(assessment_id)

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]:
        """条件に一致する判定を追記順に復元する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyGroupAssessmentRepository(connection).list_history(
                regime_version=regime_version,
                basis_date=basis_date,
                corporation_id=corporation_id,
            )

    def get_audit_fields(
        self,
        assessment_id: GroupAssessmentId,
    ) -> tuple[str | None, str | None]:
        """判定に記録された根拠と記録者を返す。"""
        with self._engine.connect() as connection:
            return SqlAlchemyGroupAssessmentRepository(connection).get_audit_fields(assessment_id)

    def list_audit_fields(
        self,
        assessment_ids: tuple[GroupAssessmentId, ...],
    ) -> dict[GroupAssessmentId, tuple[str | None, str | None]]:
        """判定ID一覧の根拠と記録者を一括で返す。"""
        with self._engine.connect() as connection:
            return SqlAlchemyGroupAssessmentRepository(connection).list_audit_fields(assessment_ids)

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: AwareDatetime | None,
    ) -> DispensingPointInTime | FourPointSetView | None:
        """調剤実施日時点の開設者・管理薬剤師・保険薬局コード・確認済み施設基準を復元する。"""
        from app.infrastructure.persistence.database import stores_table

        cutoff = stored_time(recorded_as_of) if recorded_as_of is not None else None
        with self._engine.connect() as connection:
            store_row = (
                connection.execute(select(stores_table).where(stores_table.c.id == store_id))
                .mappings()
                .one_or_none()
            )
            if store_row is None:
                return None
            opener_id = self._resolve_opener(connection, store_id, as_of, cutoff)
            if opener_id is None:
                # 開設前の時点では現在開設者へフォールバックせず、存在しない時点として扱う。
                return None
            opener_name = self._resolve_opener_name(connection, opener_id, as_of, cutoff)
            if opener_name is None:
                return None
            pharmacist = self._resolve_pharmacist(connection, store_id, as_of, cutoff)
            code = self._resolve_insurance_code(connection, store_id, as_of, cutoff)
            standards = self._resolve_confirmed_standards(connection, store_id, as_of, cutoff)
            recorded = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
            return DispensingPointInTime(
                store_id=store_id,
                as_of=as_of,
                recorded_as_of=recorded,
                opener_corporation_id=opener_id,
                opener_corporation_name=opener_name,
                managing_pharmacist_staff_id=pharmacist[0] if pharmacist else None,
                managing_pharmacist_name=pharmacist[1] if pharmacist else None,
                insurance_pharmacy_code=code,
                confirmed_facility_standards=standards,
            )

    def _resolve_opener(
        self, connection: Connection, store_id: str, as_of: date, cutoff: str | None
    ) -> str | None:
        from app.infrastructure.persistence.database import store_events_table

        table = store_events_table
        stmt = (
            select(table.c.corporation_id)
            .where(table.c.store_id == store_id)
            .where(table.c.effective_date <= as_of)
            .where(table.c.corporation_id.is_not(None))
        )
        if cutoff is not None:
            stmt = stmt.where(table.c.recorded_at <= cutoff)
        stmt = stmt.order_by(table.c.effective_date.desc(), table.c.recorded_at.desc()).limit(1)
        row = connection.execute(stmt).mappings().one_or_none()
        return str(row["corporation_id"]) if row is not None else None

    def _resolve_opener_name(
        self, connection: Connection, corporation_id: str, as_of: date, cutoff: str | None
    ) -> str | None:
        """開設者法人の名称を履歴リビジョンから復元する。"""
        from app.domain.corporate.value_objects import CorporationChangeKind
        from app.infrastructure.persistence.database import corporation_history_table

        table = corporation_history_table
        status_kinds = [kind.value for kind in CorporationChangeKind if kind.is_status_change]
        stmt = (
            select(table.c.name)
            .where(table.c.corporation_id == corporation_id)
            .where(table.c.kind.not_in(status_kinds))
            .where(table.c.valid_from <= as_of)
            .where((table.c.valid_to.is_(None)) | (table.c.valid_to > as_of))
        )
        if cutoff is not None:
            stmt = stmt.where(table.c.recorded_at <= cutoff)
        stmt = stmt.order_by(table.c.sequence.desc(), table.c.recorded_at.desc()).limit(1)
        row = connection.execute(stmt).mappings().one_or_none()
        return str(row["name"]) if row is not None else None

    def _resolve_pharmacist(
        self, connection: Connection, store_id: str, as_of: date, cutoff: str | None
    ) -> tuple[str, str] | None:
        from app.infrastructure.persistence.database import (
            staff_appointment_revisions_table,
            staff_table,
        )

        table = staff_appointment_revisions_table
        latest_query = select(
            *table.c,
            func.row_number()
            .over(partition_by=table.c.appointment_id, order_by=table.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(table.c.store_id == store_id)
        if cutoff is not None:
            latest_query = latest_query.where(table.c.recorded_at <= cutoff)
        ranked = latest_query.subquery()
        stmt = (
            select(
                ranked.c.staff_id,
                staff_table.c.family_name,
                staff_table.c.given_name,
                ranked.c.valid_from,
                ranked.c.recorded_at,
            )
            .join(staff_table, staff_table.c.id == ranked.c.staff_id)
            .where(ranked.c.revision_rank == 1)
            .where(ranked.c.valid_from <= as_of)
            .where((ranked.c.valid_to.is_(None)) | (ranked.c.valid_to > as_of))
            .order_by(ranked.c.recorded_at.desc(), ranked.c.valid_from.desc())
            .limit(1)
        )
        row = connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        return (
            str(row["staff_id"]),
            f"{row['family_name']} {row['given_name']}",
        )

    def _resolve_insurance_code(
        self, connection: Connection, store_id: str, as_of: date, cutoff: str | None
    ) -> str | None:
        from app.infrastructure.persistence.database import insurance_designation_revisions_table

        table = insurance_designation_revisions_table
        latest_query = select(
            *table.c,
            func.row_number()
            .over(partition_by=table.c.designation_id, order_by=table.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(table.c.store_id == store_id)
        if cutoff is not None:
            latest_query = latest_query.where(table.c.recorded_at <= cutoff)
        ranked = latest_query.subquery()
        stmt = (
            select(
                ranked.c.prefecture,
                ranked.c.fee_schedule,
                ranked.c.institution,
                ranked.c.valid_from,
                ranked.c.valid_to,
                ranked.c.activated_at,
                ranked.c.recorded_at,
            )
            .where(ranked.c.revision_rank == 1)
            .where(ranked.c.valid_from <= as_of)
            .where((ranked.c.valid_to.is_(None)) | (ranked.c.valid_to > as_of))
            .where(ranked.c.activated_at.is_not(None))
            .order_by(ranked.c.recorded_at.desc())
            .limit(1)
        )
        row = connection.execute(stmt).mappings().one_or_none()
        if row is None:
            return None
        return f"{row['prefecture']}{row['fee_schedule']}{row['institution']}"

    def _resolve_confirmed_standards(
        self, connection: Connection, store_id: str, as_of: date, cutoff: str | None
    ) -> tuple[str, ...]:
        from app.infrastructure.persistence.database import facility_license_revisions_table

        table = facility_license_revisions_table
        latest_query = select(
            *table.c,
            func.row_number()
            .over(partition_by=table.c.license_id, order_by=table.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(table.c.store_id == store_id)
        if cutoff is not None:
            latest_query = latest_query.where(table.c.recorded_at <= cutoff)
        ranked = latest_query.subquery()
        stmt = (
            select(ranked.c.kind, ranked.c.number, ranked.c.recorded_at)
            .where(ranked.c.revision_rank == 1)
            .where(ranked.c.confirmed.is_(True))
            .where(ranked.c.valid_from <= as_of)
            .where((ranked.c.valid_to.is_(None)) | (ranked.c.valid_to > as_of))
            .order_by(ranked.c.kind, ranked.c.recorded_at.desc())
        )
        seen: dict[str, str] = {}
        for row in connection.execute(stmt).mappings().all():
            kind = str(row["kind"])
            if kind not in seen:
                seen[kind] = str(row["number"])
        return tuple(f"{kind}:{seen[kind]}" for kind in sorted(seen))
