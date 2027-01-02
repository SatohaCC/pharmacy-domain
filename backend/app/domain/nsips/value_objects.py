"""NSIPS 取込台帳のドメイン値オブジェクト。"""

from enum import StrEnum


class NsipsOperation(StrEnum):
    """NSIPS ファイル名先頭 1 文字から判定される正規化済み操作種別。"""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class NsipsImportStatus(StrEnum):
    """NSIPS 取込台帳の処理状態。"""

    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"
