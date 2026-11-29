"""店舗運用情報の追記改訂を保存し、指定した効力日・記録時点で復元する。"""

from dataclasses import asdict
from datetime import date
from typing import Any

from sqlalchemy import Connection, Engine, RowMapping, func, insert, select

from app.application.foundation.audit import AuditMetadata
from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.history import (
    StoreOperationData,
    StoreOperationRevision,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import (
    HolidayRotation,
    OpeningDayException,
    OpeningInterval,
    PostingConfirmation,
    StoreChangeKind,
    StoreContact,
    StorePostings,
    StoreSchedule,
    WeeklyOpeningHours,
)
from app.infrastructure.persistence.database import (
    store_events_table,
    store_operation_revisions_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time

_revisions = store_operation_revisions_table


def _encode(data: StoreOperationData) -> tuple[str, dict[str, Any]]:
    match data:
        case StoreContact():
            return "contact", asdict(data)
        case StoreSchedule():
            payload = asdict(data)
            for item in (*payload["exceptions"], *payload["rotations"]):
                item["on"] = item["on"].isoformat()
            return "schedule", payload
        case StorePostings():
            return "postings", asdict(data)


def _intervals(payload: list[dict[str, str]]) -> tuple[OpeningInterval, ...]:
    return tuple(OpeningInterval(start=item["start"], end=item["end"]) for item in payload)


def _decode(kind: str, payload: dict[str, Any]) -> StoreOperationData:
    match kind:
        case "contact":
            return StoreContact(phone=payload["phone"], fax=payload["fax"], email=payload["email"])
        case "schedule":
            return StoreSchedule(
                weekly=tuple(
                    WeeklyOpeningHours(item["weekday"], _intervals(item["intervals"]))
                    for item in payload["weekly"]
                ),
                exceptions=tuple(
                    OpeningDayException(
                        date.fromisoformat(item["on"]), item["kind"], _intervals(item["intervals"])
                    )
                    for item in payload["exceptions"]
                ),
                rotations=tuple(
                    HolidayRotation(date.fromisoformat(item["on"]), _intervals(item["intervals"]))
                    for item in payload["rotations"]
                ),
            )
        case "postings":
            return StorePostings(
                tuple(
                    PostingConfirmation(
                        item["topic"], item["premises_confirmed"], item["website_confirmed"]
                    )
                    for item in payload["confirmations"]
                )
            )
        case _:
            raise ValueError("未知の店舗運用情報種別です。")


def _to_operation(row: RowMapping) -> AuditedStoreOperation:
    return (
        StoreOperationRevision(
            valid_from=row["valid_from"],
            recorded_at=parse_iso_utc(row["recorded_at"]),
            data=_decode(row["kind"], row["payload"]),
        ),
        AuditMetadata(evidence=row["evidence"], recorded_by=row["recorded_by"]),
    )


class SqlAlchemyStoreOperationRepository:
    """同一店舗の運用情報改訂を店舗書き込みロック内で追記する。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def latest_recorded_at(self, store_id: StoreId) -> AwareDatetime | None:
        """指定店舗の運用情報の最終記録時点を返す。"""
        statement = (
            select(_revisions.c.recorded_at)
            .where(_revisions.c.store_id == store_id.value)
            .order_by(_revisions.c.recorded_at.desc())
            .limit(1)
        )
        value = self._connection.execute(statement).scalar_one_or_none()
        return parse_iso_utc(value) if value is not None else None

    def add(self, store_id: StoreId, operation: AuditedStoreOperation) -> None:
        """効力日と記録時点を保持したまま改訂を追記する。"""
        revision, audit = operation
        kind, payload = _encode(revision.data)
        self._connection.execute(
            insert(_revisions).values(
                store_id=store_id.value,
                kind=kind,
                valid_from=revision.valid_from,
                recorded_at=stored_time(revision.recorded_at),
                payload=payload,
                recorded_by=audit.recorded_by,
                evidence=audit.evidence,
            )
        )


def load_effective_operations(
    connection: Connection, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
) -> tuple[AuditedStoreOperation, ...]:
    """既存の読み取りトランザクションで店舗運用情報の有効な改訂を返す。"""
    revisions = _revisions.c
    candidates = select(
        _revisions,
        func.row_number()
        .over(
            partition_by=revisions.kind,
            order_by=(revisions.valid_from.desc(), revisions.recorded_at.desc()),
        )
        .label("rank"),
    ).where(revisions.store_id == store_id.value, revisions.valid_from <= as_of)
    if recorded_as_of is not None:
        candidates = candidates.where(revisions.recorded_at <= stored_time(recorded_as_of))
    ranked = candidates.subquery()
    rows = connection.execute(select(ranked).where(ranked.c.rank == 1)).mappings()
    return tuple(_to_operation(row) for row in rows)


class SqlAlchemyStoreOperationQueryGateway:
    """店舗運用情報を種別ごとに指定時点の一件へ絞る。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_effective(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedStoreOperation, ...] | None:
        """店舗が存在する指定時点について有効な改訂を復元する。"""
        events = store_events_table.c
        recorded_cutoff = stored_time(recorded_as_of) if recorded_as_of is not None else None
        registration = select(events.sequence).where(
            events.store_id == store_id.value,
            events.kind == StoreChangeKind.REGISTRATION.value,
            events.effective_date <= as_of,
        )
        if recorded_cutoff is not None:
            registration = registration.where(events.recorded_at <= recorded_cutoff)

        with self._engine.connect() as connection:
            if connection.execute(registration).scalar_one_or_none() is None:
                return None
            return load_effective_operations(
                connection, store_id, as_of=as_of, recorded_as_of=recorded_as_of
            )
