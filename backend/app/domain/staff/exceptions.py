"""スタッフコンテキストのドメイン例外。"""

from typing import ClassVar

from app.domain.foundation.exceptions import DomainError, DomainValidationError, ErrorDetails


class StaffDomainError(DomainError):
    """スタッフコンテキストのドメイン例外の基底クラス。"""

    default_code: ClassVar[str] = "STAFF_DOMAIN_ERROR"


class InvalidPharmacistRegulatoryNoticeError(StaffDomainError, DomainValidationError):
    """薬剤師異動届出の内容が不正であることを表す例外。"""

    default_code: ClassVar[str] = "INVALID_PHARMACIST_REGULATORY_NOTICE"

    def __init__(
        self,
        message: str = "薬剤師異動届出の内容が不正です。",
        *,
        details: ErrorDetails | None = None,
    ) -> None:
        super().__init__(message, code=self.default_code, details=details)
