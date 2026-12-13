"""施設基準・同一グループ判定の公開入出力契約。"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

GroupAssessmentStatusLiteral = Literal["draft", "confirmed"]


@dataclass(frozen=True, slots=True)
class ConfirmGroupAssessmentInput:
    """同一グループ判定の確定入力。"""

    regime_version: str
    basis_date: date
    target_corporation_ids: tuple[str, ...]
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class GroupAssessmentItem:
    """同一グループ判定の公開読取結果。"""

    id: str
    regime_version: str
    basis_date: date
    target_corporation_ids: tuple[str, ...]
    member_corporation_ids: tuple[str, ...]
    status: GroupAssessmentStatusLiteral
    created_at: datetime
    confirmed_at: datetime | None = None
    confirmed_by: str | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListGroupAssessmentsQuery:
    """判定履歴の絞込条件。"""

    regime_version: str | None = None
    basis_date: date | None = None
    corporation_id: str | None = None


@dataclass(frozen=True, slots=True)
class FourPointSetView:
    """調剤実施日時点の4点セット。"""

    store_id: str
    as_of: date
    recorded_as_of: datetime | None
    opener_corporation_id: str
    opener_corporation_name: str
    managing_pharmacist_staff_id: str | None
    managing_pharmacist_name: str | None
    insurance_pharmacy_code: str | None
    confirmed_facility_standards: tuple[str, ...]


class GroupAssessmentCommandPort(Protocol):
    """同一グループ判定の確定を実行する。"""

    def confirm_assessment(
        self,
        data: ConfirmGroupAssessmentInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> GroupAssessmentItem: ...


class GroupAssessmentQueryPort(Protocol):
    """同一グループ判定の履歴と4点セットを参照する。"""

    def get_assessment(
        self, assessment_id: str, *, scope_type: str, tenant_id: str | None
    ) -> GroupAssessmentItem: ...

    def list_assessments(
        self,
        query: ListGroupAssessmentsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[GroupAssessmentItem, ...]: ...

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: datetime | None,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str,
    ) -> FourPointSetView: ...
