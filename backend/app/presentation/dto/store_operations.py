"""店舗運用情報 API のリクエスト・レスポンス型。"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from app.application.store.contracts import (
    DayExceptionKindValue,
    HolidayRotationData,
    OpeningDayExceptionData,
    OpeningIntervalData,
    OpeningStatusValue,
    PostingConfirmationData,
    PostingTopicValue,
    StoreContactData,
    StoreOperationView,
    StorePostingsData,
    StoreScheduleData,
    WeeklyOpeningHoursData,
)


class StoreOperationRequest[T](BaseModel):
    """指定項目の設定全体を新しい改訂として登録する。"""

    model_config = ConfigDict(extra="forbid")

    valid_from: date | None = Field(
        default=None, description="効力開始日。省略時は日本時間の当日。"
    )
    evidence: str | None = Field(default=None, max_length=500)
    data: T


class WeeklyOpeningHoursRequest(BaseModel):
    """曜日は ISO の月曜 1 から日曜 7 の整数で指定する。"""

    model_config = ConfigDict(extra="forbid")

    weekday: StrictInt = Field(ge=1, le=7)
    intervals: tuple[OpeningIntervalData, ...]


class StoreScheduleRequestData(BaseModel):
    """曜日別・日別の営業日時の入力値。"""

    model_config = ConfigDict(extra="forbid")

    weekly: tuple[WeeklyOpeningHoursRequest, ...]
    exceptions: tuple[OpeningDayExceptionData, ...] = ()
    rotations: tuple[HolidayRotationData, ...] = ()

    def to_input(self) -> StoreScheduleData:
        """検証済みの入力を公開契約へ変換する。"""
        return StoreScheduleData(
            weekly=tuple(WeeklyOpeningHoursData(day.weekday, day.intervals) for day in self.weekly),
            exceptions=self.exceptions,
            rotations=self.rotations,
        )


class StoreBasicOperationsRequest(BaseModel):
    """連絡先と営業日時を同じ効力日に保存する。"""

    model_config = ConfigDict(extra="forbid")

    valid_from: date | None = None
    contact: StoreContactData | None = None
    schedule: StoreScheduleRequestData | None = None
    evidence: str | None = Field(default=None, max_length=500)


class PostingConfirmationRequest(BaseModel):
    """確認フラグは JSON の真偽値で入力する。"""

    model_config = ConfigDict(extra="forbid")

    topic: PostingTopicValue
    premises_confirmed: StrictBool
    website_confirmed: StrictBool


class StorePostingsRequestData(BaseModel):
    """薬局内外掲示・自局サイト掲載の入力値。"""

    model_config = ConfigDict(extra="forbid")

    confirmations: tuple[PostingConfirmationRequest, ...]

    def to_input(self) -> StorePostingsData:
        """検証済みの入力を公開契約へ変換する。"""
        return StorePostingsData(
            tuple(
                PostingConfirmationData(item.topic, item.premises_confirmed, item.website_confirmed)
                for item in self.confirmations
            )
        )


class StoreOperationRevisionResponse(BaseModel):
    """登録された改訂の記録情報。"""

    model_config = ConfigDict(from_attributes=True)

    valid_from: date
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


class StoreOperationsResponse(BaseModel):
    """指定時点の店舗運用情報。項目ごとに未登録の場合は null を返す。"""

    model_config = ConfigDict(from_attributes=True)

    as_of: date
    contact: StoreOperationView[StoreContactData] | None
    schedule: StoreOperationView[StoreScheduleData] | None
    postings: StoreOperationView[StorePostingsData] | None


class StoreDayHoursResponse(BaseModel):
    """指定日の通常・例外適用後・輪番の各時間帯と、指定日時の判定。"""

    model_config = ConfigDict(from_attributes=True)

    on: date
    regular_intervals: tuple[OpeningIntervalData, ...]
    opening_intervals: tuple[OpeningIntervalData, ...]
    rotation_intervals: tuple[OpeningIntervalData, ...]
    exception_kind: DayExceptionKindValue | None
    status: OpeningStatusValue | None
