"""開発・検証用の架空 NSIPS JSON を受付取込データへ変換する。"""

import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.application.foundation.errors import ApplicationValidationError
from app.application.medication_history.reception import ImportedReception

_Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^\S+$")]
_Timestamp = Annotated[
    str,
    StringConstraints(
        pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(\.[0-9]{1,6})?(Z|[+-](0[0-9]|1[0-9]|2[0-3]):[0-5][0-9])$",
    ),
]


class _DemoReception(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    format: Literal["pharmacy-demo-nsips/v1"]
    receiptId: _Identifier
    patientId: _Identifier | None = None
    receivedAt: _Timestamp


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate fields")
    return fields


class DemoNsipsParser:
    def parse(self, payload: str) -> ImportedReception:
        try:
            raw = json.loads(payload, object_pairs_hook=_unique_fields)
        except ValueError, OverflowError, RecursionError:
            raise ApplicationValidationError(
                "架空のNSIPS受付データの形式が正しくありません。"
            ) from None
        # patientId は省略可だが、明示的な null 指定は形式不正として拒否する。
        if isinstance(raw, dict) and "patientId" in raw and raw["patientId"] is None:
            raise ApplicationValidationError("架空のNSIPS受付データの形式が正しくありません。")
        try:
            document = _DemoReception.model_validate(raw)
            received_at = datetime.fromisoformat(document.receivedAt).astimezone(UTC)
        except ValueError, OverflowError, RecursionError:
            raise ApplicationValidationError(
                "架空のNSIPS受付データの形式が正しくありません。"
            ) from None
        if any(
            ord(char) < 32 or 127 <= ord(char) <= 159 or 0xD800 <= ord(char) <= 0xDFFF
            for char in document.receiptId + (document.patientId or "")
        ):
            raise ApplicationValidationError(
                "架空のNSIPS受付の識別子に無効な文字が含まれています。"
            )
        return ImportedReception(document.receiptId, document.patientId, received_at)
