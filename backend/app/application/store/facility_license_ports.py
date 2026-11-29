"""店舗行政許可の参照・永続化ポート。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.foundation.audit import AuditMetadata
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import (
    FacilityLicense,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.repositories import StoreRepository

type AuditedFacilityLicense = tuple[FacilityLicense, AuditMetadata]


class FacilityLicenseRepository(Protocol):
    """行政許可の改訂履歴を保持する。"""

    def list_current(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedFacilityLicense, ...]: ...

    def append(self, license: FacilityLicense, audit: AuditMetadata) -> None: ...


class FacilityLicenseUnitOfWork(Protocol):
    """店舗ロックの下で許可の改訂を一括して確定する。"""

    @property
    def stores(self) -> StoreRepository: ...

    @property
    def licenses(self) -> FacilityLicenseRepository: ...

    def commit(self) -> None: ...

    def __enter__(self) -> FacilityLicenseUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class FacilityLicenseUnitOfWorkFactory(Protocol):
    """店舗行政許可の操作単位トランザクションを生成する。"""

    def __call__(self) -> FacilityLicenseUnitOfWork: ...


class FacilityLicenseQueryGateway(Protocol):
    """店舗と許可を同一の時点条件で照会する。"""

    def list_for_store(
        self,
        store_id: StoreId,
        *,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedFacilityLicense, ...] | None: ...
