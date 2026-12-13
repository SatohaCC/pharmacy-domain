"""施設基準・届出コンテキストの Domain Primitive。"""

import re
from dataclasses import dataclass
from typing import Self

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString

_MAX_REGIME_VERSION_LENGTH = 64
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


def _require_str(value: object, *, label: str, field: str) -> str:
    if not isinstance(value, str):
        raise DomainValidationError(
            f"{label}は文字列である必要があります。",
            details={"field": field},
        )
    return value


@dataclass(frozen=True, slots=True)
class ReimbursementRegimeVersion(NonEmptyString):
    """報酬制度版を表す Domain Primitive。"""

    def validate(self) -> None:
        _require_str(
            self.value,
            label="制度版",
            field="reimbursement_regime_version",
        )
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "制度版に制御文字は使用できません。",
                details={"field": "reimbursement_regime_version"},
            )
        if len(self.value) > _MAX_REGIME_VERSION_LENGTH:
            raise DomainValidationError(
                f"制度版は {_MAX_REGIME_VERSION_LENGTH} 文字以内で指定してください。",
                details={"field": "reimbursement_regime_version"},
            )

    @classmethod
    def parse(cls, raw: str) -> Self:
        """外部入力文字列の前後空白を除去して制度版を生成する。"""
        return cls(
            _require_str(
                raw,
                label="制度版",
                field="reimbursement_regime_version",
            ).strip()
        )
