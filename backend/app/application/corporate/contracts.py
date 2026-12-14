"""法人ユースケースの公開入出力モデルと Inbound Port。Presentation から Domain を隠蔽する。"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

SuccessionKindLiteral = Literal["business_transfer", "absorption_merger", "incorporation"]
SuccessionContinuityLiteral = Literal["continue_existing", "issue_new"]
SuccessionStatusLiteral = Literal["draft", "approved", "executed"]
SuccessionRecordTypeLiteral = Literal["dispensing", "billing"]
SuccessionConsentLiteral = Literal["patient_consent", "joint_use"]
RetentionExportStatusLiteral = Literal[
    "preparing", "approved", "exported", "handed_over", "received", "restored"
]
RetentionExportRecordTypeLiteral = Literal[
    "medication_history", "dispensing_record", "prescription"
]


@dataclass(frozen=True, slots=True)
class RegisterCorporationInput:
    """法人登録コマンドの入力。"""

    category: str
    name: str
    representative_name: str
    corporation_key: str | None = None
    corporate_number: str | None = None
    address: str = ""
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None
    usage_status: str = "not_started"


@dataclass(frozen=True, slots=True)
class UpdateCorporationInput:
    """法人基本情報更新コマンドの入力。"""

    name: str | None = None
    representative_name: str | None = None
    address: str | None = None
    corporate_number: str | None = None
    provided_fields: frozenset[str] | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeCorporationStatusInput:
    """法人存続状態変更コマンドの入力。"""

    status: str
    effective_date: date | None = None
    evidence: str | None = None
    surviving_corporation_id: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeCorporationUsageStatusInput:
    """法人システム利用状態変更コマンドの入力。"""

    usage_status: str
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListCorporationsQuery:
    """法人一覧取得クエリの検索条件。"""

    category: str | None = None
    status: str | None = None
    query: str | None = None
    usage_status: str | None = None


@dataclass(frozen=True, slots=True)
class CorporationItem:
    """法人の公開用読み取り結果。"""

    id: str
    corporation_key: str
    category: str
    name: str
    corporate_number: str | None
    address: str
    status: str
    created_at: datetime
    updated_at: datetime
    valid_from: date | None = None
    valid_to: date | None = None
    usage_status: str = "not_started"
    representative_name: str = ""


@dataclass(frozen=True, slots=True)
class CorporationListResult:
    """法人一覧の公開用読み取り結果。"""

    items: tuple[CorporationItem, ...]
    total: int


@dataclass(frozen=True, slots=True)
class CorporationHistoryItem:
    """有効期間・記録日時・根拠を持つ法人の履歴項目。"""

    corporation: CorporationItem
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    kind: str
    evidence: str | None
    surviving_corporation_id: str | None
    recorded_by: str | None = None


class CorporationCommandPort(Protocol):
    """プレゼンテーション層へ公開する法人更新系（Command）ポート。"""

    def register_corporation(
        self,
        data: RegisterCorporationInput,
        *,
        corporation_id: str | None = None,
        now: datetime | None = None,
    ) -> CorporationItem:
        """新しい法人（または個人開設者）を登録する。"""
        ...

    def update_corporation(
        self,
        corporation_id: str,
        data: UpdateCorporationInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """既存法人の名称・所在地・法人番号を更新する。"""
        ...

    def change_status(
        self,
        corporation_id: str,
        data: ChangeCorporationStatusInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """法人の存続状態を変更する。"""
        ...

    def change_usage_status(
        self,
        corporation_id: str,
        data: ChangeCorporationUsageStatusInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """法人のシステム利用状態を変更する。"""
        ...

    def correct_history(
        self, corporation_id: str, as_of: date, data: UpdateCorporationInput
    ) -> CorporationHistoryItem:
        """指定日で有効だった基本情報を訂正し、訂正前の履歴を保持する。"""
        ...


class CorporationQueryPort(Protocol):
    """プレゼンテーション層へ公開する法人参照系（Query）ポート。"""

    def get_corporation(self, corporation_id: str) -> CorporationItem:
        """指定 ID の法人を取得する。"""
        ...

    def list_corporations(self, query: ListCorporationsQuery) -> CorporationListResult:
        """条件に一致する法人一覧を取得する。"""
        ...

    def get_corporation_at(
        self, corporation_id: str, as_of: date, recorded_as_of: datetime | None = None
    ) -> CorporationHistoryItem:
        """指定日時点に把握していた法人を取得する。"""
        ...

    def list_history(self, corporation_id: str) -> tuple[CorporationHistoryItem, ...]:
        """法人の履歴を記録順で返す。"""
        ...


@dataclass(frozen=True, slots=True)
class RegisterCorporateRelationInput:
    """法人間関係の登録入力。親子関係の関係元は親法人。"""

    source_corporation_id: str
    target_corporation_id: str
    relation_type: str
    valid_from: date
    evidence: str
    valid_to: date | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class CorrectCorporateRelationInput:
    """法人間関係の部分訂正入力。終了日の明示的な null は終了未定を表す。"""

    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None
    provided_fields: frozenset[str] | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListCorporateRelationsQuery:
    """法人間関係の検索条件。法人 ID は関係の両端に対して照合する。"""

    corporation_id: str | None = None
    as_of: date | None = None
    recorded_as_of: datetime | None = None
    relation_type: str | None = None


@dataclass(frozen=True, slots=True)
class CorporateRelationRevisionItem:
    """法人間関係の記録一件。"""

    valid_from: date
    valid_to: date | None
    evidence: str
    recorded_at: datetime
    recorded_by: str | None


@dataclass(frozen=True, slots=True)
class CorporateRelationItem(CorporateRelationRevisionItem):
    """法人間関係の指定された改訂時点での状態。"""

    id: str
    source_corporation_id: str
    target_corporation_id: str
    relation_type: str


class CorporateRelationCommandPort(Protocol):
    """法人間関係の更新を公開する。"""

    def register_relation(self, data: RegisterCorporateRelationInput) -> CorporateRelationItem:
        """法人間関係を登録する。"""
        ...

    def correct_relation(
        self, relation_id: str, data: CorrectCorporateRelationInput
    ) -> CorporateRelationItem:
        """指定の関係に訂正記録を追加する。"""
        ...

    def end_relation(
        self,
        relation_id: str,
        end_date: date,
        *,
        evidence: str,
        recorded_by: str | None = None,
    ) -> CorporateRelationItem:
        """指定の関係を有効終了日と根拠で終了する。"""
        ...


class CorporateRelationQueryPort(Protocol):
    """法人間関係と改訂履歴の読み取りを公開する。"""

    def get_relation(
        self, relation_id: str, recorded_as_of: datetime | None = None
    ) -> CorporateRelationItem:
        """指定の記録時点における関係を返す。"""
        ...

    def list_relations(
        self, query: ListCorporateRelationsQuery
    ) -> tuple[CorporateRelationItem, ...]:
        """法人と有効日で絞り込んだ関係を返す。"""
        ...

    def list_revisions(self, relation_id: str) -> tuple[CorporateRelationRevisionItem, ...]:
        """指定の関係の改訂を記録日時順に返す。"""
        ...


@dataclass(frozen=True, slots=True)
class InitiateSuccessionInput:
    """データ承継の下書き作成入力。"""

    kind: SuccessionKindLiteral
    source_corporation_id: str
    target_corporation_id: str
    migration_date: date
    store_id_continuity: SuccessionContinuityLiteral
    store_ids: tuple[str, ...]
    record_types: tuple[str, ...]
    consent_policy: SuccessionConsentLiteral
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ApproveSuccessionInput:
    """データ承継の承認入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ExecuteSuccessionInput:
    """データ承継の実行入力。"""

    idempotency_key: str
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class SuccessionItem:
    """データ承継の公開読取結果。"""

    id: str
    kind: SuccessionKindLiteral
    source_corporation_id: str
    target_corporation_id: str
    migration_date: date
    store_id_continuity: SuccessionContinuityLiteral
    store_ids: tuple[str, ...]
    record_types: tuple[str, ...]
    consent_policy: SuccessionConsentLiteral
    status: SuccessionStatusLiteral
    approved_by: str | None = None
    approved_at: datetime | None = None
    executed_at: datetime | None = None
    idempotency_key: str | None = None
    copied_store_ids: tuple[str, ...] = ()
    pending_store_ids: tuple[str, ...] = ()
    id_mapping: tuple[tuple[str, str], ...] = ()
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListSuccessionsQuery:
    """承継履歴の絞込条件。"""

    corporation_id: str | None = None
    status: str | None = None


