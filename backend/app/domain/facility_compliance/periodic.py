"""定期行政報告と医療安全点検のドメインモデル。"""

from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum
from typing import Self

from app.domain.facility_compliance.exceptions import InvalidPeriodicReportError
from app.domain.facility_compliance.identifiers import (
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_MAX_TEXT_LENGTH = 512
_MAX_REF_LENGTH = 512


def _require_non_blank(
    value: str, *, label: str, field_name: str, max_length: int = _MAX_TEXT_LENGTH
) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidPeriodicReportError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > max_length:
        raise InvalidPeriodicReportError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_refs(refs: tuple[str, ...], *, label: str, field_name: str) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank(ref, label=label, field_name=field_name, max_length=_MAX_REF_LENGTH)
        for ref in refs
    )
    if len(set(normalized)) != len(normalized):
        raise InvalidPeriodicReportError(
            f"{label}は重複できません。",
            details={"field": field_name},
        )
    return normalized


def _validate_period(start: date, end: date, *, label: str, field_name: str) -> None:
    if end < start:
        raise InvalidPeriodicReportError(
            f"{label}の終了日は開始日以降を指定してください。",
            details={"field": field_name},
        )


class PeriodicReportKind(StrEnum):
    """定期行政報告の種別。"""

    G_MIS = "g_mis"
    NARCOTICS_ANNUAL = "narcotics_annual"
    JULY_PERIODIC = "july_periodic"


class PeriodicReportStatus(StrEnum):
    """定期行政報告の状態。preparing → submitted → accepted が基本遷移である。"""

    PREPARING = "preparing"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    RETURNED = "returned"


