"""店舗コンテキストの Domain Primitive。"""

from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString

_MAX_STORE_NAME_LENGTH = 120
_MAX_STORE_EVIDENCE_LENGTH = 500


def _reject_control_characters(value: str, *, field: str, label: str) -> None:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise DomainValidationError(
            f"{label}に制御文字は使用できません。",
            details={"field": field},
        )


@dataclass(frozen=True, slots=True)
class StoreName(NonEmptyString):
    """店舗名を表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _reject_control_characters(self.value, field="name", label="店舗名")
        if len(self.value) > _MAX_STORE_NAME_LENGTH:
            raise DomainValidationError(
                f"店舗名は {_MAX_STORE_NAME_LENGTH} 文字以内で指定してください。",
                details={"field": "name", "max_length": _MAX_STORE_NAME_LENGTH},
            )


@dataclass(frozen=True, slots=True)
class StoreEvidence(NonEmptyString):
    """店舗状態変更や開設者切替の根拠メモを表す不変 Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        _reject_control_characters(self.value, field="evidence", label="根拠メモ")
        if len(self.value) > _MAX_STORE_EVIDENCE_LENGTH:
            raise DomainValidationError(
                f"根拠メモは {_MAX_STORE_EVIDENCE_LENGTH} 文字以内で指定してください。",
                details={"field": "evidence", "max_length": _MAX_STORE_EVIDENCE_LENGTH},
            )
