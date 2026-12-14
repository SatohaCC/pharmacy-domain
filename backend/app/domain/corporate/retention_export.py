"""解約・廃業時の法定保存データ出力（CORP-E06）のドメインモデル。

出力単位の識別子、処理状態、対象記録種別、承認対象スコープ（店舗・記録種別・
保管期限・保管担当者）の不変条件に加え、法定保存出力集約の単調な状態遷移
（承認→出力→引渡し→受領→復元確認）と、保管契約の事前確認、冪等性、
対象外混入防止、未実装領域のマニフェスト拡張点を所有する。
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType

from app.domain.auth.identifiers import UserId
from app.domain.corporate.exceptions import InvalidRetentionExportTransitionError
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.identifiers import EntityId
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.store.identifiers import StoreId

__all__ = [
    "CustodianName",
    "RetentionExportId",
    "RetentionExportIdempotencyKey",
    "RetentionExportJob",
    "RetentionExportManifest",
    "RetentionExportStatus",
    "RetentionRecordType",
    "RetentionScope",
    "default_manifest_builders",
    "ensure_retention_not_destroyed",
]

_MAX_ID_LENGTH = 128
_MAX_CUSTODIAN_NAME_LENGTH = 200
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class RetentionExportId(EntityId):
    """法定保存出力（1 回の出力手続）を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"法定保存出力 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "retention_export_id"},
            )


@dataclass(frozen=True, slots=True)
class CustodianName(NonEmptyString):
    """出力データの保管担当者名を表す Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "保管担当者名に制御文字は使用できません。",
                details={"field": "custodian_name"},
            )
        if len(self.value) > _MAX_CUSTODIAN_NAME_LENGTH:
            raise DomainValidationError(
                f"保管担当者名は {_MAX_CUSTODIAN_NAME_LENGTH} 文字以内で指定してください。",
                details={"field": "custodian_name"},
            )


class RetentionExportStatus(StrEnum):
    """法定保存出力の処理状態。承認から復元確認まで順に進む。"""

    PREPARING = "preparing"
    APPROVED = "approved"
    EXPORTED = "exported"
    HANDED_OVER = "handed_over"
    RECEIVED = "received"
    RESTORED = "restored"


class RetentionRecordType(StrEnum):
    """法定保存の対象記録種別。新しい保存対象はこの列挙へ追加する（拡張ポイント）。"""

    MEDICATION_HISTORY = "medication_history"
    DISPENSING_RECORD = "dispensing_record"
    PRESCRIPTION = "prescription"


@dataclass(frozen=True, slots=True)
class RetentionScope:
    """承認対象となる法人・店舗・記録種別と保管期限・保管担当者の範囲。

    空の店舗集合または空の記録種別集合ではスコープが成立しないため生成時に拒否する。
    保管期限は日付型でなければならない。基準日との前後関係（期限切れ等）の判断は、
    基準日を受け取る利用側の責務とし、本 VO では保持しない。
    """

    corporation_id: CorporationId
    store_ids: frozenset[StoreId]
    record_types: frozenset[RetentionRecordType]
    retention_until: date
    custodian_name: CustodianName

    def __post_init__(self) -> None:
        if not isinstance(self.store_ids, frozenset):
            raise DomainValidationError(
                "対象店舗は不変集合で指定してください。",
                details={"field": "store_ids"},
            )
        if not self.store_ids:
            raise DomainValidationError(
                "法定保存の対象店舗を 1 つ以上指定してください。",
                details={"field": "store_ids"},
            )
        if not isinstance(self.record_types, frozenset):
            raise DomainValidationError(
                "対象記録種別は不変集合で指定してください。",
                details={"field": "record_types"},
            )
        if not self.record_types:
            raise DomainValidationError(
                "法定保存の対象記録種別を 1 つ以上指定してください。",
                details={"field": "record_types"},
            )
        if not isinstance(self.retention_until, date) or isinstance(self.retention_until, datetime):
            raise DomainValidationError(
                "保管期限は日付で指定してください。",
                details={"field": "retention_until"},
            )
        if not isinstance(self.custodian_name, CustodianName):
            raise DomainValidationError(
                "保管担当者名を指定してください。",
                details={"field": "custodian_name"},
            )

    def contains_store(self, store_id: StoreId) -> bool:
        """承認対象範囲に対象店舗が含まれるかどうかを返す。"""
        return store_id in self.store_ids

    def ensure_contains_store(self, store_id: StoreId) -> None:
        """承認対象範囲外の店舗を指定した場合に拒否する。"""
        if not self.contains_store(store_id):
            raise DomainValidationError(
                "承認範囲外の店舗は法定保存の出力対象にできません。",
                details={"store_id": store_id.value},
            )


_MAX_IDEMPOTENCY_KEY_LENGTH = 128


@dataclass(frozen=True, slots=True)
class RetentionExportIdempotencyKey(NonEmptyString):
    """法定保存出力の実行を冪等にするキーを表す Domain Primitive。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_IDEMPOTENCY_KEY_LENGTH:
            raise DomainValidationError(
                f"冪等キーは {_MAX_IDEMPOTENCY_KEY_LENGTH} 文字以内で指定してください。",
                details={"field": "idempotency_key"},
            )


