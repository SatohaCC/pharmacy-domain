"""施設基準・届出コンテキストのドメイン例外。"""

from typing import ClassVar

from app.domain.foundation.exceptions import (
    DomainError,
    DomainNotFoundError,
    DomainValidationError,
    ErrorDetails,
)


class FacilityComplianceError(DomainError):
    """施設基準・届出コンテキストのドメイン例外の基底クラス。"""

    default_code: ClassVar[str] = "FACILITY_COMPLIANCE_ERROR"


class GroupAssessmentNotFoundError(FacilityComplianceError, DomainNotFoundError):
    """指定された同一グループ判定が存在しないことを表す例外。"""

    default_code: ClassVar[str] = "GROUP_ASSESSMENT_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__(
            "指定された同一グループ判定が見つかりません。",
            code=self.default_code,
            details={"resource": "group_assessment"},
        )


class InvalidFacilityStandardError(FacilityComplianceError, DomainValidationError):
    """施設基準の要件版・評価・届出の内容が不正であることを表す例外。"""

    default_code: ClassVar[str] = "INVALID_FACILITY_STANDARD"

    def __init__(
        self,
        message: str = "施設基準の内容が不正です。",
        *,
        details: ErrorDetails | None = None,
    ) -> None:
        super().__init__(message, code=self.default_code, details=details)


class InvalidPeriodicReportError(FacilityComplianceError, DomainValidationError):
    """定期行政報告・医療安全点検の内容が不正であることを表す例外。"""

    default_code: ClassVar[str] = "INVALID_PERIODIC_REPORT"

    def __init__(
        self,
        message: str = "定期行政報告の内容が不正です。",
        *,
        details: ErrorDetails | None = None,
    ) -> None:
        super().__init__(message, code=self.default_code, details=details)


class InvalidGroupAssessmentError(FacilityComplianceError, DomainValidationError):
    """同一グループ判定の内容が不正であることを表す例外。"""

    default_code: ClassVar[str] = "INVALID_GROUP_ASSESSMENT"

    def __init__(
        self,
        message: str = "同一グループ判定の内容が不正です。",
        *,
        details: ErrorDetails | None = None,
    ) -> None:
        super().__init__(message, code=self.default_code, details=details)
