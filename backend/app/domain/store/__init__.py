"""店舗コンテキストのドメイン公開モデル。"""

from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.exceptions import (
    InvalidOperatorCorporationStatusError,
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    OverlappingStoreOperatorError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.identifiers import (
    OperatorCorporationId,
    StoreId,
    StoreOperatorAssignmentId,
)
from app.domain.store.primitives import StoreEvidence, StoreName
from app.domain.store.repositories import (
    StoreOperatorAssignmentRepository,
    StoreRepository,
)
from app.domain.store.services import plan_operator_transfer, validate_operator_assignment
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreChangeEvent,
    StoreChangeKind,
    StoreOperatorAssignmentRevision,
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
    "OperatorCorporationId",
    "OverlappingStoreOperatorError",
    "PharmacyStore",
    "StoreBusinessStatus",
    "StoreBusinessStatusChanged",
    "StoreChangeEvent",
    "StoreChangeKind",
    "StoreEvidence",
    "StoreId",
    "StoreName",
    "StoreNotFoundError",
    "StoreOperatorAssignment",
    "StoreOperatorAssignmentId",
    "StoreOperatorAssignmentRepository",
    "StoreOperatorAssignmentRevision",
    "StoreOperatorCorporationNotFoundError",
    "StoreRegistered",
    "StoreRenamed",
    "StoreRepository",
    "StoreSnapshot",
    "StoreSystemInputStatus",
    "StoreSystemInputStatusChanged",
    "plan_operator_transfer",
    "validate_operator_assignment",
]
