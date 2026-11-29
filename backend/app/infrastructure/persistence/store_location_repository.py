"""SQLAlchemy を用いた StoreLocationRepository 実装。"""

from datetime import UTC, datetime

from sqlalchemy import Connection, RowMapping, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditMetadata
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import StoreLocation
from app.domain.store.identifiers import StoreId, StoreLocationId
from app.domain.store.primitives import StoreAddress, StoreBuildingSection
from app.domain.store.value_objects import (
    GeoCoordinates,
    StoreLocationCompliance,
    StoreLocationRevision,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    store_location_revisions_table,
    store_locations_table,
)


def stored_time(value: AwareDatetime) -> str:
    """AwareDatetime を UTC マイクロ秒精度 ISO 文字列へ変換する。"""
    return value.value.astimezone(UTC).isoformat(timespec="microseconds")


def parse_iso_utc(raw: str) -> AwareDatetime:
    """ISO 文字列から UTC AwareDatetime を復元する。"""
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return AwareDatetime(parsed.replace(tzinfo=UTC))
    return AwareDatetime(parsed)


def row_to_store_location(row: RowMapping, *, id_column: str = "id") -> StoreLocation:
    """DB 行から StoreLocation を復元する。"""
    raw_section = row["section"]
    raw_lat = row["latitude"]
    raw_lon = row["longitude"]
    return StoreLocation(
        id=StoreLocationId(str(row[id_column])),
        store_id=StoreId(str(row["store_id"])),
        address=StoreAddress(str(row["address"])),
        section=StoreBuildingSection(str(raw_section)) if raw_section is not None else None,
        coordinates=GeoCoordinates.from_optional(
            float(raw_lat) if raw_lat is not None else None,
            float(raw_lon) if raw_lon is not None else None,
        ),
        compliance=StoreLocationCompliance(
            has_privacy_counter=bool(row["has_privacy_counter"]),
            is_smoke_free_premises=bool(row["is_smoke_free_premises"]),
            is_independent_from_medical_institution=bool(
                row["is_independent_from_medical_institution"]
            ),
        ),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        recorded_at=parse_iso_utc(str(row["recorded_at"])),
    )


def row_to_location_revision(row: RowMapping) -> tuple[StoreLocationRevision, AuditMetadata]:
    """改訂行から StoreLocationRevision と AuditMetadata を復元する。"""
    raw_section = row["section"]
    raw_lat = row["latitude"]
    raw_lon = row["longitude"]
    raw_evidence = row["evidence"]
    raw_recorded_by = row["recorded_by"]
    revision = StoreLocationRevision(
        address=StoreAddress(str(row["address"])),
        section=StoreBuildingSection(str(raw_section)) if raw_section is not None else None,
        coordinates=GeoCoordinates.from_optional(
            float(raw_lat) if raw_lat is not None else None,
            float(raw_lon) if raw_lon is not None else None,
        ),
        compliance=StoreLocationCompliance(
            has_privacy_counter=bool(row["has_privacy_counter"]),
            is_smoke_free_premises=bool(row["is_smoke_free_premises"]),
            is_independent_from_medical_institution=bool(
                row["is_independent_from_medical_institution"]
            ),
        ),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        recorded_at=parse_iso_utc(str(row["recorded_at"])),
    )
    audit = AuditMetadata(
        evidence=str(raw_evidence) if raw_evidence is not None else None,
        recorded_by=str(raw_recorded_by) if raw_recorded_by is not None else None,
    )
    return revision, audit


