"""法人コンテキストのドメイン層パッケージ。"""

from app.domain.corporate.entities import CorporateRelation, Corporation
from app.domain.corporate.exceptions import (
    CorporateRelationCycleError,
    CorporateRelationNotFoundError,
    CorporationNotFoundError,
    DuplicateCorporateNumberError,
    DuplicateCorporateRelationError,
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
    MultipleCorporateParentsError,
    SelfCorporateRelationError,
)
from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationEvidence,
    CorporationName,
    RepresentativeName,
)
from app.domain.corporate.repositories import CorporateRelationRepository, CorporationRepository
from app.domain.corporate.services import validate_corporate_relation
from app.domain.corporate.value_objects import (
    CorporateRelationRevision,
    CorporateRelationType,
    CorporationCategory,
    CorporationChangeKind,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
    status_change_kind_for,
)

__all__ = [
    "CorporateAddress",
    "CorporateNumber",
    "CorporateRelation",
    "CorporateRelationCycleError",
    "CorporateRelationId",
    "CorporateRelationNotFoundError",
    "CorporateRelationRepository",
    "CorporateRelationRevision",
    "CorporateRelationType",
    "Corporation",
    "CorporationCategory",
    "CorporationChangeKind",
    "CorporationEvidence",
    "CorporationId",
    "CorporationName",
    "CorporationNotFoundError",
    "CorporationRepository",
    "CorporationRevision",
    "CorporationSnapshot",
    "CorporationStatus",
    "CorporationUsageStatus",
    "DuplicateCorporateNumberError",
    "DuplicateCorporateRelationError",
    "EmptyCorporationUpdateError",
    "InvalidCorporationTransitionError",
    "InvalidCorporationUpdateError",
    "MultipleCorporateParentsError",
    "RepresentativeName",
    "SelfCorporateRelationError",
    "status_change_kind_for",
    "validate_corporate_relation",
]
