"""法人コンテキストの集約ルート（Aggregate Root）。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.corporate.exceptions import (
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
    SelfCorporateRelationError,
)
from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationKey,
    CorporationName,
    RepresentativeName,
    derive_corporation_key,
)
from app.domain.corporate.value_objects import (
    CorporateRelationType,
    CorporationCategory,
    CorporationChangeKind,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
    status_change_kind_for,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange


@dataclass(frozen=True, slots=True)
class Corporation:
    """現在投影から復元する法人。変更の条件と存続状態の遷移を管理する。"""

    id: CorporationId
    corporation_key: CorporationKey
    category: CorporationCategory
    name: CorporationName
    representative_name: RepresentativeName | None
    corporate_number: CorporateNumber | None
    address: CorporateAddress
    status: CorporationStatus
    usage_status: CorporationUsageStatus
    created_at: AwareDatetime
    updated_at: AwareDatetime

    def __post_init__(self) -> None:
        self._validate_corporate_number(self.corporate_number)
        if self.updated_at < self.created_at:
            raise DomainValidationError(
                "更新日時は作成日時以降の日時である必要があります。",
                details={"field": "updated_at"},
            )
        self._ensure_usage_status_allowed(self.usage_status)

    def _validate_corporate_number(self, corporate_number: CorporateNumber | None) -> None:
        if self.category == CorporationCategory.INDIVIDUAL and corporate_number is not None:
            raise DomainValidationError(
                "個人区分では法人番号を設定できません。",
                details={"field": "corporate_number"},
            )

    @classmethod
    def register(
        cls,
        *,
        id: CorporationId,
        category: CorporationCategory,
        name: CorporationName,
        address: CorporateAddress,
        recorded_at: AwareDatetime,
        corporation_key: CorporationKey | None = None,
        representative_name: RepresentativeName | None = None,
        corporate_number: CorporateNumber | None = None,
        usage_status: CorporationUsageStatus = CorporationUsageStatus.NOT_STARTED,
    ) -> Corporation:
        """新規法人（または個人開設者）集約を生成する。"""
        resolved_key = (
            corporation_key if corporation_key is not None else derive_corporation_key(id.value)
        )
        return cls(
            id=id,
            corporation_key=resolved_key,
            category=category,
            created_at=recorded_at,
            usage_status=usage_status,
            updated_at=recorded_at,
            name=name,
            representative_name=representative_name,
            corporate_number=corporate_number,
            address=address,
            status=CorporationStatus.ACTIVE,
        )

    def registration(self, period: EffectiveDateRange) -> CorporationRevision:
        """現在の初期値から登録記録を生成する。"""
        return CorporationRevision(
            name=self.name,
            representative_name=self.representative_name,
            corporate_number=self.corporate_number,
            address=self.address,
            status=self.status,
            usage_status=self.usage_status,
            period=period,
            recorded_at=self.created_at,
            kind=CorporationChangeKind.REGISTRATION,
        )

    def validate_registration(self, revision: CorporationRevision) -> None:
        """先頭の登録記録が法人の初期状態と一致することを確認する。"""
        if revision != self.registration(revision.period):
            raise DomainValidationError("先頭の登録記録は法人の初期状態と一致する必要があります。")

    def after_recording(self, revision: CorporationRevision) -> Corporation:
        """変更記録を反映した存続・利用状態と更新日時を返す。"""
        if revision.kind in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY):
            raise DomainValidationError("登録または移行記録は先頭以外の位置に含められません。")
        self._ensure_recorded_after_update(revision.recorded_at)
        self.validate_revision(revision)
        if revision.kind.is_status_change:
            self._ensure_status_transition_allowed(revision.status)
            return replace(
                self,
                status=revision.status,
                usage_status=revision.usage_status,
                updated_at=revision.recorded_at,
            )
        if revision.kind == CorporationChangeKind.USAGE_STATUS:
            self._ensure_usage_status_allowed(revision.usage_status)
            return replace(
                self,
                usage_status=revision.usage_status,
                updated_at=revision.recorded_at,
            )
        return replace(self, updated_at=revision.recorded_at)

    def validate_revision(self, revision: CorporationRevision) -> None:
        """法人の区分・識別子と改訂の操作種別に関する不変条件を検証する。"""
        self._validate_corporate_number(revision.corporate_number)
        if (
            revision.kind.is_status_change
            and status_change_kind_for(revision.status) != revision.kind
        ):
            raise InvalidCorporationTransitionError(
                "存続状態と履歴操作種別が一致しません。",
                details={"status": revision.status.value, "kind": revision.kind.value},
            )
        if revision.surviving_corporation_id == self.id:
            raise DomainValidationError(
                "同じ法人を合併先には指定できません。", code="SELF_CORPORATION_MERGER"
            )
        if (
            revision.surviving_corporation_id is not None
            and revision.kind != CorporationChangeKind.MERGER
        ):
            raise DomainValidationError(
                "存続法人は吸収合併による消滅時にのみ指定できます。",
                details={"field": "surviving_corporation_id"},
            )

    def ensure_profile_updatable(self) -> None:
        """現在の存続状態で通常の基本情報更新が可能かを検証する。"""
        if not self.status.allows_profile_update:
            raise InvalidCorporationUpdateError(
                "解散または合併消滅した法人の基本情報は変更できません。",
                details={"current_status": self.status.value},
            )

    def _validate_profile_mutation(
        self,
        *,
        corporate_number: CorporateNumber | None,
        clear_corporate_number: bool,
        recorded_at: AwareDatetime,
    ) -> None:
        if clear_corporate_number and corporate_number is not None:
            raise InvalidCorporationUpdateError(
                "法人番号の設定と解除を同時に指定できません。",
                details={"field": "corporate_number"},
            )
        if self.category == CorporationCategory.INDIVIDUAL and clear_corporate_number:
            raise InvalidCorporationUpdateError(
                "個人区分では法人番号を解除できません。",
                details={"field": "corporate_number"},
            )
        self._ensure_recorded_after_update(recorded_at)

    def _ensure_recorded_after_update(self, recorded_at: AwareDatetime) -> None:
        if recorded_at <= self.updated_at:
            raise DomainValidationError(
                "更新日時は現在の更新日時より後の日時である必要があります。",
                details={"field": "updated_at"},
            )

    def update_profile(
        self,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        baseline: CorporationSnapshot | None,
        name: CorporationName | None = None,
        representative_name: RepresentativeName | None = None,
        address: CorporateAddress | None = None,
        corporate_number: CorporateNumber | None = None,
        clear_corporate_number: bool = False,
        valid_to: date | None = None,
        update_valid_to: bool = False,
        use_current_usage_status: bool = False,
    ) -> CorporationRevision:
        """効力日時点の値から基本情報の変更記録を生成する。"""
        self.ensure_profile_updatable()
        if (
            name is None
            and representative_name is None
            and address is None
            and corporate_number is None
            and not clear_corporate_number
            and not update_valid_to
        ):
            raise EmptyCorporationUpdateError()
        self._validate_profile_mutation(
            corporate_number=corporate_number,
            clear_corporate_number=clear_corporate_number,
            recorded_at=recorded_at,
        )
        old = baseline
        if old is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")

        next_corporate_number = (
            None
            if clear_corporate_number
            else (corporate_number if corporate_number is not None else old.corporate_number)
        )
        self._validate_corporate_number(next_corporate_number)
        next_valid_to = valid_to if update_valid_to else old.period.valid_to
        next_period = EffectiveDateRange(effective_date, next_valid_to)
        rev_usage_status = self.usage_status if use_current_usage_status else old.usage_status

        return CorporationRevision(
            name=name if name is not None else old.name,
            representative_name=(
                representative_name if representative_name is not None else old.representative_name
            ),
            corporate_number=next_corporate_number,
            address=address if address is not None else old.address,
            status=old.status,
            usage_status=rev_usage_status,
            period=next_period,
            recorded_at=recorded_at,
            kind=CorporationChangeKind.PROFILE,
        )

    def correct_history(
        self,
        *,
        recorded_at: AwareDatetime,
        baseline: CorporationSnapshot | None,
        name: CorporationName | None = None,
        representative_name: RepresentativeName | None = None,
        address: CorporateAddress | None = None,
        corporate_number: CorporateNumber | None = None,
        clear_corporate_number: bool = False,
        valid_from: date | None = None,
        valid_to: date | None = None,
        update_valid_to: bool = False,
    ) -> CorporationRevision:
        """当時の存続状態を保って基本情報・期間の訂正記録を生成する。"""
        if (
            name is None
            and representative_name is None
            and address is None
            and corporate_number is None
            and not clear_corporate_number
            and valid_from is None
            and not update_valid_to
        ):
            raise EmptyCorporationUpdateError()
        self._validate_profile_mutation(
            corporate_number=corporate_number,
            clear_corporate_number=clear_corporate_number,
            recorded_at=recorded_at,
        )
        old = baseline
        if old is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")

        next_corporate_number = (
            None
            if clear_corporate_number
            else (corporate_number if corporate_number is not None else old.corporate_number)
        )
        next_valid_from = valid_from if valid_from is not None else old.period.valid_from
        self._validate_corporate_number(next_corporate_number)
        next_valid_to = valid_to if update_valid_to else old.period.valid_to
        next_period = EffectiveDateRange(next_valid_from, next_valid_to)

        return CorporationRevision(
            name=name if name is not None else old.name,
            representative_name=(
                representative_name if representative_name is not None else old.representative_name
            ),
            corporate_number=next_corporate_number,
            address=address if address is not None else old.address,
            status=old.status,
            usage_status=old.usage_status,
            period=next_period,
            recorded_at=recorded_at,
            kind=CorporationChangeKind.CORRECTION,
        )

    def change_status(
        self,
        next_status: CorporationStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        baseline: CorporationSnapshot | None,
        surviving_corporation_id: CorporationId | None = None,
    ) -> CorporationRevision:
        """効力日時点の値から存続状態の変更記録を生成する。"""
        self._ensure_status_transition_allowed(next_status)
        self._ensure_recorded_after_update(recorded_at)
        if baseline is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")
        kind = status_change_kind_for(next_status)
        if kind is None:
            raise InvalidCorporationTransitionError(
                "指定された存続状態への遷移は履歴に記録できません。",
                details={"target_status": next_status.value},
            )

        next_usage_status = (
            CorporationUsageStatus.SUSPENDED if next_status.suspends_usage else self.usage_status
        )
        revision = CorporationRevision(
            name=baseline.name,
            representative_name=baseline.representative_name,
            corporate_number=baseline.corporate_number,
            address=baseline.address,
            status=next_status,
            usage_status=next_usage_status,
            period=EffectiveDateRange(effective_date),
            recorded_at=recorded_at,
            kind=kind,
            surviving_corporation_id=surviving_corporation_id,
        )
        self.validate_revision(revision)
        return revision

    def _ensure_status_transition_allowed(self, next_status: CorporationStatus) -> None:
        if self.status == next_status:
            raise InvalidCorporationTransitionError(
                "指定された存続状態は現在と同じです。",
                details={
                    "current_status": self.status.value,
                    "target_status": next_status.value,
                },
            )
        if self.status.is_terminal:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": self.status.value,
                    "target_status": next_status.value,
                },
            )

    def change_usage_status(
        self,
        next_usage_status: CorporationUsageStatus,
        *,
        updated_at: AwareDatetime,
    ) -> Corporation:
        """システム利用状態を変更する。解散・合併消滅法人の利用開始・再開は不可。"""
        self._ensure_usage_status_allowed(next_usage_status)
        if updated_at < self.updated_at:
            raise DomainValidationError(
                "更新日時は現在の更新日時以降である必要があります。",
                details={"field": "updated_at"},
            )
        return replace(self, usage_status=next_usage_status, updated_at=updated_at)

    def record_usage_status_change(
        self,
        next_usage_status: CorporationUsageStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        baseline: CorporationSnapshot | None,
    ) -> CorporationRevision:
        """効力日時点の値からシステム利用状態の変更記録を生成する。"""
        self._ensure_usage_status_allowed(next_usage_status)
        self._ensure_recorded_after_update(recorded_at)
        if baseline is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")
        revision = CorporationRevision(
            name=baseline.name,
            representative_name=baseline.representative_name,
            corporate_number=baseline.corporate_number,
            address=baseline.address,
            status=baseline.status,
            usage_status=next_usage_status,
            period=EffectiveDateRange(effective_date, baseline.period.valid_to),
            recorded_at=recorded_at,
            kind=CorporationChangeKind.USAGE_STATUS,
        )
        self.validate_revision(revision)
        return revision

    def _ensure_usage_status_allowed(self, next_usage_status: CorporationUsageStatus) -> None:
        if (
            not self.status.allows_usage_activation
            and next_usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": next_usage_status.value,
                },
            )


@dataclass(frozen=True, slots=True)
class CorporateRelation:
    """法人間関係の両端・種別と記録時点の適用期間を保持する。"""

    id: CorporateRelationId
    source_corporation_id: CorporationId
    target_corporation_id: CorporationId
    relation_type: CorporateRelationType
    period: EffectiveDateRange
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.source_corporation_id == self.target_corporation_id:
            raise SelfCorporateRelationError()

    def correct(
        self, period: EffectiveDateRange, *, recorded_at: AwareDatetime
    ) -> CorporateRelation:
        """期間を訂正した関係を返す。"""
        if recorded_at.value.astimezone(UTC) <= self.recorded_at.value.astimezone(UTC):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        return replace(self, period=period, recorded_at=recorded_at)

    def end(self, *, end_date: date, recorded_at: AwareDatetime) -> CorporateRelation:
        """指定日で関係を終了する。"""
        return self.correct(self.period.close_at(end_date), recorded_at=recorded_at)
