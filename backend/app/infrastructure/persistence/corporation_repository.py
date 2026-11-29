"""SQLAlchemy を用いた CorporationRepository 実装。"""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.entities import Corporation
from app.domain.corporate.exceptions import (
    CorporationNotFoundError,
    DuplicateCorporateNumberError,
)
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationName,
    RepresentativeName,
)
from app.domain.corporate.value_objects import (
    CorporationCategory,
    CorporationChangeKind,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
)
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import corporation_history_table, corporations_table


def _parse_iso_utc(raw: str) -> AwareDatetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return AwareDatetime(parsed.replace(tzinfo=UTC))
    return AwareDatetime(parsed)


def _row_to_revision(row: RowMapping) -> CorporationRevision:
    value = row["corporate_number"]
    raw_representative_name = str(row["representative_name"])
    survivor = row["surviving_corporation_id"]
    return CorporationRevision(
        name=CorporationName(str(row["name"])),
        representative_name=(
            RepresentativeName(raw_representative_name) if raw_representative_name else None
        ),
        corporate_number=CorporateNumber(str(value)) if value is not None else None,
        address=CorporateAddress(str(row["address"])),
        status=CorporationStatus(str(row["status"])),
        usage_status=CorporationUsageStatus(str(row["usage_status"])),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        recorded_at=_parse_iso_utc(str(row["recorded_at"])),
        kind=CorporationChangeKind(str(row["kind"])),
        surviving_corporation_id=CorporationId(str(survivor)) if survivor is not None else None,
    )


def _row_to_audit(row: RowMapping) -> tuple[datetime, AuditMetadata]:
    raw_evidence = row["evidence"]
    raw_recorded_by = row["recorded_by"]
    recorded_at = _parse_iso_utc(str(row["recorded_at"])).value.astimezone(UTC)
    return recorded_at, AuditMetadata(
        evidence=str(raw_evidence) if raw_evidence is not None else None,
        recorded_by=str(raw_recorded_by) if raw_recorded_by is not None else None,
    )


def _build_corporation(corp_row: RowMapping, history_rows: Sequence[RowMapping]) -> Corporation:
    """DB の法人行と履歴行から法人集約ルートを再構築する。"""
    return Corporation(
        id=CorporationId(str(corp_row["id"])),
        category=CorporationCategory(str(corp_row["category"])),
        created_at=_parse_iso_utc(str(corp_row["created_at"])),
        usage_status=CorporationUsageStatus(str(corp_row["usage_status"])),
        updated_at=_parse_iso_utc(str(corp_row["updated_at"])),
        revisions=tuple(_row_to_revision(row) for row in history_rows),
    )


def _insert_revisions(
    connection: Connection,
    corporation_id: CorporationId,
    revisions: Sequence[CorporationRevision],
    *,
    audit: AuditMetadata,
) -> None:
    if not revisions:
        return
    rows = [
        {
            "corporation_id": corporation_id.value,
            "valid_from": rev.period.valid_from,
            "valid_to": rev.period.valid_to,
            "name": rev.name.value,
            "representative_name": (
                rev.representative_name.value if rev.representative_name is not None else ""
            ),
            "corporate_number": (
                rev.corporate_number.value if rev.corporate_number is not None else None
            ),
            "address": rev.address.value,
            "status": rev.status.value,
            "usage_status": rev.usage_status.value,
            "recorded_at": rev.recorded_at.value.isoformat(),
            "kind": rev.kind.value,
            "evidence": audit.evidence,
            "surviving_corporation_id": (
                rev.surviving_corporation_id.value
                if rev.surviving_corporation_id is not None
                else None
            ),
            "recorded_by": audit.recorded_by,
        }
        for rev in revisions
    ]
    connection.execute(insert(corporation_history_table), rows)


