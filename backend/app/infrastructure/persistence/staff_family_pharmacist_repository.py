"""かかりつけ薬剤師要件評価の追記専用永続化。"""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Connection, RowMapping, func, insert, select

from app.application.staff.contracts import StoredFamilyPharmacistAssessment
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import FamilyPharmacistAssessmentId, StaffId
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    family_pharmacist_assessment_revisions_table as revisions,
)


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _as_date(value: object) -> date:
    """日付列の値を日付へ変換する。"""
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _restore(row: RowMapping) -> StoredFamilyPharmacistAssessment:
    """行から要件評価と評価時点の入力・算定根拠を復元する。"""
    recorded_at = AwareDatetime(datetime.fromisoformat(str(row["recorded_at"])))
    return StoredFamilyPharmacistAssessment(
        id=str(row["assessment_id"]),
        staff_id=str(row["staff_id"]),
        store_id=str(row["store_id"]),
        as_of=_as_date(row["as_of"]),
        weekly_hours=Decimal(str(row["weekly_hours"])),
        store_tenure_start=_as_date(row["store_tenure_start"]),
        experience_years=Decimal(str(row["experience_years"])),
        certified_pharmacist_verified=bool(row["certified_pharmacist_verified"]),
        community_activity_verified=bool(row["community_activity_verified"]),
        full_time_average_tenure_years=Decimal(str(row["full_time_average_tenure_years"])),
        managing_pharmacist_tenure_years=Decimal(str(row["managing_pharmacist_tenure_years"])),
        person_missing=tuple(str(item) for item in row["person_missing"]),
        store_missing=tuple(str(item) for item in row["store_missing"]),
        unverified_evidence_ids=tuple(str(item) for item in row["unverified_evidence_ids"]),
        tenure_basis=str(row["tenure_basis"]),
        finalized=bool(row["finalized"]),
        recorded_at=recorded_at.value,
        recorded_by=str(row["recorded_by"]),
    )


class SqlAlchemyFamilyPharmacistAssessmentRepository:
    """記録時点における各要件評価の最新改訂を取得する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def latest_for_staff(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[StoredFamilyPharmacistAssessment, ...]:
        """指定スタッフの要件評価の最新改訂を新しい順に返す。"""
        query = select(
            *revisions.c,
            func.row_number()
            .over(
                partition_by=revisions.c.assessment_id,
                order_by=revisions.c.recorded_at.desc(),
            )
            .label("revision_rank"),
        ).where(revisions.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            query = query.where(revisions.c.recorded_at <= _time(recorded_as_of))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.recorded_at.desc(), ranked.c.assessment_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def get(
        self, assessment_id: FamilyPharmacistAssessmentId
    ) -> StoredFamilyPharmacistAssessment | None:
        """IDに一致する要件評価の最新改訂を復元する。"""
        query = select(
            *revisions.c,
            func.row_number().over(order_by=revisions.c.recorded_at.desc()).label("revision_rank"),
        ).where(revisions.c.assessment_id == assessment_id.value)
        ranked = query.subquery()
        stmt = select(ranked).where(ranked.c.revision_rank == 1)
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _restore(row) if row is not None else None

    def append(self, stored: StoredFamilyPharmacistAssessment) -> None:
        """要件評価の改訂を追記する。"""
        self._connection.execute(
            insert(revisions).values(
                assessment_id=stored.id,
                recorded_at=_time(AwareDatetime(stored.recorded_at)),
                staff_id=stored.staff_id,
                store_id=stored.store_id,
                as_of=stored.as_of,
                weekly_hours=str(stored.weekly_hours),
                store_tenure_start=stored.store_tenure_start,
                experience_years=str(stored.experience_years),
                certified_pharmacist_verified=stored.certified_pharmacist_verified,
                community_activity_verified=stored.community_activity_verified,
                full_time_average_tenure_years=str(stored.full_time_average_tenure_years),
                managing_pharmacist_tenure_years=str(stored.managing_pharmacist_tenure_years),
                person_missing=list(stored.person_missing),
                store_missing=list(stored.store_missing),
                unverified_evidence_ids=list(stored.unverified_evidence_ids),
                tenure_basis=stored.tenure_basis,
                finalized=stored.finalized,
                recorded_by=self._audit_context.current.recorded_by,
            )
        )
