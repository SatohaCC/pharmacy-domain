"""永続化トランザクション内の監査メタデータ共有コンテキスト。"""

from dataclasses import dataclass, field

from app.application.foundation.audit import AuditMetadata


@dataclass(slots=True)
class AuditContext:
    """UnitOfWork と配下リポジトリ間で操作ごとの監査メタデータを共有する。"""

    current: AuditMetadata = field(default_factory=AuditMetadata)
