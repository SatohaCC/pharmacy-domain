"""勤怠取込の法人別再取込照合。"""

from datetime import UTC

from sqlalchemy import Connection, insert, select

from app.domain.corporate.identifiers import CorporationId
from app.domain.staff.attendance import WorkRecord
from app.infrastructure.persistence.database import staff_work_imports_table as imports


class SqlAlchemyWorkImportRepository:
    """外部実績を取込時の改訂へ結び付ける。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def find(self, corporation_id: CorporationId, source: str, external_id: str) -> str | None:
        return self._connection.execute(
            select(imports.c.work_id).where(
                imports.c.corporation_id == corporation_id.value,
                imports.c.source == source,
                imports.c.external_id == external_id,
            )
        ).scalar_one_or_none()

    def append(
        self,
        corporation_id: CorporationId,
        source: str,
        external_id: str,
        work: WorkRecord,
    ) -> None:
        self._connection.execute(
            insert(imports).values(
                corporation_id=corporation_id.value,
                source=source,
                external_id=external_id,
                work_id=work.id,
                recorded_at=work.recorded_at.value.astimezone(UTC).isoformat(
                    timespec="microseconds"
                ),
            )
        )
