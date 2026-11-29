"""店舗コンテキストのドメイン公開モデル。"""

from app.domain.store.entities import PharmacyStore
from app.domain.store.exceptions import (
    InvalidStoreCorporationStatusError,
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    StoreCorporationNotFoundError,
    StoreNotFoundError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreName
from app.domain.store.repositories import StoreRepository
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreChangeEvent,
    StoreChangeKind,
    StoreCorporationChanged,
    StoreCorporationPeriod,
    StoreRegistered,
    StoreRenamed,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
)

__all__ = [
    "InvalidStoreCorporationStatusError",
    "InvalidStoreTransitionError",
    "InvalidStoreUpdateError",
    "PharmacyStore",
    "StoreBusinessStatus",
    "StoreBusinessStatusChanged",
    "StoreChangeEvent",
    "StoreChangeKind",
    "StoreCorporationChanged",
    "StoreCorporationPeriod",
    "StoreId",
    "StoreName",
    "StoreNotFoundError",
    "StoreCorporationNotFoundError",
    "StoreRegistered",
    "StoreRenamed",
    "StoreRepository",
    "StoreSnapshot",
    "StoreSystemInputStatus",
    "StoreSystemInputStatusChanged",
]
