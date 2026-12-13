"""端末クライアント証明書ドメインモデルの単体テスト。"""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.auth.entities import TerminalCertificate
from app.domain.auth.exceptions import TerminalCertificateRevokedError
from app.domain.auth.identifiers import TenantId, TerminalCertificateId, UserId
from app.domain.auth.primitives import (
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
)
from app.domain.auth.value_objects import TerminalCertificateStatus
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime

_FINGERPRINT_A = "a" * 64
_FINGERPRINT_B = "b" * 64
_NOW = AwareDatetime(datetime(2026, 6, 15, 0, 0, tzinfo=UTC))


def _make_certificate(**overrides: object) -> TerminalCertificate:
    params: dict[str, object] = {
        "certificate_id": TerminalCertificateId("cert-1"),
        "tenant_id": TenantId("corp-a"),
        "terminal_label": TerminalLabel("受付端末1"),
        "fingerprint": TerminalCertificateFingerprint(_FINGERPRINT_A),
        "serial": TerminalCertificateSerial("01:23:45"),
        "valid_from": AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC)),
        "valid_to": AwareDatetime(datetime(2027, 1, 1, tzinfo=UTC)),
        "issued_at": AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC)),
        "issued_by": UserId("admin-1"),
    }
    params.update(overrides)
    return TerminalCertificate.issue(**params)  # type: ignore[arg-type]


def test_issue_registers_certificate_as_active() -> None:
    certificate = _make_certificate(issuer="CN=Test CA", subject="CN=terminal-1")

    assert certificate.status == TerminalCertificateStatus.ACTIVE
    assert certificate.revoked_at is None
    assert certificate.revoked_by is None
    assert certificate.replaced_by_certificate_id is None
    assert certificate.is_usable_at(_NOW) is True


def test_issue_rejects_invalid_validity_range() -> None:
    with pytest.raises(DomainValidationError) as exc:
        _make_certificate(
            valid_from=AwareDatetime(datetime(2027, 1, 1, tzinfo=UTC)),
            valid_to=AwareDatetime(datetime(2027, 1, 1, tzinfo=UTC)),
        )
    assert exc.value.code == "INVALID_CERTIFICATE_VALIDITY"


def test_fingerprint_requires_lowercase_sha256_hex() -> None:
    assert TerminalCertificateFingerprint.parse("AB" + "c" * 62).value == "ab" + "c" * 62
    with pytest.raises(DomainValidationError) as exc:
        TerminalCertificateFingerprint.parse("z" * 64)
    assert exc.value.code == "INVALID_CERTIFICATE_FINGERPRINT"
    with pytest.raises(DomainValidationError):
        TerminalCertificateFingerprint("ABCDEF")


def test_terminal_label_and_serial_reject_control_chars() -> None:
    with pytest.raises(DomainValidationError) as label_exc:
        TerminalLabel("受付\n端末")
    assert label_exc.value.code == "INVALID_TERMINAL_LABEL"
    with pytest.raises(DomainValidationError) as serial_exc:
        TerminalCertificateSerial("00\x0711")
    assert serial_exc.value.code == "INVALID_CERTIFICATE_SERIAL"
    with pytest.raises(DomainValidationError):
        TerminalLabel("x" * 101)
    with pytest.raises(DomainValidationError):
        TerminalCertificateSerial("x" * 129)


def test_revoke_records_revocation_metadata() -> None:
    certificate = _make_certificate()
    revoked_at = AwareDatetime(datetime(2026, 6, 16, tzinfo=UTC))

    certificate.revoke(
        at=revoked_at,
        revoked_by=UserId("admin-2"),
        reason="端末紛失",
        replaced_by=TerminalCertificateId("cert-2"),
    )

    assert certificate.status == TerminalCertificateStatus.REVOKED
    assert certificate.revoked_at == revoked_at
    assert certificate.revoked_by == UserId("admin-2")
    assert certificate.revocation_reason == "端末紛失"
    assert certificate.replaced_by_certificate_id == TerminalCertificateId("cert-2")
    assert certificate.is_usable_at(_NOW) is False


def test_revoke_twice_is_rejected() -> None:
    certificate = _make_certificate()
    certificate.revoke(at=_NOW, revoked_by=UserId("admin-1"))

    with pytest.raises(TerminalCertificateRevokedError) as exc:
        certificate.revoke(at=_NOW, revoked_by=UserId("admin-1"))
    assert exc.value.code == "TERMINAL_CERTIFICATE_REVOKED"


def test_revoked_certificate_cannot_be_restored_with_inconsistent_state() -> None:
    with pytest.raises(DomainValidationError) as exc:
        TerminalCertificate(
            id=TerminalCertificateId("cert-9"),
            tenant_id=TenantId("corp-a"),
            terminal_label=TerminalLabel("受付端末9"),
            fingerprint=TerminalCertificateFingerprint(_FINGERPRINT_B),
            serial=TerminalCertificateSerial("99"),
            valid_from=AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC)),
            valid_to=AwareDatetime(datetime(2027, 1, 1, tzinfo=UTC)),
            status=TerminalCertificateStatus.REVOKED,
            issued_at=AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC)),
            revoked_at=None,
        )
    assert exc.value.code == "INVALID_CERTIFICATE_STATUS"


@given(
    status=st.sampled_from(TerminalCertificateStatus),
    start_offset_days=st.integers(min_value=0, max_value=100),
    span_days=st.integers(min_value=1, max_value=365),
    check_offset_days=st.integers(min_value=-10, max_value=400),
)
def test_is_usable_at_matches_status_and_half_open_validity(
    status: TerminalCertificateStatus,
    start_offset_days: int,
    span_days: int,
    check_offset_days: int,
) -> None:
    """利用可否は「有効状態かつ [valid_from, valid_to)」と常に一致すること。"""
    base = datetime(2026, 1, 1, tzinfo=UTC)
    valid_from = base + timedelta(days=start_offset_days)
    valid_to = valid_from + timedelta(days=span_days)
    checked_at = base + timedelta(days=check_offset_days)
    certificate = _make_certificate(
        valid_from=AwareDatetime(valid_from),
        valid_to=AwareDatetime(valid_to),
    )
    if status == TerminalCertificateStatus.REVOKED:
        certificate.revoke(at=AwareDatetime(valid_from), revoked_by=UserId("admin-1"))

    expected = status == TerminalCertificateStatus.ACTIVE and valid_from <= checked_at < valid_to
    assert certificate.is_usable_at(AwareDatetime(checked_at)) is expected
