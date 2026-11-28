"""SQLAlchemy を用いた StoreRepository / StoreOperatorAssignmentRepository 実装。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, delete, insert, select, update

from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.history import StoreHistory, StoreHistoryRecord
from app.domain.store.identifiers import (
    OperatorCorporationId,
    StoreId,
    StoreOperatorAssignmentId,
)
from app.domain.store.primitives import StoreEvidence, StoreName
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreChangeKind,
    StoreSystemInputStatus,
)
from app.infrastructure.persistence.database import (
    corporations_table,
    store_history_table,
    store_operator_assignments_table,
    stores_table,
)


def _parse_iso_utc(raw: str) -> AwareDatetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return AwareDatetime(parsed.replace(tzinfo=UTC))
    return AwareDatetime(parsed)


def _row_to_store(row: RowMapping) -> PharmacyStore:
    return PharmacyStore(
        id=StoreId(str(row["id"])),
        name=StoreName(str(row["name"])),
        business_status=StoreBusinessStatus(str(row["business_status"])),
        system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
        created_at=_parse_iso_utc(str(row["created_at"])),
        updated_at=_parse_iso_utc(str(row["updated_at"])),
    )


def row_to_store_history_record(row: RowMapping) -> StoreHistoryRecord:
    """DB 行から StoreHistoryRecord を復元する。"""
    evidence = row["evidence"]
    recorded_by = row["recorded_by"]
    return StoreHistoryRecord(
        store=PharmacyStore(
            id=StoreId(str(row["store_id"])),
            name=StoreName(str(row["name"])),
            business_status=StoreBusinessStatus(str(row["business_status"])),
            system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
            created_at=_parse_iso_utc(str(row["created_at"])),
            updated_at=_parse_iso_utc(str(row["recorded_at"])),
        ),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        kind=StoreChangeKind(str(row["kind"])),
        evidence=StoreEvidence(str(evidence)) if evidence is not None else None,
        recorded_by=str(recorded_by) if recorded_by is not None else None,
    )


def row_to_operator_assignment(row: RowMapping) -> StoreOperatorAssignment:
    """DB 行から StoreOperatorAssignment を復元する。"""
    evidence = row["evidence"]
    recorded_by = row["recorded_by"]
    return StoreOperatorAssignment(
        id=StoreOperatorAssignmentId(str(row["id"])),
        store_id=StoreId(str(row["store_id"])),
        operator_corporation_id=OperatorCorporationId(str(row["operator_corporation_id"])),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        evidence=StoreEvidence(str(evidence)) if evidence is not None else None,
        recorded_at=_parse_iso_utc(str(row["recorded_at"])),
        recorded_by=str(recorded_by) if recorded_by is not None else None,
    )


class SqlAlchemyStoreRepository:
    """単一トランザクション接続上で店舗集約と履歴を永続化するリポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def _insert_history_record(self, record: StoreHistoryRecord) -> None:
        state = record.store
        self._connection.execute(
            insert(store_history_table).values(
                store_id=state.id.value,
                valid_from=record.period.valid_from,
                valid_to=record.period.valid_to,
                name=state.name.value,
                business_status=state.business_status.value,
                system_input_status=state.system_input_status.value,
                recorded_at=record.recorded_at.value.isoformat(),
                kind=record.kind.value,
                evidence=record.evidence.value if record.evidence is not None else None,
                recorded_by=record.recorded_by,
            )
        )

    def add(self, store: PharmacyStore, initial_record: StoreHistoryRecord) -> None:
        """新規店舗と初回履歴を挿入する。"""
        self._connection.execute(
            insert(stores_table).values(
                id=store.id.value,
                name=store.name.value,
                business_status=store.business_status.value,
                system_input_status=store.system_input_status.value,
                created_at=store.created_at.value.isoformat(),
                updated_at=store.updated_at.value.isoformat(),
            )
        )
        self._insert_history_record(initial_record)

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """ID に一致する店舗を取得する。"""
        stmt = select(stores_table).where(stores_table.c.id == store_id.value)
        row = self._connection.execute(stmt).mappings().first()
        return _row_to_store(row) if row is not None else None

    def get_history(self, store_id: StoreId) -> StoreHistory | None:
        """店舗が存在すれば履歴を復元して返す。"""
        if self.get(store_id) is None:
            return None
        stmt = (
            select(store_history_table, stores_table.c.created_at)
            .join(stores_table, store_history_table.c.store_id == stores_table.c.id)
            .where(store_history_table.c.store_id == store_id.value)
            .order_by(store_history_table.c.sequence)
        )
        records = tuple(
            row_to_store_history_record(row) for row in self._connection.execute(stmt).mappings()
        )
        return StoreHistory(records)

    def save(self, store: PharmacyStore, new_record: StoreHistoryRecord) -> None:
        """店舗現在状態を更新し、新しい履歴を追記する。"""
        stmt = (
            update(stores_table)
            .where(stores_table.c.id == store.id.value)
            .values(
                name=store.name.value,
                business_status=store.business_status.value,
                system_input_status=store.system_input_status.value,
                updated_at=store.updated_at.value.isoformat(),
            )
        )
        result = self._connection.execute(stmt)
        if result.rowcount == 0:
            raise StoreNotFoundError(store.id.value)
        self._insert_history_record(new_record)

    def replace_history(self, store_id: StoreId, history: StoreHistory) -> None:
        """期間が更新された履歴を追記順で同期保存する。"""
        self._connection.execute(
            delete(store_history_table).where(store_history_table.c.store_id == store_id.value)
        )
        for record in history.records:
            self._insert_history_record(record)


