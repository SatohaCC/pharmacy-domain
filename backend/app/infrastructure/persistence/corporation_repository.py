"""SQLAlchemy を用いた CorporationRepository 実装。"""

from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, insert, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.entities import Corporation
from app.domain.corporate.exceptions import (
    CorporationNotFoundError,
    DuplicateCorporateNumberError,
    DuplicateCorporationKeyError,
)
from app.domain.corporate.history import (
    CorporationHistory,
    project_corporation_at,
    project_current_corporation,
    snapshot_for_revision,
)
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationKey,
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


def _build_corporation(row: RowMapping) -> Corporation:
    """現在投影の法人行を復元する。"""
    representative = str(row["representative_name"])
    number = row["corporate_number"]
    return Corporation(
        id=CorporationId(str(row["id"])),
        corporation_key=CorporationKey(str(row["corporation_key"])),
        category=CorporationCategory(str(row["category"])),
        name=CorporationName(str(row["name"])),
        representative_name=RepresentativeName(representative) if representative else None,
        corporate_number=CorporateNumber(str(number)) if number is not None else None,
        address=CorporateAddress(str(row["address"])),
        status=CorporationStatus(str(row["status"])),
        created_at=_parse_iso_utc(str(row["created_at"])),
        usage_status=CorporationUsageStatus(str(row["usage_status"])),
        updated_at=_parse_iso_utc(str(row["updated_at"])),
    )


def load_corporation_projection_records(
    connection: Connection, ids: Sequence[str], as_of: date
) -> dict[str, tuple[CorporationRevision, ...]]:
    """指定日を投影するために必要な改訂を法人ごとに取得する。"""
    if not ids:
        return {}
    history = corporation_history_table.c
    ids_in_history = (
        select(history.sequence)
        .where(history.corporation_id == corporations_table.c.id)
        .correlate(corporations_table)
    )
    status_kinds = [kind.value for kind in CorporationChangeKind if kind.is_status_change]
    profiles = ids_in_history.where(history.kind.not_in(status_kinds))
    selected = (
        profiles.where(
            history.valid_from <= as_of,
            or_(history.valid_to.is_(None), history.valid_to > as_of),
        )
        .order_by(history.sequence.desc())
        .limit(1)
        .scalar_subquery()
    )
    later_profiles = profiles.where(history.sequence > selected)
    # 新しい訂正によって、表示する区間の開始・終了が短くなることがある。
    closest_start = (
        later_profiles.where(history.valid_to <= as_of)
        .order_by(history.valid_to.desc(), history.sequence.desc())
        .limit(1)
        .scalar_subquery()
    )
    closest_end = (
        later_profiles.where(history.valid_from > as_of)
        .order_by(history.valid_from, history.sequence)
        .limit(1)
        .scalar_subquery()
    )
    latest_status = (
        ids_in_history.where(history.kind.in_(status_kinds))
        .order_by(history.sequence.desc())
        .limit(1)
        .scalar_subquery()
    )
    fallback = ids_in_history.order_by(history.sequence.desc()).limit(1).scalar_subquery()
    stmt = (
        select(corporation_history_table)
        .select_from(
            corporations_table.join(
                corporation_history_table,
                history.sequence.in_(
                    [selected, closest_start, closest_end, latest_status, fallback]
                ),
            )
        )
        .where(corporations_table.c.id.in_(ids))
        .order_by(history.sequence)
    )
    grouped: dict[str, list[CorporationRevision]] = {}
    for row in connection.execute(stmt).mappings():
        grouped.setdefault(str(row["corporation_id"]), []).append(_row_to_revision(row))
    return {corporation_id: tuple(records) for corporation_id, records in grouped.items()}


def _insert_revision(
    connection: Connection,
    corporation_id: CorporationId,
    revision: CorporationRevision,
    *,
    audit: AuditMetadata,
) -> None:
    connection.execute(
        insert(corporation_history_table).values(
            corporation_id=corporation_id.value,
            valid_from=revision.period.valid_from,
            valid_to=revision.period.valid_to,
            name=revision.name.value,
            representative_name=(
                revision.representative_name.value if revision.representative_name else ""
            ),
            corporate_number=revision.corporate_number.value if revision.corporate_number else None,
            address=revision.address.value,
            status=revision.status.value,
            usage_status=revision.usage_status.value,
            recorded_at=revision.recorded_at.value.isoformat(),
            kind=revision.kind.value,
            evidence=audit.evidence,
            surviving_corporation_id=(
                revision.surviving_corporation_id.value
                if revision.surviving_corporation_id
                else None
            ),
            recorded_by=audit.recorded_by,
        )
    )