@dataclass(frozen=True, slots=True)
class PeriodicRegulatoryReport:
    """報告種別・対象期間・提出先ごとに提出控えと状態遷移を記録する定期行政報告。

    提出控えは提出時点で固定され、提出後は直接変更できない。
    差戻し後は新しい提出控えで再提出する。提出控えがない報告を受理済みにはしない。
    """

    id: PeriodicRegulatoryReportId
    kind: PeriodicReportKind
    status: PeriodicReportStatus
    store_id: StoreId
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str
    created_at: AwareDatetime
    submission_copy_refs: tuple[str, ...] = ()
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    _history: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        _validate_period(
            self.target_period_start,
            self.target_period_end,
            label="対象期間",
            field_name="target_period_end",
        )
        _require_non_blank(self.recipient, label="提出先", field_name="recipient")
        object.__setattr__(
            self,
            "submission_copy_refs",
            _validate_refs(
                tuple(self.submission_copy_refs),
                label="提出控え参照",
                field_name="submission_copy_refs",
            ),
        )
        if self.submission_deadline < self.target_period_start:
            raise InvalidPeriodicReportError(
                "提出期限は対象期間の開始日以降を指定してください。",
                details={"field": "submission_deadline"},
            )
        if self.status in (
            PeriodicReportStatus.SUBMITTED,
            PeriodicReportStatus.ACCEPTED,
            PeriodicReportStatus.RETURNED,
        ):
            if not self.submission_copy_refs:
                raise InvalidPeriodicReportError(
                    "提出後の報告には提出控えが必要です。",
                    details={"field": "submission_copy_refs"},
                )
            if self.submitted_at is None:
                raise InvalidPeriodicReportError(
                    "提出後の報告には提出日時が必要です。",
                    details={"field": "submitted_at"},
                )
        if self.status is PeriodicReportStatus.ACCEPTED and self.accepted_at is None:
            raise InvalidPeriodicReportError(
                "受理済みの報告には受理日時が必要です。",
                details={"field": "accepted_at"},
            )
        if self.status is PeriodicReportStatus.RETURNED and self.returned_at is None:
            raise InvalidPeriodicReportError(
                "差戻し済みの報告には差戻し日時が必要です。",
                details={"field": "returned_at"},
            )
        if self.status is PeriodicReportStatus.RETURNED and (
            self.return_reason is None or not self.return_reason.strip()
        ):
            raise InvalidPeriodicReportError(
                "差戻しには差戻し理由が必要です。",
                details={"field": "return_reason"},
            )

    @classmethod
    def draft(
        cls,
        *,
        id: PeriodicRegulatoryReportId,
        kind: PeriodicReportKind,
        store_id: StoreId,
        target_period_start: date,
        target_period_end: date,
        submission_deadline: date,
        recipient: str,
        created_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] = (),
    ) -> Self:
        """準備中の定期行政報告を生成する。提出前は受理済みとして扱わない。"""
        return cls(
            id=id,
            kind=kind,
            status=PeriodicReportStatus.PREPARING,
            store_id=store_id,
            target_period_start=target_period_start,
            target_period_end=target_period_end,
            submission_deadline=submission_deadline,
            recipient=recipient,
            created_at=created_at,
            submission_copy_refs=tuple(submission_copy_refs),
        )

    @property
    def history(self) -> tuple[str, ...]:
        """遷移履歴を返す（提出・受理・差戻し・再提出の記録）。"""
        return self._history

    def _require_status(self, allowed: tuple[PeriodicReportStatus, ...], *, action: str) -> None:
        if self.status not in allowed:
            raise InvalidPeriodicReportError(
                f"{action}は現在の状態 ({self.status.value}) では実行できません。",
                details={
                    "report_id": self.id.value,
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
        """準備中・差戻し中の報告を提出し、提出控えを固定する。"""
        self._require_status(
            (PeriodicReportStatus.PREPARING, PeriodicReportStatus.RETURNED),
            action="報告の提出",
        )
        if submitted_at.value < self.created_at.value:
            raise InvalidPeriodicReportError(
                "提出日時は作成日時以降を指定してください。",
                details={"field": "submitted_at"},
            )
        refs = (
            _validate_refs(
                tuple(submission_copy_refs),
                label="提出控え参照",
                field_name="submission_copy_refs",
            )
            if submission_copy_refs is not None
            else tuple(self.submission_copy_refs)
        )
        if not refs:
            raise InvalidPeriodicReportError(
                "報告の提出には提出控えを1件以上指定してください。",
                details={"field": "submission_copy_refs"},
            )
        is_resubmit = self.status is PeriodicReportStatus.RETURNED
        return replace(
            self,
            status=PeriodicReportStatus.SUBMITTED,
            submission_copy_refs=refs,
            submitted_at=submitted_at,
            accepted_at=None,
            returned_at=None,
            return_reason=None,
            _history=self._history + ("resubmitted" if is_resubmit else "submitted",),
        )

    def accept(self, *, accepted_at: AwareDatetime) -> Self:
        """提出済みの報告を提出先の受理済みとして確定する。"""
        self._require_status((PeriodicReportStatus.SUBMITTED,), action="報告の受理")
        assert self.submitted_at is not None  # noqa: S101 - __post_init__ が保証する
        if accepted_at.value < self.submitted_at.value:
            raise InvalidPeriodicReportError(
                "受理日時は提出日時以降を指定してください。",
                details={"field": "accepted_at"},
            )
        if not self.submission_copy_refs:
            raise InvalidPeriodicReportError(
                "提出控えがない報告を受理済みとして扱えません。",
                details={"field": "submission_copy_refs"},
            )
        return replace(
            self,
            status=PeriodicReportStatus.ACCEPTED,
            accepted_at=accepted_at,
            _history=self._history + ("accepted",),
        )

    def return_for_correction(self, *, returned_at: AwareDatetime, return_reason: str) -> Self:
        """提出済みの報告を差戻し、差戻し理由を記録する。再提出まで提出控えは固定される。"""
        self._require_status((PeriodicReportStatus.SUBMITTED,), action="報告の差戻し")
        assert self.submitted_at is not None  # noqa: S101 - __post_init__ が保証する
        if returned_at.value < self.submitted_at.value:
            raise InvalidPeriodicReportError(
                "差戻し日時は提出日時以降を指定してください。",
                details={"field": "returned_at"},
            )
        reason = _require_non_blank(return_reason, label="差戻し理由", field_name="return_reason")
        return replace(
            self,
            status=PeriodicReportStatus.RETURNED,
            returned_at=returned_at,
            return_reason=reason,
            _history=self._history + ("returned",),
        )

    def is_accepted(self) -> bool:
        """受理済みとして扱えるかを返す。提出控えがない報告は受理済みにしない。"""
        return self.status is PeriodicReportStatus.ACCEPTED and bool(self.submission_copy_refs)


class MedicalSafetyInspectionItemResult(StrEnum):
    """医療安全点検の項目ごとの点検結果。"""

    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspectionItem:
    """医療安全管理指針・手順書に対応する点検項目と結果。"""

    item_code: str
    item_name: str
    result: MedicalSafetyInspectionItemResult
    note: str | None = None

    def __post_init__(self) -> None:
        _require_non_blank(self.item_code, label="点検項目コード", field_name="item_code")
        _require_non_blank(self.item_name, label="点検項目名", field_name="item_name")
        if self.note is not None:
            _require_non_blank(self.note, label="点検メモ", field_name="note")


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspection:
    """店舗ごと・対象期間ごとの医療安全点検結果の固定記録。

    医療安全管理指針（``guideline_ref``）と手順書（``procedure_refs``）に対する
    点検項目の結果を記録し、後日の訂正で記録内容を暗黙に変更しない。
    """

    id: MedicalSafetyInspectionId
    store_id: StoreId
    target_period_start: date
    target_period_end: date
    inspected_at: AwareDatetime
    inspected_by: str
    guideline_ref: str
    items: tuple[MedicalSafetyInspectionItem, ...]
    procedure_refs: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _validate_period(
            self.target_period_start,
            self.target_period_end,
            label="対象期間",
            field_name="target_period_end",
        )
        _require_non_blank(self.inspected_by, label="点検者", field_name="inspected_by")
        _require_non_blank(self.guideline_ref, label="医療安全管理指針", field_name="guideline_ref")
        object.__setattr__(
            self,
            "procedure_refs",
            _validate_refs(
                tuple(self.procedure_refs),
                label="手順書参照",
                field_name="procedure_refs",
            ),
        )
        object.__setattr__(
            self,
            "findings",
            tuple(
                _require_non_blank(finding, label="所見", field_name="findings")
                for finding in self.findings
            ),
        )
        items = tuple(self.items)
        if not items:
            raise InvalidPeriodicReportError(
                "医療安全点検には点検項目を1件以上指定してください。",
                details={"field": "items"},
            )
        codes = [item.item_code for item in items]
        if len(set(codes)) != len(codes):
            raise InvalidPeriodicReportError(
                "点検項目コードは重複できません。",
                details={"field": "items"},
            )
        object.__setattr__(self, "items", items)

    def has_non_compliance(self) -> bool:
        """不適合の点検項目が1件以上あるかを返す。"""
        return any(
            item.result is MedicalSafetyInspectionItemResult.NON_COMPLIANT for item in self.items
        )

    def non_compliant_items(self) -> tuple[MedicalSafetyInspectionItem, ...]:
        """不適合の点検項目だけを返す。"""
        return tuple(
            item
            for item in self.items
            if item.result is MedicalSafetyInspectionItemResult.NON_COMPLIANT
        )
