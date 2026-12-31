"""NSIPS 取込台帳の公開識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class NsipsImportFileId(EntityId):
    """NSIPS 取込台帳レコード 1 件を一意に識別する ID。"""