@dataclass(frozen=True, slots=True)
class RetentionExportManifest:
    """記録種別ごとに出力手段を対応付ける拡張可能なマニフェスト。

    既知の記録種別には既定の出力手段を割り当て、将来追加される記録種別は
    :meth:`with_builder` で出力手段を登録してから出力する。登録のない
    記録種別の出力を試みた場合は拒否する。
    """

    builders: Mapping[RetentionRecordType, str] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "builders", MappingProxyType(dict(self.builders)))
        for record_type, builder in self.builders.items():
            if not isinstance(record_type, RetentionRecordType):
                raise DomainValidationError(
                    "マニフェストの記録種別が不正です。",
                    details={"field": "manifest_builders"},
                )
            if not isinstance(builder, str) or not builder.strip():
                raise DomainValidationError(
                    "マニフェストの出力手段名を指定してください。",
                    details={"field": "manifest_builders"},
                )

    def with_builder(
        self, record_type: RetentionRecordType, builder: str
    ) -> RetentionExportManifest:
        """未実装領域の記録種別に出力手段を登録したマニフェストを返す。"""
        if not builder.strip():
            raise DomainValidationError(
                "マニフェストの出力手段名を指定してください。",
                details={"field": "manifest_builders"},
            )
        next_builders = dict(self.builders)
        next_builders[record_type] = builder
        return replace(self, builders=MappingProxyType(next_builders))

    def resolve(self, record_type: RetentionRecordType) -> str:
        """記録種別の出力手段を返す。未登録の場合は出力を拒否する。"""
        try:
            return self.builders[record_type]
        except KeyError as exc:
            raise DomainValidationError(
                "未実装の記録種別はマニフェストへの出力手段の登録が必要です。",
                details={"record_type": record_type.value},
            ) from exc


def default_manifest_builders() -> RetentionExportManifest:
    """既知の記録種別に対応する既定のマニフェストを返す。"""
    manifest = RetentionExportManifest(builders={})
    manifest = manifest.with_builder(
        RetentionRecordType.MEDICATION_HISTORY, "default_medication_history_exporter"
    )
    manifest = manifest.with_builder(
        RetentionRecordType.DISPENSING_RECORD, "default_dispensing_record_exporter"
    )
    return manifest.with_builder(RetentionRecordType.PRESCRIPTION, "default_prescription_exporter")


def ensure_retention_not_destroyed(
    status: RetentionExportStatus,
    retention_until: date,
    today: date,
) -> None:
    """保管期限内の出力済みデータの破壊を拒否する。"""
    if (
        status
        in (
            RetentionExportStatus.EXPORTED,
            RetentionExportStatus.HANDED_OVER,
            RetentionExportStatus.RECEIVED,
            RetentionExportStatus.RESTORED,
        )
        and today <= retention_until
    ):
        raise InvalidRetentionExportTransitionError(
            "保管期限内の法定保存データは破棄できません。",
            details={"retention_until": retention_until.isoformat()},
        )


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