class SqlAlchemyStoreOperatorAssignmentRepository:
    """単一トランザクション接続上で開設者関係を永続化するリポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(self, assignment: StoreOperatorAssignment) -> None:
        """開設者関係を新規挿入する。"""
        self._connection.execute(
            insert(store_operator_assignments_table).values(
                id=assignment.id.value,
                store_id=assignment.store_id.value,
                operator_corporation_id=assignment.operator_corporation_id.value,
                valid_from=assignment.period.valid_from,
                valid_to=assignment.period.valid_to,
                evidence=assignment.evidence.value if assignment.evidence is not None else None,
                recorded_at=assignment.recorded_at.value.isoformat(),
                recorded_by=assignment.recorded_by,
            )
        )

    def update(self, assignment: StoreOperatorAssignment) -> None:
        """終了日・根拠・記録情報を更新する。"""
        self._connection.execute(
            update(store_operator_assignments_table)
            .where(store_operator_assignments_table.c.id == assignment.id.value)
            .values(
                valid_to=assignment.period.valid_to,
                evidence=assignment.evidence.value if assignment.evidence is not None else None,
                recorded_at=assignment.recorded_at.value.isoformat(),
                recorded_by=assignment.recorded_by,
            )
        )

    def list_by_store(self, store_id: StoreId) -> tuple[StoreOperatorAssignment, ...]:
        """店舗に紐づく開設者関係の全履歴を開始日・記録日時順で返す。"""
        stmt = (
            select(store_operator_assignments_table)
            .where(store_operator_assignments_table.c.store_id == store_id.value)
            .order_by(
                store_operator_assignments_table.c.valid_from,
                store_operator_assignments_table.c.recorded_at,
            )
        )
        return tuple(
            row_to_operator_assignment(row) for row in self._connection.execute(stmt).mappings()
        )

    def find_active_on(self, store_id: StoreId, as_of: date) -> StoreOperatorAssignment | None:
        """指定日時点で有効な開設者関係を返す。"""
        matching = [item for item in self.list_by_store(store_id) if item.period.contains(as_of)]
        return matching[-1] if matching else None


class SqlAlchemyOperatorCorporationLookup:
    """同一接続上で開設者法人の存続状態を照会する実装。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列、存在しなければ None を返す。"""
        stmt = select(corporations_table.c.status).where(corporations_table.c.id == corporation_id)
        row = self._connection.execute(stmt).first()
        return str(row[0]) if row is not None else None