class SqlAlchemyStoreLocationRepository:
    """単一トランザクション上で物理拠点の現在投影と改訂履歴を保存する。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def _insert_revision(self, location: StoreLocation) -> None:
        audit = self._audit_context.current
        self._connection.execute(
            insert(store_location_revisions_table).values(
                location_id=location.id.value,
                recorded_at=stored_time(location.recorded_at),
                address=location.address.value,
                section=location.section.value if location.section is not None else None,
                latitude=(
                    location.coordinates.latitude.value
                    if location.coordinates is not None
                    else None
                ),
                longitude=(
                    location.coordinates.longitude.value
                    if location.coordinates is not None
                    else None
                ),
                has_privacy_counter=location.compliance.has_privacy_counter,
                is_smoke_free_premises=location.compliance.is_smoke_free_premises,
                is_independent_from_medical_institution=(
                    location.compliance.is_independent_from_medical_institution
                ),
                valid_from=location.period.valid_from,
                valid_to=location.period.valid_to,
                evidence=audit.evidence,
                recorded_by=audit.recorded_by,
            )
        )

    def add(self, location: StoreLocation) -> None:
        """物理拠点の現在投影と初回改訂を保存する。"""
        try:
            self._connection.execute(
                insert(store_locations_table).values(
                    id=location.id.value,
                    store_id=location.store_id.value,
                    address=location.address.value,
                    section=location.section.value if location.section is not None else None,
                    latitude=(
                        location.coordinates.latitude.value
                        if location.coordinates is not None
                        else None
                    ),
                    longitude=(
                        location.coordinates.longitude.value
                        if location.coordinates is not None
                        else None
                    ),
                    has_privacy_counter=location.compliance.has_privacy_counter,
                    is_smoke_free_premises=location.compliance.is_smoke_free_premises,
                    is_independent_from_medical_institution=(
                        location.compliance.is_independent_from_medical_institution
                    ),
                    valid_from=location.period.valid_from,
                    valid_to=location.period.valid_to,
                    recorded_at=stored_time(location.recorded_at),
                )
            )
            self._insert_revision(location)
        except IntegrityError as exc:
            raise DomainConflictError(
                "物理拠点の登録が競合しました。",
                code="STORE_LOCATION_CONFLICT",
            ) from exc

    def get(self, store_id: StoreId, location_id: StoreLocationId) -> StoreLocation | None:
        """現在投影から物理拠点を取得する。"""
        stmt = select(store_locations_table).where(
            store_locations_table.c.id == location_id.value,
            store_locations_table.c.store_id == store_id.value,
        )
        row = self._connection.execute(stmt).mappings().first()
        return row_to_store_location(row) if row is not None else None

    def list_by_store(self, store_id: StoreId) -> tuple[StoreLocation, ...]:
        """店舗に紐づく全物理拠点の現在投影を取得する。"""
        stmt = (
            select(store_locations_table)
            .where(store_locations_table.c.store_id == store_id.value)
            .order_by(
                store_locations_table.c.valid_from.asc(),
                store_locations_table.c.recorded_at.asc(),
                store_locations_table.c.id.asc(),
            )
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(row_to_store_location(row) for row in rows)

    def save(self, location: StoreLocation) -> None:
        """現在投影を更新し、改訂履歴を 1 行追記する。"""
        try:
            self._connection.execute(
                update(store_locations_table)
                .where(
                    store_locations_table.c.id == location.id.value,
                    store_locations_table.c.store_id == location.store_id.value,
                )
                .values(
                    address=location.address.value,
                    section=location.section.value if location.section is not None else None,
                    latitude=(
                        location.coordinates.latitude.value
                        if location.coordinates is not None
                        else None
                    ),
                    longitude=(
                        location.coordinates.longitude.value
                        if location.coordinates is not None
                        else None
                    ),
                    has_privacy_counter=location.compliance.has_privacy_counter,
                    is_smoke_free_premises=location.compliance.is_smoke_free_premises,
                    is_independent_from_medical_institution=(
                        location.compliance.is_independent_from_medical_institution
                    ),
                    valid_from=location.period.valid_from,
                    valid_to=location.period.valid_to,
                    recorded_at=stored_time(location.recorded_at),
                )
            )
            self._insert_revision(location)
        except IntegrityError as exc:
            raise DomainConflictError(
                "物理拠点の更新が競合しました。",
                code="STORE_LOCATION_CONFLICT",
            ) from exc
