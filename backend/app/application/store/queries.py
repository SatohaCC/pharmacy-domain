"""店舗参照系（Query）のユースケース実装。"""

from datetime import UTC, date, datetime

from app.application.foundation.errors import ApplicationNotFoundError
from app.application.store.contracts import (
    ListStoresQuery,
    StoreCorporationPeriodItem,
    StoreHistoryItem,
    StoreItem,
    StoreListResult,
)
from app.application.store.mappers import (
    to_application_error,
    to_store_corporation_period_item,
    to_store_history_item,
)
from app.application.store.ports import StoreQueryGateway
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.identifiers import StoreId


def _recorded_cutoff(value: datetime) -> AwareDatetime:
    timestamp = AwareDatetime(value if value.tzinfo is not None else value.replace(tzinfo=UTC))
    try:
        return AwareDatetime(timestamp.value.astimezone(UTC))
    except OverflowError as exc:
        raise DomainValidationError(
            "記録日時が UTC で扱える範囲を超えています。", details={"field": "recorded_as_of"}
        ) from exc


class StoreQueryService:
    """店舗の一覧・詳細・時点復元・所属法人履歴参照を担う Query サービス。"""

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
        audited = self._query_gateway.get_store_history(target_id)
        if audited is None:
            raise to_application_error(StoreNotFoundError(store_id))
        snapshot = audited.aggregate.snapshot_at(as_of, cutoff)
        if snapshot is None:
            raise ApplicationNotFoundError(
                "指定日の店舗履歴が見つかりません。",
                code="STORE_HISTORY_NOT_FOUND",
                details={"store_id": store_id, "as_of": as_of.isoformat()},
            )
        return to_store_history_item(snapshot, audit=audited.audit_for(snapshot.event_recorded_at))

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗一覧を取得する。"""
        return self._query_gateway.list_stores(query)

    def list_history(self, store_id: str) -> tuple[StoreHistoryItem, ...]:
        """店舗の変更履歴を追記順で取得する。"""
        try:
            target_id = StoreId(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        audited = self._query_gateway.get_store_history(target_id)
        if audited is None:
            raise to_application_error(StoreNotFoundError(store_id))
        return tuple(
            to_store_history_item(snap, audit=audited.audit_for(snap.event_recorded_at))
            for snap in audited.aggregate.history_snapshots()
        )

    def list_corporation_periods(
        self,
        store_id: str,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreCorporationPeriodItem, ...]:
        """店舗の所属法人（開設者）履歴一覧（as_of / recorded_as_of 指定可）を取得する。"""
        try:
            target_id = StoreId(store_id)
            cutoff = _recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
        except DomainError as exc:
            raise to_application_error(exc) from exc
        audited = self._query_gateway.get_store_history(target_id)
        if audited is None:
            raise to_application_error(StoreNotFoundError(store_id))
        periods = audited.aggregate.corporation_periods(as_of=as_of, recorded_as_of=cutoff)
        return tuple(
            to_store_corporation_period_item(item, audit=audited.audit_for(item.recorded_at))
            for item in periods
        )
