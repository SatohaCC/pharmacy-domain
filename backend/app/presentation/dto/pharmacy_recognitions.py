"""薬局認定 API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

KIND_PATTERN = (
    "^(regional_partnership|specialized_medical_partnership|health_promotion_support|other)$"
)
STATUS_PATTERN = "^(application_pending|confirmed|revoked)$"


class RegisterPharmacyRecognitionRequest(BaseModel):
    """薬局認定の新規登録。既定は申請中（application_pending）であり認定として有効に扱わない。"""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern=KIND_PATTERN)
    authority: str = Field(min_length=1, max_length=200, description="認定機関")
    valid_from: date
    valid_to: date | None = Field(default=None, description="認定期間終了日。この日を含まない。")
    status: str = Field(default="application_pending", pattern=STATUS_PATTERN)
    predecessor_id: str | None = Field(default=None, min_length=1)
    evidence: str | None = Field(
        default=None,
        max_length=500,
        description="根拠メモ。認定確認済みでの登録には必須である。",
    )


class UpdatePharmacyRecognitionRequest(BaseModel):
    """薬局認定の改訂。認定区分は変更しない。"""

    model_config = ConfigDict(extra="forbid")

    authority: str = Field(min_length=1, max_length=200, description="認定機関")
    valid_from: date
    valid_to: date | None = Field(default=None, description="認定期間終了日。この日を含まない。")
    status: str = Field(pattern=STATUS_PATTERN)
    evidence: str | None = Field(
        default=None,
        max_length=500,
        description="根拠メモ。認定確認済みへの改訂には必須であり、省略時は直前の根拠を引き継ぐ。",
    )


class ConfirmPharmacyRecognitionRequest(BaseModel):
    """更新申請中の薬局認定を認定確認済みへ確定する。省略した項目は申請時の値を保持する。"""

    model_config = ConfigDict(extra="forbid")

    authority: str | None = Field(default=None, min_length=1, max_length=200)
    valid_from: date | None = None
    valid_to: date | None = Field(
        default=None,
        description="認定期間終了日。この日を含まない。明示的な null で無期限に変更できる。",
    )
    evidence: str | None = Field(
        default=None,
        max_length=500,
        description="根拠メモ。認定確認済みには必須であり、省略時は申請時の根拠を引き継ぐ。",
    )


class PharmacyRecognitionResponse(BaseModel):
    """薬局認定の詳細。申請中と認定確認済みを status で区別する。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    store_id: str
    corporation_id: str
    kind: str
    authority: str
    valid_from: date
    valid_to: date | None = None
    status: str
    predecessor_id: str | None = None
    recorded_at: AwareDatetime
    evidence: str | None = None
    recorded_by: str | None = None


class PharmacyRecognitionListResponse(BaseModel):
    """薬局認定の一覧。"""

    items: list[PharmacyRecognitionResponse]
    total: int
