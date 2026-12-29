"""アプリケーション層・永続化層で扱う監査メタデータ（根拠メモ・記録者）。"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.application.foundation.errors import ApplicationValidationError
from app.domain.foundation.primitives import AwareDatetime

_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
_MULTILINE_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class AuditMetadata:
    """操作・イベントに付随する監査メタデータ。"""

    evidence: str | None = None
    recorded_by: str | None = None


EMPTY_AUDIT = AuditMetadata()


@dataclass(frozen=True, slots=True)
class AuditedAggregate[T]:
    """集約と、各履歴記録時刻（UTC）に対応する監査メタデータの組。"""

    aggregate: T
    audit_by_recorded_at: Mapping[datetime, AuditMetadata] = field(default_factory=dict)

    def audit_for(self, recorded_at: AwareDatetime) -> AuditMetadata:
        """記録日時に対応する監査メタデータを返す。未記録時は空のメタデータを返す。"""
        return self.audit_by_recorded_at.get(
            recorded_at.value.astimezone(UTC),
            AuditMetadata(),
        )


def normalize_evidence(
    raw: str | None,
    *,
    required: bool = False,
    max_length: int = 1000,
    allow_multiline: bool = True,
) -> str | None:
    """根拠メモを正規化・検証する。"""
    if raw is None:
        if required:
            raise ApplicationValidationError(
                "根拠を指定してください。",
                details={"field": "evidence"},
            )
        return None
    if not isinstance(raw, str):
        raise ApplicationValidationError(
            "根拠メモは文字列である必要があります。",
            details={"field": "evidence"},
        )
    normalized = raw.strip()
    if not normalized:
        raise ApplicationValidationError(
            "根拠メモを入力してください。",
            details={"field": "evidence"},
        )
    pattern = _MULTILINE_CONTROL_CHAR_PATTERN if allow_multiline else _CONTROL_CHAR_PATTERN
    if pattern.search(normalized):
        raise ApplicationValidationError(
            "根拠メモに制御文字は使用できません。",
            details={"field": "evidence"},
        )
    if len(normalized) > max_length:
        raise ApplicationValidationError(
            f"根拠メモは {max_length} 文字以内で指定してください。",
            details={"field": "evidence", "max_length": max_length},
        )
    return normalized


def next_recorded_at(clock_time: AwareDatetime, previous: AwareDatetime) -> AwareDatetime:
    """直前の記録日時より必ず後になる記録日時（UTC）を返す。"""
    prev_utc = previous.value.astimezone(UTC)
    actual_utc = clock_time.value.astimezone(UTC)
    return AwareDatetime(
        actual_utc if actual_utc > prev_utc else prev_utc + timedelta(microseconds=1)
    )