class SqlAlchemyCorporationRepository:
    """単一トランザクション接続上で法人集約を永続化するリポジトリ。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def add(self, corporation: Corporation, revision: CorporationRevision) -> CorporationSnapshot:
        """新規法人集約と履歴を挿入する。一意制約違反時はドメイン競合例外を送出する。"""
        corporation.validate_registration(revision)
        current_snapshot = snapshot_for_revision(corporation, revision)
        stmt = insert(corporations_table).values(
            id=corporation.id.value,
            corporation_key=corporation.corporation_key.value,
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
            err_text = str(exc.orig) if exc.orig is not None else str(exc)
            if "corporation_key" in err_text:
                raise DuplicateCorporationKeyError() from exc
            if current_snapshot.corporate_number is not None and "corporate_number" in err_text:
                raise DuplicateCorporateNumberError() from exc
            raise DomainConflictError(
                "法人データの登録が競合しました。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            ) from exc
        _insert_revision(
            self._connection,
            corporation.id,
            revision,
            audit=self._audit_context.current,
        )
        return current_snapshot

    def get(self, corporation_id: CorporationId) -> Corporation | None:
        """法人の現在投影を取得する。"""
        row = self._get_row(corporation_id)
        return _build_corporation(row) if row is not None else None

    def _get_row(self, corporation_id: CorporationId) -> RowMapping | None:
        stmt = select(corporations_table).where(corporations_table.c.id == corporation_id.value)
        return self._connection.execute(stmt).mappings().first()

    def get_at(self, corporation: Corporation, as_of: date) -> CorporationSnapshot | None:
        """変更判断に必要な効力日時点の状態を取得する。"""
        records = load_corporation_projection_records(
            self._connection, [corporation.id.value], as_of
        )
        return project_corporation_at(corporation, records.get(corporation.id.value, ()), as_of)

    def get_with_audit(
        self, corporation_id: CorporationId
    ) -> AuditedAggregate[CorporationHistory] | None:
        """時点照会用に改訂履歴と監査メタデータを取得する。"""
        corp_row = self._get_row(corporation_id)
        if corp_row is None:
            return None
        history_stmt = (
            select(corporation_history_table)
            .where(corporation_history_table.c.corporation_id == corporation_id.value)
            .order_by(corporation_history_table.c.sequence)
        )
        rows = self._connection.execute(history_stmt).mappings().all()
        history = CorporationHistory(
            _build_corporation(corp_row), tuple(_row_to_revision(row) for row in rows)
        )
        return AuditedAggregate(history, dict(_row_to_audit(row) for row in rows))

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

    def exists_by_corporation_key(
        self,
        corporation_key: CorporationKey,
        *,
        exclude_id: CorporationId | None = None,
    ) -> bool:
        """同じ法人 Key を持つ法人が存在するかを返す。"""
        stmt = select(corporations_table.c.id).where(
            corporations_table.c.corporation_key == corporation_key.value
        )
        if exclude_id is not None:
            stmt = stmt.where(corporations_table.c.id != exclude_id.value)
        return self._connection.execute(stmt).first() is not None

    def save(
        self,
        corporation: Corporation,
        *,
        as_of_today: date,
        revision: CorporationRevision | None = None,
    ) -> CorporationSnapshot:
        """変更を追記し、現在投影と同じトランザクションで確定する。"""
        stored = self.get(corporation.id)
        if stored is None:
            raise CorporationNotFoundError()
        records = load_corporation_projection_records(
            self._connection, [corporation.id.value], as_of_today
        ).get(corporation.id.value)
        if not records:
            raise CorporationNotFoundError()
        latest = records[-1]
        if revision == latest:
            return project_current_corporation(stored, records, as_of_today)

        # 履歴を追記しない利用状態の更新でも、古い存続状態の書き戻しを拒否する。
        stale = corporation.status != stored.status or corporation.updated_at < stored.updated_at
        if revision is not None:
            stale = (
                stale
                or corporation.updated_at != stored.updated_at
                or revision.recorded_at <= latest.recorded_at
                or stored.updated_at < latest.recorded_at
            )
        if stale:
            raise DomainConflictError(
                "法人履歴の整合性が一致しません。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            )

        if revision is not None:
            corporation = stored.after_recording(revision)
            records = (*records, revision)
        current_snapshot = project_current_corporation(corporation, records, as_of_today)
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
            err_text = str(exc.orig) if exc.orig is not None else str(exc)
            if "corporation_key" in err_text:
                raise DuplicateCorporationKeyError() from exc
            if current_snapshot.corporate_number is not None and "corporate_number" in err_text:
                raise DuplicateCorporateNumberError() from exc
            raise DomainConflictError(
                "法人データの更新が競合しました。",
                code="CORPORATION_CONFLICT",
                details={"resource": "corporation"},
            ) from exc
        if result.rowcount == 0:
            raise CorporationNotFoundError()
        if revision is not None:
            _insert_revision(
                self._connection, corporation.id, revision, audit=self._audit_context.current
            )
        return current_snapshot
