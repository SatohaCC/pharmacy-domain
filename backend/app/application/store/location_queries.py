"""店舗の物理拠点参照系（Query）のユースケース実装。"""

from datetime import date, datetime

from app.application.store.contracts import StoreLocationItem
from app.application.store.location_mappers import (
    revision_to_store_location_item,
    to_store_location_item,
)
from app.application.store.mappers import parse_recorded_cutoff, to_application_error
from app.application.store.ports import StoreLocationQueryGateway
from app.domain.foundation.exceptions import DomainError
from app.domain.store.exceptions import StoreLocationNotFoundError, StoreNotFoundError
from app.domain.store.identifiers import StoreId, StoreLocationId


class StoreLocationQueryService:
    """店舗の物理拠点一覧（時点照会対応）と改訂履歴照会を担う Query サービス。"""

    def __init__(self, query_gateway: StoreLocationQueryGateway) -> None:
        self._query_gateway = query_gateway

    def list_locations(
        self,
        store_id: str,
        *,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreLocationItem, ...]:
        """店舗の物理拠点一覧（有効日・記録時点絞り込み可）を取得する。"""
        try:
            target_store_id = StoreId(store_id)
            if not self._query_gateway.store_exists(target_store_id):
                raise StoreNotFoundError(store_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            audited_list = self._query_gateway.list_locations(
                target_store_id,
                as_of=as_of,
                recorded_as_of=cutoff,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return tuple(
            to_store_location_item(
                audited.aggregate,
                audit=audited.audit_for(audited.aggregate.recorded_at),
            )
            for audited in audited_list
        )

    def list_location_history(
        self, store_id: str, location_id: str
    ) -> tuple[StoreLocationItem, ...]:
        """指定物理拠点の改訂履歴を記録日時昇順で取得する。"""
        try:
            target_store_id = StoreId(store_id)
            target_location_id = StoreLocationId(location_id)
            if not self._query_gateway.store_exists(target_store_id):
                raise StoreNotFoundError(store_id)
            revisions = self._query_gateway.list_revisions(target_store_id, target_location_id)
            if not revisions:
                raise StoreLocationNotFoundError(location_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return tuple(
            revision_to_store_location_item(
                target_store_id,
                target_location_id,
                revision,
                audit=audit,
            )
            for revision, audit in revisions
        )
