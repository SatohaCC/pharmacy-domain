"""法人アクセス管理コンテキストのドメイン例外定義。"""

from typing import ClassVar

from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainNotFoundError,
    DomainValidationError,
)


class DuplicateJobTitleNameError(DomainConflictError):
    """同一法人内で職種名が重複している場合の例外。"""

    default_code: ClassVar[str] = "DUPLICATE_JOB_TITLE_NAME"


class JobTitleNotFoundError(DomainNotFoundError):
    """対象の職種が見つからない場合の例外。"""

    default_code: ClassVar[str] = "JOB_TITLE_NOT_FOUND"


class InvalidPermissionTargetError(DomainValidationError):
    """操作と対象範囲・適用条件の組み合わせが不正な場合の例外。"""

    default_code: ClassVar[str] = "INVALID_PERMISSION_TARGET"


class InsufficientPermissionScopeError(DomainAuthorizationError):
    """権限付与・取消または管理対象範囲の権限が不足している場合の例外。"""

    default_code: ClassVar[str] = "INSUFFICIENT_PERMISSION_SCOPE"
