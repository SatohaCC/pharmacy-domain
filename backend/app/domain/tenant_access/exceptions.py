"""法人アクセス管理コンテキストのドメイン例外定義。"""

from typing import ClassVar

from app.domain.foundation.exceptions import (
    DomainConflictError,
    DomainValidationError,
)


class DuplicateJobTitleNameError(DomainConflictError):
    """同一法人内で職種名が重複している場合の例外。"""

    default_code: ClassVar[str] = "DUPLICATE_JOB_TITLE_NAME"


class InvalidPermissionTargetError(DomainValidationError):
    """操作と対象範囲・適用条件の組み合わせが不正な場合の例外。"""

    default_code: ClassVar[str] = "INVALID_PERMISSION_TARGET"


class DuplicateDelegatedSupportSessionError(DomainConflictError):
    """同一の保守代行者に未完了の保守代行セッションが既にある場合の例外。"""

    default_code: ClassVar[str] = "DELEGATED_SUPPORT_SESSION_CONFLICT"
