"""法人コンテキストの集約ルート（Aggregate Root）。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from types import MappingProxyType

from app.domain.auth.identifiers import UserId
from app.domain.corporate.exceptions import (
    DuplicateSuccessionCopyError,
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
    InvalidRetentionExportTransitionError,
    InvalidStoreMasterApplicationTransitionError,
    InvalidSuccessionTransitionError,
    SelfCorporateRelationError,
)
from app.domain.corporate.identifiers import (
    CorporateRelationId,
    CorporationId,
    DataSuccessionId,
    ReimbursementMasterRolloutId,
    RetentionExportId,
    StoreMasterApplicationId,
)
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationKey,
    CorporationName,
    MasterFailureReason,
    MasterRegion,
    MasterVersion,
    RepresentativeName,
    RetentionExportIdempotencyKey,
    SuccessionIdempotencyKey,
    _validate_bounded_text,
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
    ReimbursementMasterKind,
    RetentionExportManifest,
    RetentionExportStatus,
    RetentionRecordType,
    RetentionScope,
    StoreIdContinuity,
    StoreMasterApplicationStatus,
    SuccessionKind,
    SuccessionScope,
    SuccessionStatus,
    default_manifest_builders,
    status_change_kind_for,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.identifiers import StoreId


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


# 以下は `reimbursement_master.py` からの逐語移設である。
_MAX_SOURCE_REFERENCE_LENGTH = 500


@dataclass(frozen=True, slots=True)
class ReimbursementMasterRollout:
    """算定用マスタ配信版。種別・対象地域・適用日・バージョンで固定する配信単位。"""

    id: ReimbursementMasterRolloutId
    kind: ReimbursementMasterKind
    version: MasterVersion
    region: MasterRegion
    effective_date: date
    recorded_at: AwareDatetime
    source_reference: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ReimbursementMasterKind):
            raise DomainValidationError(
                "算定用マスタの種別を指定してください。", details={"field": "kind"}
            )
        if not isinstance(self.effective_date, date) or isinstance(self.effective_date, datetime):
            raise DomainValidationError(
                "適用日は日付で指定してください。", details={"field": "effective_date"}
            )
        if self.source_reference is not None:
            value = self.source_reference.strip()
            if not value:
                raise DomainValidationError(
                    "配信元資料は空白のみにできません。",
                    details={"field": "source_reference"},
                )
            _validate_bounded_text(
                value,
                max_length=_MAX_SOURCE_REFERENCE_LENGTH,
                field_name="source_reference",
                label="配信元資料",
            )
            object.__setattr__(self, "source_reference", value)

    def is_effective_on(self, as_of: date) -> bool:
        """対象日が適用日以降かを返す。適用日前は「適用予定」として保持する。"""
        return as_of >= self.effective_date

    def has_same_version_key_as(self, other: ReimbursementMasterRollout) -> bool:
        """種別・対象地域・バージョン識別子が同じ配信版かを返す。"""
        return (
            self.kind is other.kind
            and self.region.value == other.region.value
            and self.version.value == other.version.value
        )


def _ensure_recorded_not_before(previous: AwareDatetime, current: AwareDatetime) -> None:
    """記録日時が直前の記録より前にならないことを検証する。"""
    if current.value.astimezone(UTC) < previous.value.astimezone(UTC):
        raise DomainValidationError(
            "記録日時は直前の記録より前にできません。",
            details={"field": "recorded_at"},
        )


@dataclass(frozen=True, slots=True)
class StoreMasterApplication:
    """配信版と店舗の組ごとの店舗別適用記録。

    適用予定（pending）から適用済み（applied）または配信失敗（failed）へ進み、
    配信失敗だけを再配信（pending）へ戻せる。失敗時は失敗理由が必須で、
    適用済みは失敗理由を持たない。
    """

    id: StoreMasterApplicationId
    rollout_id: ReimbursementMasterRolloutId
    store_id: StoreId
    corporation_id: CorporationId
    status: StoreMasterApplicationStatus
    recorded_at: AwareDatetime
    failure_reason: MasterFailureReason | None = None
    applied_at: AwareDatetime | None = None

    @classmethod
    def create_pending(
        cls,
        *,
        id: StoreMasterApplicationId,
        rollout_id: ReimbursementMasterRolloutId,
        store_id: StoreId,
        corporation_id: CorporationId,
        recorded_at: AwareDatetime,
    ) -> StoreMasterApplication:
        """適用予定の店舗別適用記録を作成する。"""
        return cls(
            id=id,
            rollout_id=rollout_id,
            store_id=store_id,
            corporation_id=corporation_id,
            status=StoreMasterApplicationStatus.PENDING,
            recorded_at=recorded_at,
        )

    def __post_init__(self) -> None:
        if self.status is StoreMasterApplicationStatus.FAILED:
            if self.failure_reason is None:
                raise DomainValidationError(
                    "配信失敗には失敗理由が必要です。",
                    details={"field": "failure_reason"},
                )
            if self.applied_at is not None:
                raise DomainValidationError(
                    "配信失敗の適用記録に適用日時は設定できません。",
                    details={"field": "applied_at"},
                )
        elif self.status is StoreMasterApplicationStatus.APPLIED:
            if self.applied_at is None:
                raise DomainValidationError(
                    "適用済みには適用日時が必要です。",
                    details={"field": "applied_at"},
                )
            if self.applied_at.value.astimezone(UTC) > self.recorded_at.value.astimezone(UTC):
                raise DomainValidationError(
                    "適用日時は記録日時より未来にできません。",
                    details={"field": "applied_at"},
                )
            if self.failure_reason is not None:
                raise DomainValidationError(
                    "適用済みの適用記録に失敗理由は設定できません。",
                    details={"field": "failure_reason"},
                )
        elif self.status is StoreMasterApplicationStatus.PENDING:
            if self.failure_reason is not None or self.applied_at is not None:
                raise DomainValidationError(
                    "適用予定の適用記録に失敗理由・適用日時は設定できません。",
                    details={"field": "status"},
                )
        else:
            raise DomainValidationError(
                "未知の店舗別適用状態です。", details={"status": str(self.status)}
            )

    def mark_applied(
        self, *, applied_at: AwareDatetime, recorded_at: AwareDatetime
    ) -> StoreMasterApplication:
        """適用予定の記録を適用済みへ進める。配信失敗からの直接適用は再配信を経る。"""
        if self.status is not StoreMasterApplicationStatus.PENDING:
            raise InvalidStoreMasterApplicationTransitionError(
                "適用済みにできるのは適用予定の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.APPLIED,
            applied_at=applied_at,
            failure_reason=None,
            recorded_at=recorded_at,
        )

    def mark_failed(
        self, *, failure_reason: MasterFailureReason, recorded_at: AwareDatetime
    ) -> StoreMasterApplication:
        """適用予定の記録を配信失敗へ進める。失敗理由は必須である。"""
        if self.status is not StoreMasterApplicationStatus.PENDING:
            raise InvalidStoreMasterApplicationTransitionError(
                "配信失敗にできるのは適用予定の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.FAILED,
            failure_reason=failure_reason,
            applied_at=None,
            recorded_at=recorded_at,
        )

    def retry(self, *, recorded_at: AwareDatetime) -> StoreMasterApplication:
        """配信失敗の記録だけを再配信として適用予定へ戻す。失敗理由は消える。"""
        if self.status is not StoreMasterApplicationStatus.FAILED:
            raise InvalidStoreMasterApplicationTransitionError(
                "再配信できるのは配信失敗の店舗別適用記録のみです。",
                details={"current_status": self.status.value},
            )
        _ensure_recorded_not_before(self.recorded_at, recorded_at)
        return replace(
            self,
            status=StoreMasterApplicationStatus.PENDING,
            failure_reason=None,
            applied_at=None,
            recorded_at=recorded_at,
        )


# 以下は `retention_export.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class RetentionExportJob:
    """解約・廃業に伴う法定保存データの出力手続を記録する集約。

    状態は ``preparing`` から ``approved``、``exported``、``handed_over``、
    ``received``、``restored`` の順にのみ遷移する。承認には保管契約の事前確認が
    必要で、未承認・未確認のまま出力はできない。出力済みの手続に対する同じ
    冪等キーでの再実行は同一結果を返し、異なるキーでの再実行は拒否する。
    """

    id: RetentionExportId
    corporation_id: CorporationId
    scope: RetentionScope
    status: RetentionExportStatus
    manifest: RetentionExportManifest
    storage_contract_confirmed: bool = False
    record_counts: Mapping[RetentionRecordType, int] = field(
        default_factory=lambda: MappingProxyType({})
    )
    approved_by: UserId | None = None
    approved_at: AwareDatetime | None = None
    exported_at: AwareDatetime | None = None
    idempotency_key: RetentionExportIdempotencyKey | None = None
    handed_over_at: AwareDatetime | None = None
    received_by: UserId | None = None
    received_at: AwareDatetime | None = None
    restore_verified_by: UserId | None = None
    restore_verified_at: AwareDatetime | None = None

    @classmethod
    def initiate(
        cls,
        *,
        id: RetentionExportId,
        corporation_id: CorporationId,
        scope: RetentionScope,
        storage_contract_confirmed: bool = False,
        manifest: RetentionExportManifest | None = None,
    ) -> RetentionExportJob:
        """出力手続の準備状態を作成する。対象外法人・店舗の混入を事前に拒否する。"""
        if scope.corporation_id != corporation_id:
            raise DomainValidationError(
                "承認対象範囲の法人と出力対象の法人は一致している必要があります。",
                details={"field": "corporation_id"},
            )
        return cls(
            id=id,
            corporation_id=corporation_id,
            scope=scope,
            status=RetentionExportStatus.PREPARING,
            manifest=manifest if manifest is not None else default_manifest_builders(),
            storage_contract_confirmed=storage_contract_confirmed,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "record_counts", MappingProxyType(dict(self.record_counts)))
        self._validate_status_fields()
        for record_type, count in self.record_counts.items():
            if record_type not in self.scope.record_types:
                raise DomainValidationError(
                    "承認範囲外の記録種別の件数は記録できません。",
                    details={"record_type": record_type.value},
                )
            if count < 0:
                raise DomainValidationError(
                    "出力件数に負の値は指定できません。",
                    details={"record_type": record_type.value},
                )

    def _validate_status_fields(self) -> None:
        if self.status == RetentionExportStatus.PREPARING:
            if (
                self.approved_by is not None
                or self.approved_at is not None
                or self.exported_at is not None
                or self.idempotency_key is not None
                or self.handed_over_at is not None
                or self.received_by is not None
                or self.received_at is not None
                or self.restore_verified_by is not None
                or self.restore_verified_at is not None
                or self.record_counts
            ):
                raise DomainValidationError(
                    "未承認の出力手続に承認・出力以降の情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == RetentionExportStatus.APPROVED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.exported_at is not None
                or self.idempotency_key is not None
                or self.handed_over_at is not None
                or self.received_by is not None
                or self.received_at is not None
                or self.restore_verified_by is not None
                or self.restore_verified_at is not None
                or self.record_counts
            ):
                raise DomainValidationError(
                    "承認済みの出力手続には承認情報が必要で、出力以降の情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == RetentionExportStatus.EXPORTED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.exported_at is None
                or self.idempotency_key is None
            ):
                raise DomainValidationError(
                    "出力済みの手続には承認情報・出力情報・冪等キーが必要です。",
                    details={"status": self.status.value},
                )
        elif self.status == RetentionExportStatus.HANDED_OVER:
            if self.handed_over_at is None or self.exported_at is None:
                raise DomainValidationError(
                    "引渡済みの手続には出力日時と引渡日時が必要です。",
                    details={"status": self.status.value},
                )
        elif self.status == RetentionExportStatus.RECEIVED:
            if self.received_by is None or self.received_at is None or self.handed_over_at is None:
                raise DomainValidationError(
                    "受領済みの手続には引渡日時と受領情報が必要です。",
                    details={"status": self.status.value},
                )
        elif self.status == RetentionExportStatus.RESTORED:
            if (
                self.restore_verified_by is None
                or self.restore_verified_at is None
                or self.received_at is None
            ):
                raise DomainValidationError(
                    "復元確認済みの手続には受領情報と復元確認情報が必要です。",
                    details={"status": self.status.value},
                )
        else:
            raise DomainValidationError(
                "未知の法定保存出力状態です。",
                details={"status": str(self.status)},
            )

    def approve(
        self,
        *,
        approved_by: UserId,
        approved_at: AwareDatetime,
    ) -> RetentionExportJob:
        """保管契約の事前確認を条件に準備状態の手続を承認済みにする。"""
        if self.status != RetentionExportStatus.PREPARING:
            raise InvalidRetentionExportTransitionError(
                "承認できるのは準備状態の出力手続のみです。",
                details={"current_status": self.status.value},
            )
        if not self.storage_contract_confirmed:
            raise InvalidRetentionExportTransitionError(
                "保管契約の確認が済んでいない出力手続は承認できません。",
                details={"field": "storage_contract_confirmed"},
            )
        return replace(
            self,
            status=RetentionExportStatus.APPROVED,
            approved_by=approved_by,
            approved_at=approved_at,
        )

    def export(
        self,
        *,
        idempotency_key: RetentionExportIdempotencyKey,
        exported_at: AwareDatetime,
        record_counts: Mapping[RetentionRecordType, int],
    ) -> RetentionExportJob:
        """承認済みの手続を出力済みにする。同じ冪等キーの再実行は同一結果を返す。"""
        if self.status == RetentionExportStatus.EXPORTED:
            if self.idempotency_key == idempotency_key:
                return self
            raise InvalidRetentionExportTransitionError(
                "出力済みの手続は同じ冪等キーでのみ再実行できます。",
                details={"current_status": self.status.value},
            )
        if self.status != RetentionExportStatus.APPROVED:
            raise InvalidRetentionExportTransitionError(
                "出力できるのは承認済み状態の出力手続のみです。",
                details={"current_status": self.status.value},
            )
        for record_type in self.scope.record_types:
            self.manifest.resolve(record_type)
        for record_type in record_counts:
            if record_type not in self.scope.record_types:
                raise DomainValidationError(
                    "承認範囲外の記録種別は出力できません。",
                    details={"record_type": record_type.value},
                )
            if record_counts[record_type] < 0:
                raise DomainValidationError(
                    "出力件数に負の値は指定できません。",
                    details={"record_type": record_type.value},
                )
        if self.approved_at is not None and exported_at < self.approved_at:
            raise DomainValidationError(
                "出力日時は承認日時以降の日時である必要があります。",
                details={"field": "exported_at"},
            )
        return replace(
            self,
            status=RetentionExportStatus.EXPORTED,
            exported_at=exported_at,
            idempotency_key=idempotency_key,
            record_counts=MappingProxyType(dict(record_counts)),
        )

    def hand_over(self, *, handed_over_at: AwareDatetime) -> RetentionExportJob:
        """出力済みのデータを保管担当者へ引き渡す。"""
        if self.status != RetentionExportStatus.EXPORTED:
            raise InvalidRetentionExportTransitionError(
                "引き渡せるのは出力済み状態の出力手続のみです。",
                details={"current_status": self.status.value},
            )
        if self.exported_at is not None and handed_over_at < self.exported_at:
            raise DomainValidationError(
                "引渡日時は出力日時以降の日時である必要があります。",
                details={"field": "handed_over_at"},
            )
        return replace(
            self, status=RetentionExportStatus.HANDED_OVER, handed_over_at=handed_over_at
        )

    def receive(
        self,
        *,
        received_by: UserId,
        received_at: AwareDatetime,
    ) -> RetentionExportJob:
        """保管担当者の受領を記録する。引渡し前の受領は拒否する。"""
        if self.status != RetentionExportStatus.HANDED_OVER:
            raise InvalidRetentionExportTransitionError(
                "受領できるのは引渡済み状態の出力手続のみです。",
                details={"current_status": self.status.value},
            )
        if self.handed_over_at is not None and received_at < self.handed_over_at:
            raise DomainValidationError(
                "受領日時は引渡日時以降の日時である必要があります。",
                details={"field": "received_at"},
            )
        return replace(
            self,
            status=RetentionExportStatus.RECEIVED,
            received_by=received_by,
            received_at=received_at,
        )

    def confirm_restore(
        self,
        *,
        verified_by: UserId,
        verified_at: AwareDatetime,
    ) -> RetentionExportJob:
        """復元確認を記録する。受領前の復元確認は拒否する。"""
        if self.status != RetentionExportStatus.RECEIVED:
            raise InvalidRetentionExportTransitionError(
                "復元確認できるのは受領済み状態の出力手続のみです。",
                details={"current_status": self.status.value},
            )
        if self.received_at is not None and verified_at < self.received_at:
            raise DomainValidationError(
                "復元確認日時は受領日時以降の日時である必要があります。",
                details={"field": "restore_verified_at"},
            )
        return replace(
            self,
            status=RetentionExportStatus.RESTORED,
            restore_verified_by=verified_by,
            restore_verified_at=verified_at,
        )


# 以下は `succession.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class DataSuccession:
    """承継元法人から承継先法人へのデータ承継を記録する集約。

    状態は ``draft`` から ``approved``、``executed`` の順にのみ遷移する。
    実行済みの承継に対して同じ冪等キーで再実行した場合は同一結果を返し、
    異なるキーでの再実行は拒否する。
    """

    id: DataSuccessionId
    kind: SuccessionKind
    source_corporation_id: CorporationId
    target_corporation_id: CorporationId
    migration_date: date
    store_id_continuity: StoreIdContinuity
    scope: SuccessionScope
    status: SuccessionStatus
    idempotency_key: SuccessionIdempotencyKey | None = None
    approved_by: UserId | None = None
    approved_at: AwareDatetime | None = None
    executed_at: AwareDatetime | None = None
    id_mapping: Mapping[StoreId, StoreId] = field(default_factory=lambda: MappingProxyType({}))

    @classmethod
    def initiate(
        cls,
        *,
        id: DataSuccessionId,
        kind: SuccessionKind,
        source_corporation_id: CorporationId,
        target_corporation_id: CorporationId,
        migration_date: date,
        store_id_continuity: StoreIdContinuity,
        scope: SuccessionScope,
    ) -> DataSuccession:
        """承継の下書きを作成する。承認範囲と法人相違を事前に検証する。"""
        if source_corporation_id == target_corporation_id:
            raise DomainValidationError(
                "承継元法人と承継先法人は異なる法人を指定してください。",
                details={"field": "target_corporation_id"},
            )
        if scope.is_empty:
            raise DomainValidationError(
                "承継範囲には対象店舗と対象記録種別を 1 つ以上指定してください。",
                details={"field": "scope"},
            )
        return cls(
            id=id,
            kind=kind,
            source_corporation_id=source_corporation_id,
            target_corporation_id=target_corporation_id,
            migration_date=migration_date,
            store_id_continuity=store_id_continuity,
            scope=scope,
            status=SuccessionStatus.DRAFT,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "id_mapping", MappingProxyType(dict(self.id_mapping)))
        self._validate_status_fields()

    def _validate_status_fields(self) -> None:
        if self.status == SuccessionStatus.DRAFT:
            if (
                self.idempotency_key is not None
                or self.approved_by is not None
                or self.approved_at is not None
                or self.executed_at is not None
            ):
                raise DomainValidationError(
                    "未承認の承継に承認・実行情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == SuccessionStatus.APPROVED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.idempotency_key is not None
                or self.executed_at is not None
            ):
                raise DomainValidationError(
                    "承認済みの承継には承認情報が必要で、実行情報は設定できません。",
                    details={"status": self.status.value},
                )
        elif self.status == SuccessionStatus.EXECUTED:
            if (
                self.approved_by is None
                or self.approved_at is None
                or self.idempotency_key is None
                or self.executed_at is None
            ):
                raise DomainValidationError(
                    "実行済みの承継には承認情報・実行情報・冪等キーがすべて必要です。",
                    details={"status": self.status.value},
                )
        else:
            raise DomainValidationError(
                "未知の承継状態です。",
                details={"status": str(self.status)},
            )

    def _ensure_scope_approvable(self) -> None:
        if self.source_corporation_id == self.target_corporation_id:
            raise DomainValidationError(
                "承継元法人と承継先法人は異なる法人を指定してください。",
                details={"field": "target_corporation_id"},
            )
        if self.scope.is_empty:
            raise DomainValidationError(
                "承継範囲には対象店舗と対象記録種別を 1 つ以上指定してください。",
                details={"field": "scope"},
            )

    def approve(
        self,
        *,
        approved_by: UserId,
        approved_at: AwareDatetime,
    ) -> DataSuccession:
        """未承認の下書き状態の承継を、承認範囲を検証して承認済みにする。"""
        if self.status != SuccessionStatus.DRAFT:
            raise InvalidSuccessionTransitionError(
                "承認できるのは未承認の下書き状態の承継のみです。",
                details={"current_status": self.status.value},
            )
        self._ensure_scope_approvable()
        return replace(
            self,
            status=SuccessionStatus.APPROVED,
            approved_by=approved_by,
            approved_at=approved_at,
        )

    def execute(
        self,
        *,
        idempotency_key: SuccessionIdempotencyKey,
        executed_at: AwareDatetime,
    ) -> DataSuccession:
        """承認済みの承継を実行済みにする。同じ冪等キーの再実行は同一結果を返す。"""
        if self.status == SuccessionStatus.EXECUTED:
            if self.idempotency_key == idempotency_key:
                return self
            raise InvalidSuccessionTransitionError(
                "実行済みの承継は同じ冪等キーでのみ再実行できます。",
                details={"current_status": self.status.value},
            )
        if self.status != SuccessionStatus.APPROVED:
            raise InvalidSuccessionTransitionError(
                "実行できるのは承認済み状態の承継のみです。",
                details={"current_status": self.status.value},
            )
        self._ensure_scope_approvable()
        if self.approved_at is not None and executed_at < self.approved_at:
            raise DomainValidationError(
                "実行日時は承認日時以降の日時である必要があります。",
                details={"field": "executed_at"},
            )
        return replace(
            self,
            status=SuccessionStatus.EXECUTED,
            idempotency_key=idempotency_key,
            executed_at=executed_at,
        )

    def record_store_copy(
        self,
        source_store_id: StoreId,
        target_store_id: StoreId,
    ) -> DataSuccession:
        """店舗単位のコピー結果を記録する。範囲外と重複を拒否する。"""
        if self.status != SuccessionStatus.EXECUTED:
            raise InvalidSuccessionTransitionError(
                "実行済みの承継にのみコピー結果を記録できます。",
                details={"current_status": self.status.value},
            )
        if not self.scope.contains_store(source_store_id):
            raise DuplicateSuccessionCopyError(
                "承認範囲外の店舗はコピーできません。",
                details={"store_id": source_store_id.value},
            )
        if source_store_id in self.id_mapping:
            raise DuplicateSuccessionCopyError(
                "同一店舗の重複コピーは実行できません。",
                details={"store_id": source_store_id.value},
            )
        if target_store_id in self.id_mapping.values():
            raise DuplicateSuccessionCopyError(
                "同一店舗への重複コピーは実行できません。",
                details={"store_id": target_store_id.value},
            )
        if (
            self.store_id_continuity == StoreIdContinuity.CONTINUE_EXISTING
            and source_store_id != target_store_id
        ):
            raise DuplicateSuccessionCopyError(
                "店舗ID継続時は同一IDでのみコピーできます。",
                details={"store_id": source_store_id.value},
            )
        if (
            self.store_id_continuity == StoreIdContinuity.ISSUE_NEW
            and source_store_id == target_store_id
        ):
            raise DuplicateSuccessionCopyError(
                "店舗ID新規発行時は異なるIDを指定してください。",
                details={"store_id": source_store_id.value},
            )
        next_mapping = dict(self.id_mapping)
        next_mapping[source_store_id] = target_store_id
        return replace(self, id_mapping=MappingProxyType(next_mapping))

    @property
    def pending_store_ids(self) -> frozenset[StoreId]:
        """未コピーの承認対象店舗を返す。部分失敗の再開対象を示す。"""
        return frozenset(
            store_id for store_id in self.scope.store_ids if store_id not in self.id_mapping
        )


# `Corporation` を実行時参照するため value_objects → entities 依存順に従いここに置く。
@dataclass(frozen=True, slots=True)
class CorporationHistory:
    """履歴照会用に法人の改訂を記録順で保持する。"""

    corporation: Corporation
    revisions: tuple[CorporationRevision, ...]

    def __post_init__(self) -> None:
        if not self.revisions:
            raise DomainValidationError("法人には少なくとも1件の履歴記録が必要です。")
        first = self.revisions[0]
        if first.kind not in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY):
            raise DomainValidationError("法人履歴の先頭は登録または移行記録である必要があります。")
        if any(
            rev.kind in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY)
            for rev in self.revisions[1:]
        ):
            raise DomainValidationError("登録または移行記録は先頭以外の位置に含められません。")
        if first.recorded_at < self.corporation.created_at:
            raise DomainValidationError(
                "記録日時は作成日時以降の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        if self.corporation.updated_at < self.revisions[-1].recorded_at:
            raise DomainValidationError(
                "更新日時は最新履歴の記録日時以降である必要があります。",
                details={"field": "updated_at"},
            )
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.revisions, self.revisions[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        status_changes = [rev for rev in self.revisions if rev.kind.is_status_change]
        if len(status_changes) > 1:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": status_changes[0].status.value,
                    "target_status": status_changes[1].status.value,
                },
            )
        if first.status.is_terminal and status_changes:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": first.status.value,
                    "target_status": status_changes[0].status.value,
                },
            )
        for rev in self.revisions:
            self.corporation.validate_revision(rev)
        if (
            not self.status.allows_usage_activation
            and self.corporation.usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": self.corporation.usage_status.value,
                },
            )

    @property
    def status(self) -> CorporationStatus:
        """現在の存続状態を返す。"""
        status_change = next(
            (rev for rev in reversed(self.revisions) if rev.kind.is_status_change),
            None,
        )
        return status_change.status if status_change is not None else self.revisions[0].status

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> CorporationSnapshot | None:
        """指定された効力日・記録時点の法人状態を返す。"""
        return project_corporation_at(self.corporation, self.revisions, as_of, recorded_as_of)

    def history_snapshots(self) -> tuple[CorporationSnapshot, ...]:
        """記録順に各改訂を返す。"""
        return tuple(snapshot_for_revision(self.corporation, record) for record in self.revisions)


def project_current_corporation(
    corporation: Corporation, revisions: tuple[CorporationRevision, ...], today: date
) -> CorporationSnapshot:
    """現在の基本情報と存続・利用状態を合わせて返す。"""
    base = project_corporation_at(corporation, revisions, today)
    if base is None:
        base = snapshot_for_revision(corporation, revisions[-1])
    return replace(
        base,
        status=corporation.status,
        usage_status=corporation.usage_status,
        updated_at=corporation.updated_at,
    )


def snapshot_for_revision(
    corporation: Corporation,
    rev: CorporationRevision,
    *,
    period: EffectiveDateRange | None = None,
) -> CorporationSnapshot:
    """一件の改訂を履歴表示に変換する。"""
    return CorporationSnapshot(
        corporation_id=corporation.id,
        corporation_key=corporation.corporation_key,
        category=corporation.category,
        name=rev.name,
        representative_name=rev.representative_name,
        corporate_number=rev.corporate_number,
        address=rev.address,
        status=rev.status,
        usage_status=rev.usage_status,
        period=period or rev.period,
        created_at=corporation.created_at,
        updated_at=rev.recorded_at,
        recorded_at=rev.recorded_at,
        source_recorded_at=rev.recorded_at,
        kind=rev.kind,
        surviving_corporation_id=rev.surviving_corporation_id,
    )


def project_corporation_at(
    corporation: Corporation,
    revisions: tuple[CorporationRevision, ...],
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> CorporationSnapshot | None:
    """業務上の指定日と記録の締切日時で状態を復元する。"""
    cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
    recorded = (
        tuple(r for r in revisions if r.recorded_at.value.astimezone(UTC) <= cutoff)
        if cutoff is not None
        else revisions
    )
    status_change = next(
        (r for r in reversed(recorded) if r.kind.is_status_change),
        None,
    )
    profiles = tuple(r for r in recorded if not r.kind.is_status_change)
    for index in range(len(profiles) - 1, -1, -1):
        selected = profiles[index]
        if selected.period.contains(as_of):
            return _project(corporation, selected, profiles[index + 1 :], status_change, as_of)
    return None


def _project(
    corporation: Corporation,
    selected: CorporationRevision,
    later_profiles: tuple[CorporationRevision, ...],
    status_change: CorporationRevision | None,
    day: date,
) -> CorporationSnapshot:
    start = selected.period.valid_from
    end = selected.period.valid_to
    for record in later_profiles:
        other = record.period
        if other.valid_from > day:
            end = other.valid_from if end is None else min(end, other.valid_from)
        elif other.valid_to is not None and other.valid_to <= day:
            start = max(start, other.valid_to)

    if status_change is not None:
        transition = status_change.period.valid_from
        if transition <= day:
            merged_time = max(selected.recorded_at, status_change.recorded_at)
            return CorporationSnapshot(
                corporation_id=corporation.id,
                corporation_key=corporation.corporation_key,
                category=corporation.category,
                name=selected.name,
                representative_name=selected.representative_name,
                corporate_number=selected.corporate_number,
                address=selected.address,
                status=status_change.status,
                usage_status=status_change.usage_status,
                period=EffectiveDateRange(max(start, transition), end),
                created_at=corporation.created_at,
                updated_at=merged_time,
                recorded_at=merged_time,
                source_recorded_at=status_change.recorded_at,
                kind=status_change.kind,
                surviving_corporation_id=status_change.surviving_corporation_id,
            )
        end = transition if end is None else min(end, transition)

    return snapshot_for_revision(corporation, selected, period=EffectiveDateRange(start, end))
