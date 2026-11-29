"""監査メタデータ（AuditMetadata / AuditedAggregate / normalize_evidence）の単体テスト。"""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any, cast

import pytest

from app.application.foundation.audit import (
    AuditedAggregate,
    AuditMetadata,
    normalize_evidence,
)
from app.application.foundation.errors import ApplicationValidationError
from app.domain.foundation.primitives import AwareDatetime


def test_normalize_evidence_validates_and_trims_input() -> None:
    assert normalize_evidence(None) is None
    assert normalize_evidence("  契約書を確認\n別紙参照  ") == "契約書を確認\n別紙参照"
    assert normalize_evidence("あ" * 1000) == "あ" * 1000
    assert normalize_evidence("あ" * 500, max_length=500) == "あ" * 500

    with pytest.raises(ApplicationValidationError, match="根拠を指定") as req_exc:
        normalize_evidence(None, required=True)
    assert req_exc.value.details == {"field": "evidence"}

    with pytest.raises(ApplicationValidationError, match="根拠メモを入力") as empty_exc:
        normalize_evidence("   ")
    assert empty_exc.value.details == {"field": "evidence"}

    with pytest.raises(ApplicationValidationError, match="文字列") as type_exc:
        normalize_evidence(cast(Any, 123))
    assert type_exc.value.details == {"field": "evidence"}

    with pytest.raises(ApplicationValidationError, match="制御文字") as ctrl_exc:
        normalize_evidence("契約書\x00確認")
    assert ctrl_exc.value.details == {"field": "evidence"}

    with pytest.raises(ApplicationValidationError, match="制御文字") as single_line_exc:
        normalize_evidence("契約書\n確認", allow_multiline=False)
    assert single_line_exc.value.details == {"field": "evidence"}

    with pytest.raises(ApplicationValidationError, match="1000 文字以内") as len_exc:
        normalize_evidence("あ" * 1001)
    assert len_exc.value.details == {"field": "evidence", "max_length": 1000}


def test_audited_aggregate_resolves_audit_by_utc_recorded_at() -> None:
    jst = timezone(timedelta(hours=9))
    utc_time = datetime(2026, 11, 29, 1, 0, tzinfo=UTC)
    jst_time = utc_time.astimezone(jst)
    expected = AuditMetadata(evidence="登記確認", recorded_by="user-1")

    audited = AuditedAggregate(
        aggregate="dummy",
        audit_by_recorded_at={utc_time: expected},
    )

    assert audited.audit_for(AwareDatetime(jst_time)) == expected
    assert audited.audit_for(AwareDatetime(utc_time + timedelta(seconds=1))) == AuditMetadata()
