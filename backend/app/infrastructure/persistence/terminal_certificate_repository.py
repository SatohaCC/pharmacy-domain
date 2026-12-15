"""SQLAlchemy を用いた TerminalCertificateRepository 実装。"""

from datetime import UTC

from sqlalchemy import Connection, insert, select, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import IntegrityError

from app.domain.auth.entities import TerminalCertificate
from app.domain.auth.exceptions import DuplicateTerminalCertificateFingerprintError
from app.domain.auth.identifiers import TenantId, TerminalCertificateId, UserId
from app.domain.auth.primitives import (
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
)
from app.domain.auth.value_objects import TerminalCertificateStatus
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.persistence.database import terminal_certificates_table


def _utc_iso(value: AwareDatetime) -> str:
    """日時を UTC のマイクロ秒精度 ISO 文字列へ正規化する。"""
    return value.value.astimezone(UTC).isoformat(timespec="microseconds")


def _is_fingerprint_unique_violation(exc: IntegrityError) -> bool:
    """フィンガープリント一意制約違反かどうかを判定する。"""
    orig = exc.orig
    if orig is not None:
        sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        diag = getattr(orig, "diag", None)
        constraint_name = getattr(diag, "constraint_name", None) if diag is not None else None
        if sqlstate == "23505":
            if constraint_name is not None:
                return "fingerprint" in str(constraint_name).lower()
            return "fingerprint" in str(orig).lower()
    message = str(orig) if orig is not None else str(exc)
    return "fingerprint" in message.lower() and "UNIQUE" in message.upper()


def row_to_terminal_certificate(row: RowMapping) -> TerminalCertificate:
    """DB 行を TerminalCertificate へ復元する。"""
    issued_by_raw = row["issued_by"]
    revoked_at_raw = row["revoked_at"]
    revoked_by_raw = row["revoked_by"]
    replaced_by_raw = row["replaced_by_certificate_id"]
    return TerminalCertificate(
        id=TerminalCertificateId(str(row["id"])),
        tenant_id=TenantId(str(row["tenant_id"])),
        terminal_label=TerminalLabel(str(row["terminal_label"])),
        fingerprint=TerminalCertificateFingerprint(str(row["fingerprint"])),
        serial=TerminalCertificateSerial(str(row["serial"])),
        issuer=row["issuer"],
        subject=row["subject"],
        valid_from=AwareDatetime.parse(str(row["valid_from"])),
        valid_to=AwareDatetime.parse(str(row["valid_to"])),
        status=TerminalCertificateStatus(str(row["status"])),
        issued_at=AwareDatetime.parse(str(row["issued_at"])),
        issued_by=UserId(str(issued_by_raw)) if issued_by_raw is not None else None,
        revoked_at=AwareDatetime.parse(str(revoked_at_raw)) if revoked_at_raw is not None else None,
        revoked_by=UserId(str(revoked_by_raw)) if revoked_by_raw is not None else None,
        revocation_reason=row["revocation_reason"],
        replaced_by_certificate_id=(
            TerminalCertificateId(str(replaced_by_raw)) if replaced_by_raw is not None else None
        ),
        notes=row["notes"],
    )


class SqlAlchemyTerminalCertificateRepository:
    """SQLAlchemy Core による端末証明書永続化リポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_by_id(self, certificate_id: TerminalCertificateId) -> TerminalCertificate | None:
        """ID で端末証明書を取得する。"""
        stmt = select(terminal_certificates_table).where(
            terminal_certificates_table.c.id == certificate_id.value
        )
        row = self._connection.execute(stmt).mappings().first()
        return row_to_terminal_certificate(row) if row is not None else None

    def get_by_fingerprint(
        self, fingerprint: TerminalCertificateFingerprint
    ) -> TerminalCertificate | None:
        """フィンガープリントで端末証明書を取得する。"""
        stmt = select(terminal_certificates_table).where(
            terminal_certificates_table.c.fingerprint == fingerprint.value
        )
        row = self._connection.execute(stmt).mappings().first()
        return row_to_terminal_certificate(row) if row is not None else None

    def list_for_tenant(self, tenant_id: TenantId) -> tuple[TerminalCertificate, ...]:
        """指定法人テナントの端末証明書一覧を発行日時の降順で返す。"""
        stmt = (
            select(terminal_certificates_table)
            .where(terminal_certificates_table.c.tenant_id == tenant_id.value)
            .order_by(terminal_certificates_table.c.issued_at.desc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(row_to_terminal_certificate(row) for row in rows)

    def add(self, certificate: TerminalCertificate) -> None:
        """新しい端末証明書を INSERT する。"""
        stmt = insert(terminal_certificates_table).values(
            id=certificate.id.value,
            tenant_id=certificate.tenant_id.value,
            terminal_label=certificate.terminal_label.value,
            fingerprint=certificate.fingerprint.value,
            serial=certificate.serial.value,
            issuer=certificate.issuer,
            subject=certificate.subject,
            valid_from=_utc_iso(certificate.valid_from),
            valid_to=_utc_iso(certificate.valid_to),
            status=certificate.status.value,
            issued_at=_utc_iso(certificate.issued_at),
            issued_by=certificate.issued_by.value if certificate.issued_by else None,
            revoked_at=_utc_iso(certificate.revoked_at) if certificate.revoked_at else None,
            revoked_by=certificate.revoked_by.value if certificate.revoked_by else None,
            revocation_reason=certificate.revocation_reason,
            replaced_by_certificate_id=(
                certificate.replaced_by_certificate_id.value
                if certificate.replaced_by_certificate_id
                else None
            ),
            notes=certificate.notes,
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            if not _is_fingerprint_unique_violation(exc):
                raise
            raise DuplicateTerminalCertificateFingerprintError(
                "このフィンガープリントの証明書は既に登録されています。",
                code="DUPLICATE_CERTIFICATE_FINGERPRINT",
            ) from exc

    def save(self, certificate: TerminalCertificate) -> None:
        """端末証明書の失効状態の更新を反映する。"""
        stmt = (
            update(terminal_certificates_table)
            .where(terminal_certificates_table.c.id == certificate.id.value)
            .values(
                status=certificate.status.value,
                revoked_at=_utc_iso(certificate.revoked_at) if certificate.revoked_at else None,
                revoked_by=certificate.revoked_by.value if certificate.revoked_by else None,
                revocation_reason=certificate.revocation_reason,
                replaced_by_certificate_id=(
                    certificate.replaced_by_certificate_id.value
                    if certificate.replaced_by_certificate_id
                    else None
                ),
            )
        )
        self._connection.execute(stmt)
