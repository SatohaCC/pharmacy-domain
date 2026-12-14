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


class StoreCorporationNotFoundError(DomainNotFoundError):
    """指定された所属法人が存在しない場合に送出する例外。"""

    def __init__(self, corporation_id: str) -> None:
        super().__init__(
            "指定された所属法人が見つかりません。",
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


class InvalidStoreCorporationStatusError(DomainValidationError):
    """所属法人の存続状態が操作要件を満たさない場合に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="INVALID_OPERATOR_CORPORATION_STATUS", details=details)


class StoreLocationNotFoundError(DomainNotFoundError):
    """指定された店舗の物理拠点が存在しない場合に送出する例外。"""

    def __init__(self, location_id: str) -> None:
        super().__init__(
            "指定された物理拠点が見つかりません。",
            code="STORE_LOCATION_NOT_FOUND",
            details={"location_id": location_id},
        )


class StoreBrandAssignmentNotFoundError(DomainNotFoundError):
    """指定された店舗の屋号割当が存在しない場合に送出する例外。"""

    def __init__(self, assignment_id: str) -> None:
        super().__init__(
            "指定された屋号割当が見つかりません。",
            code="STORE_BRAND_ASSIGNMENT_NOT_FOUND",
            details={"assignment_id": assignment_id},
        )


class OverlappingStoreLocationPeriodError(DomainConflictError):
    """同一店舗内で物理拠点の利用期間が重複する場合に送出する例外。"""

    def __init__(self) -> None:
        super().__init__(
            "物理拠点の利用期間が既存の拠点と重複しています。",
            code="OVERLAPPING_STORE_LOCATION_PERIOD",
        )


class PublicProgramDesignationNotFoundError(DomainNotFoundError):
    """指定された公費・労災・介護指定が存在しない場合に送出する例外。"""

    def __init__(self, designation_id: str) -> None:
        super().__init__(
            "指定された公費負担医療などの指定が見つかりません。",
            code="PUBLIC_PROGRAM_DESIGNATION_NOT_FOUND",
            details={"designation_id": designation_id},
        )


class OverlappingPublicProgramPeriodError(DomainConflictError):
    """同一店舗・同一制度内で指定の適用期間が重複する場合に送出する例外。"""

    def __init__(self) -> None:
        super().__init__(
            "同じ制度の指定の適用期間が既存の指定と重複しています。",
            code="OVERLAPPING_PUBLIC_PROGRAM_PERIOD",
        )


class PharmacyRecognitionNotFoundError(DomainNotFoundError):
    """指定された薬局認定が存在しない場合に送出する例外。"""

    def __init__(self, recognition_id: str) -> None:
        super().__init__(
            "指定された薬局認定が見つかりません。",
            code="PHARMACY_RECOGNITION_NOT_FOUND",
            details={"recognition_id": recognition_id},
        )


class OverlappingPharmacyRecognitionPeriodError(DomainConflictError):
    """同一店舗・同一認定区分内で確認済み認定の認定期間が重複する場合に送出する例外。"""

    def __init__(self) -> None:
        super().__init__(
            "同じ認定区分の確認済み薬局認定の認定期間が既存の認定と重複しています。",
            code="OVERLAPPING_PHARMACY_RECOGNITION_PERIOD",
        )


class InvalidPharmacyRecognitionTransitionError(DomainConflictError):
    """許可されていない薬局認定の状態遷移時に送出する例外。"""

    def __init__(self, message: str, *, details: ErrorDetails | None = None) -> None:
        super().__init__(message, code="INVALID_PHARMACY_RECOGNITION_TRANSITION", details=details)


class OverlappingStoreBrandPeriodError(DomainConflictError):
    """同一店舗内で屋号の適用期間が重複する場合に送出する例外。"""

    def __init__(self) -> None:
        super().__init__(
            "屋号の適用期間が既存の屋号と重複しています。",
            code="OVERLAPPING_STORE_BRAND_PERIOD",
        )
