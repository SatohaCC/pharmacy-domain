"""店舗参照系（Query）のユースケース実装。"""

from datetime import UTC, date, datetime

from app.application.foundation.errors import ApplicationNotFoundError
from app.application.store.contracts import (
    ListStoresQuery,
    StoreHistoryItem,
    StoreItem,
    StoreListResult,
    StoreOperatorAssignmentItem,
)
from app.application.store.mappers import (
    to_application_error,
    to_operator_assignment_item,
    to_store_history_item,
)
from app.application.store.ports import StoreQueryGateway
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.history import StoreHistory
from app.domain.store.identifiers import StoreId


def _recorded_cutoff(value: datetime) -> AwareDatetime:
    return AwareDatetime(value if value.tzinfo is not None else value.replace(tzinfo=UTC))


class StoreQueryService:
    """店舗の一覧・詳細・時点復元・開設者履歴参照を担う Query サービス。"""

    def __init__(self, query_gateway: StoreQueryGateway) -> None:
        self._query_gateway = query_gateway

    def get_store(self, store_id: str) -> StoreItem:
        """現在の店舗詳細を取得する。"""
        try:
            target_id = StoreId(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        item = self._query_gateway.get_store(target_id.value)
        if item is None:
            raise ApplicationNotFoundError(
                "指定された店舗が見つかりません。",
                code="STORE_NOT_FOUND",
                details={"store_id": store_id},
            )
        return item

    def get_store_at(
        self,
        store_id: str,
        as_of: date,
        recorded_as_of: datetime | None = None,
    ) -> StoreHistoryItem:
        """指定日・指定記録時点で有効だった店舗状態を復元する。"""
        try:
            target_id = StoreId(store_id)
            cutoff = _recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
        except DomainError as exc:
            raise to_application_error(exc) from exc
        records = self._query_gateway.get_history(target_id)
        if records is None:
            raise to_application_error(StoreNotFoundError(store_id))
        record = StoreHistory(records).at(as_of, cutoff)
        if record is None:
            raise ApplicationNotFoundError(
                "指定日の店舗履歴が見つかりません。",
                code="STORE_HISTORY_NOT_FOUND",
                details={"store_id": store_id, "as_of": as_of.isoformat()},
            )
        assignments = self._query_gateway.list_operator_assignments(
            target_id, as_of=as_of, recorded_as_of=cutoff
        )
        operator_id = (
            assignments[-1].operator_corporation_id.value
            if assignments is not None and len(assignments) > 0
            else None
        )
        return to_store_history_item(record, current_operator_corporation_id=operator_id)

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗一覧を取得する。"""
        return self._query_gateway.list_stores(query)

    def list_history(self, store_id: str) -> tuple[StoreHistoryItem, ...]:
        """店舗の変更履歴を追記順で取得する。"""
        try:
            target_id = StoreId(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        records = self._query_gateway.get_history(target_id)
        if records is None:
            raise to_application_error(StoreNotFoundError(store_id))
        return tuple(to_store_history_item(record) for record in records)

    def list_operator_assignments(
        self,
        store_id: str,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreOperatorAssignmentItem, ...]:
        """店舗の開設者関係一覧（as_of / recorded_as_of 指定可）を取得する。"""
        try:
            target_id = StoreId(store_id)
            cutoff = _recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
        except DomainError as exc:
            raise to_application_error(exc) from exc
        assignments = self._query_gateway.list_operator_assignments(
            target_id, as_of=as_of, recorded_as_of=cutoff
        )
        if assignments is None:
            raise to_application_error(StoreNotFoundError(store_id))
        return tuple(
            to_operator_assignment_item(item, revision=item.revision_at(cutoff))
            for item in assignments
        )
