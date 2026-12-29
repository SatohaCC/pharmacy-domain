"""スタッフの資格更新・研修・地域活動実績の追記専用永続化。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.auth.identifiers import UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import ProfessionalDevelopmentRecord
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import (
    DevelopmentTitle,
    EvaluationFramework,
    EvidenceReference,
    OrganizerName,
    VerificationNote,
)
from app.domain.staff.value_objects import (
    DevelopmentCategory,
    VerificationStatus,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    staff_professional_development_revisions_table as revisions,
)


def _time(stamp: AwareDatetime) -> str:
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _restore(row: RowMapping) -> AuditedAggregate[ProfessionalDevelopmentRecord]:
    item = ProfessionalDevelopmentRecord(
        id=row["record_id"],
        staff_id=StaffId(row["staff_id"]),
        category=DevelopmentCategory(row["category"]),
        title=DevelopmentTitle(row["title"]),
        organizer=OrganizerName(row["organizer"]),
        occurred_on=date.fromisoformat(row["occurred_on"]),
        period=EffectiveDateRange(
            date.fromisoformat(row["valid_from"]),
            date.fromisoformat(row["valid_to"]) if row["valid_to"] else None,
        ),
        evaluation_framework=EvaluationFramework(row["evaluation_framework"]),
        evidence_reference=(
            EvidenceReference(row["evidence_reference"])
            if row["evidence_reference"] is not None
            else None
        ),
        verification_status=VerificationStatus(row["verification_status"]),
        verified_by=UserId(row["verified_by"]) if row["verified_by"] is not None else None,
        verified_at=(
            AwareDatetime(datetime.fromisoformat(row["verified_at"]))
            if row["verified_at"] is not None
            else None
        ),
        verification_note=(
            VerificationNote(row["verification_note"])
            if row["verification_note"] is not None
            else None
        ),
        recorded_at=AwareDatetime(datetime.fromisoformat(row["recorded_at"])),
    )
    return AuditedAggregate(
        item,
        {item.recorded_at.value.astimezone(UTC): AuditMetadata(recorded_by=row["recorded_by"])},
    )


class SqlAlchemyStaffProfessionalDevelopmentRepository:
    """記録時点における各資格更新・研修・地域活動実績の最新改訂を取得する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[ProfessionalDevelopmentRecord], ...]:
        query = select(
            *revisions.c,
            func.row_number()
            .over(partition_by=revisions.c.record_id, order_by=revisions.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(revisions.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            query = query.where(revisions.c.recorded_at <= _time(recorded_as_of))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.occurred_on.desc(), ranked.c.record_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def append(self, item: ProfessionalDevelopmentRecord) -> None:
        self._connection.execute(
            insert(revisions).values(
                record_id=item.id,
                staff_id=item.staff_id.value,
                category=item.category.value,
                title=item.title.value,
                organizer=item.organizer.value,
                occurred_on=item.occurred_on.isoformat(),
                valid_from=item.period.valid_from.isoformat(),
                valid_to=item.period.valid_to.isoformat() if item.period.valid_to else None,
                evaluation_framework=item.evaluation_framework.value,
                evidence_reference=(
                    item.evidence_reference.value if item.evidence_reference is not None else None
                ),
                verification_status=item.verification_status.value,
                verified_by=item.verified_by.value if item.verified_by is not None else None,
                verified_at=_time(item.verified_at) if item.verified_at is not None else None,
                verification_note=(
                    item.verification_note.value if item.verification_note is not None else None
                ),
                recorded_at=_time(item.recorded_at),
                recorded_by=self._audit_context.current.recorded_by,
            )
        )
