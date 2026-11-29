"""店舗コンテキストのドメイン公開モデル。"""

from app.domain.store.entities import PharmacyStore
from app.domain.store.exceptions import (
    InvalidOperatorCorporationStatusError,
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreEvidence, StoreName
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
    "InvalidOperatorCorporationStatusError",
    "InvalidStoreTransitionError",
    "InvalidStoreUpdateError",
    "PharmacyStore",
    "StoreBusinessStatus",
    "StoreBusinessStatusChanged",
    "StoreChangeEvent",
    "StoreChangeKind",
    "StoreCorporationChanged",
    "StoreCorporationPeriod",
    "StoreEvidence",
    "StoreId",
    "StoreName",
    "StoreNotFoundError",
    "StoreOperatorCorporationNotFoundError",
    "StoreRegistered",
    "StoreRenamed",
    "StoreRepository",
    "StoreSnapshot",
    "StoreSystemInputStatus",
    "StoreSystemInputStatusChanged",
]
