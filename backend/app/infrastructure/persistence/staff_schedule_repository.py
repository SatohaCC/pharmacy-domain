"""店舗の営業時間更新権限の永続化。"""

from datetime import date

from sqlalchemy import insert, select

from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.auth.identifiers import UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.database import staff_schedule_grants_table as grants
from app.infrastructure.persistence.database import staff_schedule_revocations_table as revocations
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
    load_effective_operations,
)


class SqlAlchemyStaffScheduleRepository(SqlAlchemyStoreOperationRepository):
    """付与・取消の証跡と店舗運用の改訂を同じ接続で扱う。"""

    def active_grant(self, staff_id: StaffId, store_id: StoreId, start: date) -> str | None:
        return self._connection.execute(
            select(grants.c.id).where(
                grants.c.staff_id == staff_id.value,
                grants.c.store_id == store_id.value,
                grants.c.ownership_start == start,
                ~select(revocations.c.grant_id)
                .where(revocations.c.grant_id == grants.c.id)
                .exists(),
            )
        ).scalar_one_or_none()

    def grant(
        self,
        grant_id: str,
        staff_id: StaffId,
        store_id: StoreId,
        start: date,
        actor_id: UserId,
        at: AwareDatetime,
    ) -> None:
        self._connection.execute(
            insert(grants).values(
                id=grant_id,
                staff_id=staff_id.value,
                store_id=store_id.value,
                ownership_start=start,
                granted_by=actor_id.value,
                granted_at=at.value.isoformat(),
            )
        )

    def revoke(self, grant_id: str, actor_id: UserId, at: AwareDatetime) -> None:
        self._connection.execute(
            insert(revocations).values(
                grant_id=grant_id, revoked_by=actor_id.value, revoked_at=at.value.isoformat()
            )
        )

    def get_effective(self, store_id: StoreId, day: date) -> tuple[AuditedStoreOperation, ...]:
        return load_effective_operations(self._connection, store_id, as_of=day, recorded_as_of=None)
