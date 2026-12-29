"""テナントアクセスのドメインプリミティブ。"""

import re
from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString

_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class JobTitleName(NonEmptyString):
    """法人内の職種名（1〜60 文字・制御文字禁止）。"""

    def validate(self) -> None:
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "職種名に制御文字を含めることはできません。",
                code="INVALID_JOB_TITLE_NAME",
            )
        if len(self.value) > 60:
            raise DomainValidationError(
                "職種名は 60 文字以内で入力してください。",
                code="INVALID_JOB_TITLE_NAME",
            )