class SqlAlchemyCorporationRepository:
    """単一トランザクション接続上で法人集約を永続化するリポジトリ。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def add(self, corporation: Corporation, *, current_snapshot: CorporationSnapshot) -> None:
        """新規法人集約と履歴を挿入する。一意制約違反時はドメイン競合例外を送出する。"""
        stmt = insert(corporations_table).values(
            id=corporation.id.value,
            category=corporation.category.value,
            name=current_snapshot.name.value,
            representative_name=(
                current_snapshot.representative_name.value
                if current_snapshot.representative_name is not None
                else ""
            ),
            corporate_number=(
                current_snapshot.corporate_number.value
                if current_snapshot.corporate_number is not None
                else None
            ),
            address=current_snapshot.address.value,
            status=corporation.status.value,
            usage_status=corporation.usage_status.value,
            created_at=corporation.created_at.value.isoformat(),
            updated_at=corporation.updated_at.value.isoformat(),
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            if current_snapshot.corporate_number is not None and "corporate_number" in str(exc):
                raise DuplicateCorporateNumberError() from exc
            raise DomainConflictError(
                "法人データの登録が競合しました。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            ) from exc
        _insert_revisions(
            self._connection,
            corporation.id,
            corporation.revisions,
            audit=self._audit_context.current,
        )

    def get(self, corporation_id: CorporationId) -> Corporation | None:
        """ID に一致する法人集約と履歴を取得し、ドメイン不変条件を検証して復元する。"""
        audited = self.get_with_audit(corporation_id)
        return audited.aggregate if audited is not None else None

    def get_with_audit(self, corporation_id: CorporationId) -> AuditedAggregate[Corporation] | None:
        """ID に一致する法人集約と監査メタデータを取得し、ドメイン不変条件を検証して復元する。"""
        corp_stmt = select(corporations_table).where(
            corporations_table.c.id == corporation_id.value
        )
        corp_row = self._connection.execute(corp_stmt).mappings().first()
        if corp_row is None:
            return None
        history_stmt = (
            select(corporation_history_table)
            .where(corporation_history_table.c.corporation_id == corporation_id.value)
            .order_by(corporation_history_table.c.sequence)
        )
        history_rows = self._connection.execute(history_stmt).mappings().all()
        corporation = _build_corporation(corp_row, history_rows)
        audit_by_recorded_at = dict(_row_to_audit(row) for row in history_rows)
        return AuditedAggregate(
            aggregate=corporation,
            audit_by_recorded_at=audit_by_recorded_at,
        )

    def exists_by_corporate_number(
        self,
        corporate_number: CorporateNumber,
        *,
        exclude_id: CorporationId | None = None,
    ) -> bool:
        """同じ 13 桁法人番号を持つ法人が存在するかを返す。"""
        stmt = select(corporations_table.c.id).where(
            corporations_table.c.corporate_number == corporate_number.value
        )
        if exclude_id is not None:
            stmt = stmt.where(corporations_table.c.id != exclude_id.value)
        return self._connection.execute(stmt).first() is not None

    def save(self, corporation: Corporation, *, current_snapshot: CorporationSnapshot) -> None:
        """既存法人の現在状態と追記された履歴を保存する。"""
        stmt = (
            update(corporations_table)
            .where(corporations_table.c.id == corporation.id.value)
            .values(
                name=current_snapshot.name.value,
                representative_name=(
                    current_snapshot.representative_name.value
                    if current_snapshot.representative_name is not None
                    else ""
                ),
                corporate_number=(
                    current_snapshot.corporate_number.value
                    if current_snapshot.corporate_number is not None
                    else None
                ),
                address=current_snapshot.address.value,
                status=corporation.status.value,
                usage_status=corporation.usage_status.value,
                updated_at=corporation.updated_at.value.isoformat(),
            )
        )
        try:
            result = self._connection.execute(stmt)
        except IntegrityError as exc:
            if current_snapshot.corporate_number is not None and "corporate_number" in str(exc):
                raise DuplicateCorporateNumberError() from exc
            raise DomainConflictError(
                "法人データの更新が競合しました。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            ) from exc
        if result.rowcount == 0:
            raise CorporationNotFoundError()

        existing_count = self._connection.execute(
            select(func.count())
            .select_from(corporation_history_table)
            .where(corporation_history_table.c.corporation_id == corporation.id.value)
        ).scalar_one()
        if existing_count > len(corporation.revisions):
            raise DomainConflictError(
                "法人履歴の整合性が一致しません。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            )
        _insert_revisions(
            self._connection,
            corporation.id,
            corporation.revisions[existing_count:],
            audit=self._audit_context.current,
        )
