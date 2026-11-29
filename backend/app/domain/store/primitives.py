"""店舗コンテキストの Domain Primitive。"""

from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString

_MAX_STORE_NAME_LENGTH = 120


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
