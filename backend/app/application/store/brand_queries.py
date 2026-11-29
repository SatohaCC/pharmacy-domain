"""店舗の屋号割当参照系（Query）のユースケース実装。"""

from datetime import date, datetime

from app.application.store.brand_mappers import (
    revision_to_store_brand_item,
    to_store_brand_item,
)
from app.application.store.contracts import CorporationStoreBrandItem, StoreBrandAssignmentItem
from app.application.store.mappers import parse_recorded_cutoff, to_application_error
from app.application.store.ports import StoreBrandQueryGateway
from app.domain.foundation.exceptions import DomainError
from app.domain.store.exceptions import StoreBrandAssignmentNotFoundError, StoreNotFoundError
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId


class StoreBrandQueryService:
    """店舗の屋号割当一覧（時点照会対応）と改訂履歴照会を担う Query サービス。"""

    def __init__(self, query_gateway: StoreBrandQueryGateway) -> None:
        self._query_gateway = query_gateway

    def list_corporation_brands(self, corporation_id: str) -> tuple[CorporationStoreBrandItem, ...]:
        """法人が管理する店舗屋号を返す。"""
        try:
            return self._query_gateway.list_corporation_brands(corporation_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def list_brands(
        self,
        store_id: str,
        *,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreBrandAssignmentItem, ...]:
        """店舗の屋号割当一覧（有効日・記録時点絞り込み可）を取得する。"""
        try:
            target_store_id = StoreId(store_id)
            if not self._query_gateway.store_exists(target_store_id):
                raise StoreNotFoundError(store_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            audited_list = self._query_gateway.list_brands(
                target_store_id,
                as_of=as_of,
                recorded_as_of=cutoff,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return tuple(
            to_store_brand_item(
                audited.aggregate,
                audit=audited.audit_for(audited.aggregate.recorded_at),
            )
            for audited in audited_list
        )

    def list_brand_history(
        self, store_id: str, assignment_id: str
    ) -> tuple[StoreBrandAssignmentItem, ...]:
        """指定屋号割当の改訂履歴を記録日時昇順で取得する。"""
        try:
            target_store_id = StoreId(store_id)
            target_assignment_id = StoreBrandAssignmentId(assignment_id)
            if not self._query_gateway.store_exists(target_store_id):
                raise StoreNotFoundError(store_id)
            revisions = self._query_gateway.list_revisions(target_store_id, target_assignment_id)
            if not revisions:
                raise StoreBrandAssignmentNotFoundError(assignment_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return tuple(
            revision_to_store_brand_item(
                target_store_id,
                target_assignment_id,
                revision,
                audit=audit,
            )
            for revision, audit in revisions
        )
