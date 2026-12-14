"""薬剤師の入退職・異動に伴う行政届出のドメインモデル。"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.exceptions import InvalidPharmacistRegulatoryNoticeError
from app.domain.staff.identifiers import (
    PharmacistRegulatoryNoticeId,
    StaffId,
)
from app.domain.store.identifiers import StoreId

_MAX_TEXT_LENGTH = 512
_MAX_REF_LENGTH = 512


def _require_non_blank(
    value: str, *, label: str, field_name: str, max_length: int = _MAX_TEXT_LENGTH
) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > max_length:
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_refs(refs: tuple[str, ...]) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank(
            ref, label="提出控え参照", field_name="submission_copy_refs", max_length=_MAX_REF_LENGTH
        )
        for ref in refs
    )
    if len(set(normalized)) != len(normalized):
        raise InvalidPharmacistRegulatoryNoticeError(
            "提出控え参照は重複できません。",
            details={"field": "submission_copy_refs"},
        )
    return normalized


def _validate_date(value: date, *, field_name: str, label: str) -> None:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は日付で指定してください。",
            details={"field": field_name},
        )


class PharmacistMovementKind(StrEnum):
    """薬剤師の異動の種別。"""

    HIRE = "hire"
    RESIGNATION = "resignation"
    TRANSFER = "transfer"
    MANAGING_PHARMACIST_CHANGE = "managing_pharmacist_change"


class PharmacistNoticeRecipientKind(StrEnum):
    """届出の提出先の種別。"""

    REGIONAL_BUREAU = "regional_bureau"
    HEALTH_CENTER = "health_center"
    PUBLIC_ASSISTANCE = "public_assistance"
    INDEPENDENCE_SUPPORT = "independence_support"
    OTHER = "other"


class PharmacistNoticeStatus(StrEnum):
    """届出の状態。preparing → submitted → accepted が基本遷移である。"""

    PREPARING = "preparing"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    RETURNED = "returned"


@dataclass(frozen=True, slots=True)
class PharmacistRegulatoryNotice:
    """一つの薬剤師異動に対し提出先ごとに提出・受理を追跡する行政届出。

    提出控えは提出時点で固定され、提出後は直接変更できない。
    差戻し後は新しい提出控えで再提出する。提出控えがない届出を受理済みにはしない。
    """

    id: PharmacistRegulatoryNoticeId
    staff_id: StaffId
    store_id: StoreId
    movement_kind: PharmacistMovementKind
    recipient_kind: PharmacistNoticeRecipientKind
    recipient: str
    effective_date: date
    submission_deadline: date
    status: PharmacistNoticeStatus
    created_at: AwareDatetime
    submission_copy_refs: tuple[str, ...] = ()
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    _history: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        _validate_date(self.effective_date, field_name="effective_date", label="異動発生日")
        _validate_date(self.submission_deadline, field_name="submission_deadline", label="提出期限")
        _require_non_blank(self.recipient, label="提出先", field_name="recipient")
        object.__setattr__(
            self, "submission_copy_refs", _validate_refs(tuple(self.submission_copy_refs))
        )
        if self.submission_deadline < self.effective_date:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出期限は異動発生日以降を指定してください。",
                details={"field": "submission_deadline"},
            )
        if self.status in (
            PharmacistNoticeStatus.SUBMITTED,
            PharmacistNoticeStatus.ACCEPTED,
            PharmacistNoticeStatus.RETURNED,
        ):
            if not self.submission_copy_refs:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "提出後の届出には提出控えが必要です。",
                    details={"field": "submission_copy_refs"},
                )
            if self.submitted_at is None:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "提出後の届出には提出日時が必要です。",
                    details={"field": "submitted_at"},
                )
        if self.status is PharmacistNoticeStatus.ACCEPTED and self.accepted_at is None:
            raise InvalidPharmacistRegulatoryNoticeError(
                "受理済みの届出には受理日時が必要です。",
                details={"field": "accepted_at"},
            )
        if self.status is PharmacistNoticeStatus.RETURNED:
            if self.returned_at is None:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "差戻し済みの届出には差戻し日時が必要です。",
                    details={"field": "returned_at"},
                )
            if self.return_reason is None or not self.return_reason.strip():
                raise InvalidPharmacistRegulatoryNoticeError(
                    "差戻しには差戻し理由が必要です。",
                    details={"field": "return_reason"},
                )

    @classmethod
    def draft(
        cls,
        *,
        id: PharmacistRegulatoryNoticeId,
        staff_id: StaffId,
        store_id: StoreId,
        movement_kind: PharmacistMovementKind,
        recipient_kind: PharmacistNoticeRecipientKind,
        recipient: str,
        effective_date: date,
        submission_deadline: date,
        created_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] = (),
    ) -> Self:
        """準備中の届出を生成する。提出前は受理済みとして扱わない。"""
        return cls(
            id=id,
            staff_id=staff_id,
            store_id=store_id,
            movement_kind=movement_kind,
            recipient_kind=recipient_kind,
            recipient=recipient,
            effective_date=effective_date,
            submission_deadline=submission_deadline,
            status=PharmacistNoticeStatus.PREPARING,
            created_at=created_at,
            submission_copy_refs=tuple(submission_copy_refs),
        )

    @property
    def history(self) -> tuple[str, ...]:
        """遷移履歴を返す（提出・受理・差戻し・再提出の記録）。"""
        return self._history

    @property
    def movement_key(self) -> tuple[str, str, str]:
        """同一異動を束ねるキー（対象者・異動種別・発生日）を返す。"""
        return (self.staff_id.value, self.movement_kind.value, self.effective_date.isoformat())

    def _require_status(self, allowed: tuple[PharmacistNoticeStatus, ...], *, action: str) -> None:
        if self.status not in allowed:
            raise InvalidPharmacistRegulatoryNoticeError(
                f"{action}は現在の状態 ({self.status.value}) では実行できません。",
                details={
                    "notice_id": self.id.value,
                    "status": self.status.value,
                    "action": action,
                },
            )

    def submit(
        self,
        *,
        submitted_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] | None = None,
    ) -> Self:
        """準備中・差戻し中の届出を提出し、提出控えを固定する。"""
        self._require_status(
            (PharmacistNoticeStatus.PREPARING, PharmacistNoticeStatus.RETURNED),
            action="届出の提出",
        )
        if submitted_at.value < self.created_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出日時は作成日時以降を指定してください。",
                details={"field": "submitted_at"},
            )
        refs = (
            _validate_refs(tuple(submission_copy_refs))
            if submission_copy_refs is not None
            else tuple(self.submission_copy_refs)
        )
        if not refs:
            raise InvalidPharmacistRegulatoryNoticeError(
                "届出の提出には提出控えを1件以上指定してください。",
                details={"field": "submission_copy_refs"},
            )
        is_resubmit = self.status is PharmacistNoticeStatus.RETURNED
        return replace(
            self,
            status=PharmacistNoticeStatus.SUBMITTED,
            submission_copy_refs=refs,
            submitted_at=submitted_at,
            accepted_at=None,
            returned_at=None,
            return_reason=None,
            _history=self._history + ("resubmitted" if is_resubmit else "submitted",),
        )

    def accept(self, *, accepted_at: AwareDatetime) -> Self:
        """提出済みの届出を提出先の受理済みとして確定する。"""
        self._require_status((PharmacistNoticeStatus.SUBMITTED,), action="届出の受理")
        assert self.submitted_at is not None  # noqa: S101 - __post_init__ が保証する
        if accepted_at.value < self.submitted_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "受理日時は提出日時以降を指定してください。",
                details={"field": "accepted_at"},
            )
        if not self.submission_copy_refs:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出控えがない届出を受理済みとして扱えません。",
                details={"field": "submission_copy_refs"},
            )
        return replace(
            self,
            status=PharmacistNoticeStatus.ACCEPTED,
            accepted_at=accepted_at,
            _history=self._history + ("accepted",),
        )

    def return_for_correction(self, *, returned_at: AwareDatetime, return_reason: str) -> Self:
        """提出済みの届出を差戻し、差戻し理由を記録する。再提出まで提出控えは固定される。"""
        self._require_status((PharmacistNoticeStatus.SUBMITTED,), action="届出の差戻し")
        assert self.submitted_at is not None  # noqa: S101 - __post_init__ が保証する
        if returned_at.value < self.submitted_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "差戻し日時は提出日時以降を指定してください。",
                details={"field": "returned_at"},
            )
        reason = _require_non_blank(return_reason, label="差戻し理由", field_name="return_reason")
        return replace(
            self,
            status=PharmacistNoticeStatus.RETURNED,
            returned_at=returned_at,
            return_reason=reason,
            _history=self._history + ("returned",),
        )

    def is_accepted(self) -> bool:
        """受理済みとして扱えるかを返す。提出控えがない届出は受理済みにしない。"""
        return self.status is PharmacistNoticeStatus.ACCEPTED and bool(self.submission_copy_refs)
