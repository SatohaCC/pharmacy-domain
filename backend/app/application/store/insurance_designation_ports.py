"""保険薬局指定の更新、履歴、店舗スナップショットの外部ポート。"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.store.facility_license_ports import AuditedFacilityLicense
from app.application.store.ports import StoreUnitOfWork
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreLocation
from app.domain.store.identifiers import InsuranceDesignationId, StoreId
from app.domain.store.insurance_designations import InsuranceDesignation
from app.domain.store.operations import StoreSchedule
from app.domain.store.value_objects import StoreSnapshot

type AuditedDesignation = tuple[InsuranceDesignation, AuditMetadata]


class InsuranceDesignationRepository(Protocol):
    """指定の世代と確認・適用改訂を扱う。"""

    def get(self, designation_id: InsuranceDesignationId) -> AuditedDesignation | None: ...

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedDesignation, ...]: ...

    def append(self, item: InsuranceDesignation, audit: AuditMetadata) -> None: ...


class InsuranceDesignationUnitOfWork(StoreUnitOfWork, Protocol):
    """保険薬局指定と開設者の照会を同一トランザクション内で行う。"""

    @property
    def designations(self) -> InsuranceDesignationRepository: ...

    def __enter__(self) -> InsuranceDesignationUnitOfWork: ...


class InsuranceDesignationUnitOfWorkFactory(Protocol):
    """操作ごとの保険薬局指定 Unit of Work を生成する。"""

    def __call__(self) -> InsuranceDesignationUnitOfWork: ...


@dataclass(frozen=True, slots=True)
class StoreOperationalSnapshotData:
    """同じ読み取り時点で集めた店舗スナップショット用のデータ。"""

    store: StoreSnapshot
    location: AuditedAggregate[StoreLocation] | None
    schedule: StoreSchedule | None
    licenses: tuple[AuditedFacilityLicense, ...]
    designations: tuple[AuditedDesignation, ...]


class InsuranceDesignationQueryGateway(Protocol):
    """指定一覧と基準日スナップショットを取得する。"""

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedDesignation, ...] | None: ...

    def get_snapshot(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> StoreOperationalSnapshotData | None: ...
