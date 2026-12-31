"""NSIPS 取込台帳のドメイン値オブジェクト。"""

from enum import StrEnum


class NsipsOperation(StrEnum):
    """NSIPS ファイル名先頭 1 文字（A/U/D/B）から判定される操作種別。"""

    REGISTER = "register"
    UPDATE = "update"
    DELETE = "delete"
    BULK = "bulk"


class NsipsImportStatus(StrEnum):
    """NSIPS 取込台帳の処理状態。"""

    RECEIVED = "received"
    APPLIED = "applied"
    FAILED = "failed"
