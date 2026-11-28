"""店舗コンテキストのドメイン例外。"""

from collections.abc import Mapping

from app.domain.foundation.exceptions import (
    DomainConflictError,
    DomainNotFoundError,
    DomainValidationError,
)

type ErrorDetails = Mapping[str, str | int | float | bool | None]


class StoreNotFoundError(DomainNotFoundError):
    """指定された店舗が存在しない場合に送出する例外。"""

    def __init__(self, store_id: str) -> None:
        super().__init__(
            "指定された店舗が見つかりません。",
            code="STORE_NOT_FOUND",
            details={"store_id": store_id},
        )


class StoreOperatorCorporationNotFoundError(DomainNotFoundError):
    """指定された開設者法人が存在しない場合に送出する例外。"""

    def __init__(self, corporation_id: str) -> None:
        super().__init__(
            "指定された開設者法人が見つかりません。",
            code="OPERATOR_CORPORATION_NOT_FOUND",
            details={"corporation_id": corporation_id},
        )


class InvalidStoreTransitionError(DomainValidationError):
    """許可されていない営業状態またはシステム入力状態への遷移時に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="INVALID_STORE_TRANSITION", details=details)


class InvalidStoreUpdateError(DomainValidationError):
    """店舗の基本情報更新が業務規則に反する場合に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="INVALID_STORE_UPDATE", details=details)


class InvalidOperatorCorporationStatusError(DomainValidationError):
    """開設者法人の存続状態が操作要件を満たさない場合に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="INVALID_OPERATOR_CORPORATION_STATUS", details=details)


class OverlappingStoreOperatorError(DomainConflictError):
    """同一店舗の開設者関係期間が重複する場合に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="OVERLAPPING_STORE_OPERATOR", details=details)