@dataclass(frozen=True, slots=True)
class RecordSuccessionCopyInput:
    """店舗単位のコピー結果の記録入力。"""

    source_store_id: str
    target_store_id: str


class DataSuccessionCommandPort(Protocol):
    """データ承継の作成・承認・実行・店舗コピー記録を実行する。"""

    def initiate_succession(
        self,
        data: InitiateSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem: ...

    def approve_succession(
        self,
        succession_id: str,
        data: ApproveSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem: ...

    def execute_succession(
        self,
        succession_id: str,
        data: ExecuteSuccessionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem: ...

    def record_store_copy(
        self,
        succession_id: str,
        data: RecordSuccessionCopyInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem: ...

    def merge_corporation(
        self,
        corporation_id: str,
        data: ChangeCorporationStatusInput,
        *,
        actor_user_id: str,
    ) -> CorporationItem: ...


class DataSuccessionQueryPort(Protocol):
    """データ承継の参照・遡及可否判定を実行する。"""

    def get_succession(
        self,
        succession_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> SuccessionItem: ...

    def list_successions(
        self,
        query: ListSuccessionsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[SuccessionItem, ...]: ...

    def check_retroactive_modification(
        self,
        succession_id: str,
        *,
        record_date: date,
        confirmed: bool,
        scope_type: str,
        tenant_id: str | None,
    ) -> bool: ...


@dataclass(frozen=True, slots=True)
class CreateRetentionExportInput:
    """法定保存出力の作成入力。"""

    corporation_id: str
    store_ids: tuple[str, ...]
    record_types: tuple[str, ...]
    retention_until: date
    custodian_name: str
    storage_contract_confirmed: bool = False
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ApproveRetentionExportInput:
    """法定保存出力の承認入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ExportRetentionExportInput:
    """法定保存出力の出力入力。"""

    idempotency_key: str
    record_counts: tuple[tuple[str, int], ...] = ()
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class HandoverRetentionExportInput:
    """法定保存出力の引渡し入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ReceiveRetentionExportInput:
    """法定保存出力の受領入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ConfirmRestoreRetentionExportInput:
    """法定保存出力の復元確認入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class RetentionExportItem:
    """法定保存出力の公開読取結果。"""

    id: str
    corporation_id: str
    store_ids: tuple[str, ...]
    record_types: tuple[RetentionExportRecordTypeLiteral, ...]
    retention_until: date
    custodian_name: str
    status: RetentionExportStatusLiteral
    storage_contract_confirmed: bool = False
    record_counts: tuple[tuple[str, int], ...] = ()
    approved_by: str | None = None
    approved_at: datetime | None = None
    exported_at: datetime | None = None
    idempotency_key: str | None = None
    handed_over_at: datetime | None = None
    received_by: str | None = None
    received_at: datetime | None = None
    restore_verified_by: str | None = None
    restore_verified_at: datetime | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListRetentionExportsQuery:
    """法定保存出力履歴の絞込条件。"""

    corporation_id: str | None = None
    status: str | None = None


class RetentionExportCommandPort(Protocol):
    """法定保存出力の作成・承認・出力・引渡し・受領・復元確認を実行する。"""

    def create_export(
        self,
        data: CreateRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def approve_export(
        self,
        export_id: str,
        data: ApproveRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def export_output(
        self,
        export_id: str,
        data: ExportRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def hand_over_output(
        self,
        export_id: str,
        data: HandoverRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def receive_output(
        self,
        export_id: str,
        data: ReceiveRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def confirm_restore(
        self,
        export_id: str,
        data: ConfirmRestoreRetentionExportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...


ReimbursementMasterKindLiteral = Literal["drug_price", "dispensing_fee", "local_public", "other"]
StoreMasterApplicationStatusLiteral = Literal["pending", "applied", "failed"]


@dataclass(frozen=True, slots=True)
class RegisterReimbursementMasterRolloutInput:
    """算定用マスタ配信版の登録と対象店舗への配信の入力。"""

    kind: ReimbursementMasterKindLiteral
    version: str
    region: str
    effective_date: date
    store_ids: tuple[str, ...]
    source_reference: str | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class MarkStoreMasterApplicationAppliedInput:
    """店舗別適用記録を適用済みへ進める入力。適用日時は省略時に記録日時を使う。"""

    applied_at: datetime | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class MarkStoreMasterApplicationFailedInput:
    """店舗別適用記録を配信失敗へ進める入力。失敗理由は必須である。"""

    failure_reason: str
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class RetryStoreMasterApplicationInput:
    """配信失敗の店舗別適用記録を再配信として適用予定へ戻す入力。"""

    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class StoreMasterApplicationItem:
    """店舗別適用記録の公開読取結果。"""

    id: str
    rollout_id: str
    store_id: str
    corporation_id: str
    status: StoreMasterApplicationStatusLiteral
    failure_reason: str | None = None
    applied_at: datetime | None = None
    recorded_at: datetime | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ReimbursementMasterRolloutItem:
    """算定用マスタ配信版と店舗別適用記録の公開読取結果。"""

    id: str
    kind: ReimbursementMasterKindLiteral
    version: str
    region: str
    effective_date: date
    source_reference: str | None = None
    recorded_at: datetime | None = None
    recorded_by: str | None = None
    evidence: str | None = None
    store_applications: tuple[StoreMasterApplicationItem, ...] = ()


@dataclass(frozen=True, slots=True)
class ListReimbursementMasterRolloutsQuery:
    """算定用マスタ配信版一覧の絞込条件。"""

    kind: ReimbursementMasterKindLiteral | None = None
    region: str | None = None
    store_id: str | None = None


class ReimbursementMasterRolloutCommandPort(Protocol):
    """算定用マスタ配信版の登録と店舗別適用結果の記録を実行する。"""

    def register_rollout(
        self,
        data: RegisterReimbursementMasterRolloutInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ReimbursementMasterRolloutItem: ...

    def mark_applied(
        self,
        rollout_id: str,
        application_id: str,
        data: MarkStoreMasterApplicationAppliedInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem: ...

    def mark_failed(
        self,
        rollout_id: str,
        application_id: str,
        data: MarkStoreMasterApplicationFailedInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem: ...

    def retry_application(
        self,
        rollout_id: str,
        application_id: str,
        data: RetryStoreMasterApplicationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> StoreMasterApplicationItem: ...


class ReimbursementMasterRolloutQueryPort(Protocol):
    """算定用マスタ配信版と店舗別適用記録の参照を実行する。"""

    def get_rollout(
        self,
        rollout_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ReimbursementMasterRolloutItem: ...

    def list_rollouts(
        self,
        query: ListReimbursementMasterRolloutsQuery,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[ReimbursementMasterRolloutItem, ...]: ...


class RetentionExportQueryPort(Protocol):
    """法定保存出力の参照を実行する。"""

    def get_export(
        self,
        export_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> RetentionExportItem: ...

    def list_exports(
        self,
        query: ListRetentionExportsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[RetentionExportItem, ...]: ...
