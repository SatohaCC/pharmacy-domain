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
from app.domain.store.history import StoreHistory, StoreHistoryRecord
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
    StoreChangeKind,
    StoreOperatorAssignmentRevision,
    StoreSystemInputStatus,
)

__all__ = [
    "InvalidOperatorCorporationStatusError",
    "InvalidStoreTransitionError",
    "InvalidStoreUpdateError",
    "OperatorCorporationId",
    "OverlappingStoreOperatorError",
    "PharmacyStore",
    "StoreBusinessStatus",
    "StoreChangeKind",
    "StoreEvidence",
    "StoreHistory",
    "StoreHistoryRecord",
    "StoreId",
    "StoreName",
    "StoreNotFoundError",
    "StoreOperatorAssignment",
    "StoreOperatorAssignmentId",
    "StoreOperatorAssignmentRepository",
    "StoreOperatorAssignmentRevision",
    "StoreOperatorCorporationNotFoundError",
    "StoreRepository",
    "StoreSystemInputStatus",
    "plan_operator_transfer",
    "validate_operator_assignment",
]
