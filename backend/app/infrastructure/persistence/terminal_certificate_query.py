"""SQLAlchemy を用いた端末証明書参照系 QueryPort 実装。"""

from collections.abc import Sequence

from sqlalchemy import Engine, select

from app.domain.auth.entities import TerminalCertificate
from app.infrastructure.persistence.database import terminal_certificates_table
from app.infrastructure.persistence.terminal_certificate_repository import (
    row_to_terminal_certificate,
)


class SqlAlchemyTerminalCertificateReadGateway:
    """TerminalCertificateReadGateway の SQLAlchemy 実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_id(self, certificate_id: str) -> TerminalCertificate | None:
        """ID で端末証明書を取得する。"""
        stmt = select(terminal_certificates_table).where(
            terminal_certificates_table.c.id == certificate_id
        )
        with self._engine.connect() as connection:
            row = connection.execute(stmt).mappings().first()
            return row_to_terminal_certificate(row) if row is not None else None

    def list_for_tenant(self, tenant_id: str) -> Sequence[TerminalCertificate]:
        """指定法人テナントの端末証明書一覧を発行日時の降順で取得する。"""
        stmt = (
            select(terminal_certificates_table)
            .where(terminal_certificates_table.c.tenant_id == tenant_id)
            .order_by(terminal_certificates_table.c.issued_at.desc())
        )
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
            return tuple(row_to_terminal_certificate(row) for row in rows)
