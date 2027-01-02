"""NSIPS 取込の保存境界。"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from types import TracebackType
from typing import Protocol, Self

from app.application.foundation.ports import IdGenerator
from app.application.nsips.contracts import NsipsCsvReceiptResult
from app.application.nsips.reception import NsipsCsvReceipt, ParsedNsipsPayload
from app.application.tenant_access.contracts import StoreAccessModeLiteral
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CareEventId, CarePatientId
from app.domain.nsips.entities import NsipsImportFile
from app.domain.nsips.identifiers import NsipsImportFileId
from app.domain.nsips.primitives import NsipsFileId
from app.domain.nsips.value_objects import NsipsOperation
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class NsipsAppliedEventSummary:
    """適用先イベントの要約（台帳の再送・更新判定に必要な公開識別子と版）。"""

    event_id: CareEventId
    version: int
    public_ref: str
    patient_id: CarePatientId


class NsipsImportFileRepository(Protocol):
    """NSIPS 取込台帳の保存境界。"""

    def add_nsips_import_file(self, record: NsipsImportFile) -> None: ...

    def update_nsips_import_file(self, record: NsipsImportFile) -> None: ...

    def get_nsips_import_file(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        import_file_id: NsipsImportFileId,
    ) -> NsipsImportFile | None: ...

    def get_nsips_import_file_by_key(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        file_id: NsipsFileId,
        operation: NsipsOperation,
        *,
        is_bulk: bool = False,
    ) -> NsipsImportFile | None: ...

    def find_newer_applied_target(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt_id: str,
        reception_date: date,
        patient_id: CarePatientId,
        *,
        received_at: AwareDatetime,
        ledger_id: NsipsImportFileId,
    ) -> CareEventId | None: ...


class NsipsCareReceptionGateway(Protocol):
    """薬歴受付への反映を同一トランザクションで行う境界。"""

    def get_event_summary(
        self, tenant_id: TenantId, store_id: StoreId, event_id: CareEventId
    ) -> NsipsAppliedEventSummary | None: ...

    def lookup_csv_patient(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt: NsipsCsvReceipt,
    ) -> CarePatientId | None: ...

    def find_reception(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        receipt_id: str,
        reception_date: date,
        patient_id: CarePatientId | None,
    ) -> NsipsAppliedEventSummary | None: ...

    def register_json_reception(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        file_id: str,
        payload: ParsedNsipsPayload,
    ) -> NsipsAppliedEventSummary: ...

    def update_json_reception(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        event_id: CareEventId,
        file_id: str,
        payload: ParsedNsipsPayload,
    ) -> NsipsAppliedEventSummary: ...

    def find_reception_by_file_id(
        self,
        tenant_id: TenantId,
        store_id: StoreId,
        file_id: str,
    ) -> NsipsAppliedEventSummary | None: ...

    def unlink_json_registration_targets(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        target_ids: tuple[CareEventId, ...],
        fallback_receipt_id: str,
    ) -> (
        tuple[NsipsAppliedEventSummary, tuple[CareEventId, ...], tuple[tuple[str, str], ...]] | None
    ): ...

    def unlink_csv_registration_targets(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        target_ids: tuple[CareEventId, ...],
        receipt_ids: Sequence[str],
    ) -> list[NsipsCsvReceiptResult]: ...

    def apply_csv_receipt(
        self,
        *,
        tenant_id: TenantId,
        store_id: StoreId,
        actor_user_id: UserId,
        now: AwareDatetime,
        ids: IdGenerator,
        receipt: NsipsCsvReceipt,
    ) -> NsipsCsvReceiptResult: ...


class NsipsStoreRecord(Protocol):
    """NSIPS の認可判定に必要な店舗アクセス記録の最小契約。"""

    @property
    def store_id(self) -> StoreId: ...

    @property
    def tenant_id(self) -> TenantId: ...

    @property
    def business_status(self) -> str: ...

    @property
    def closed_store_view_enabled(self) -> bool: ...

    @property
    def system_input_status(self) -> str: ...


class NsipsPermission(Protocol):
    """NSIPS の認可判定に必要な操作権限の最小契約。"""

    @property
    def store_id(self) -> StoreId | None: ...

    @property
    def operation(self) -> str: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


class NsipsUserAffiliation(Protocol):
    """NSIPS の主体解決に必要なユーザー所属の最小契約。"""

    @property
    def scope_type(self) -> str: ...

    @property
    def tenant_id(self) -> TenantId | None: ...


class NsipsUser(Protocol):
    """NSIPS の主体解決に必要なユーザーの最小契約。"""

    @property
    def id(self) -> UserId: ...

    @property
    def affiliation(self) -> NsipsUserAffiliation: ...

    def is_active_at(self, as_of: AwareDatetime) -> bool: ...


@dataclass(frozen=True, slots=True)
class NsipsActorContext:
    """NSIPS 操作の主体解決結果（法人と操作者）。"""

    user: NsipsUser
    tenant_id: TenantId


class NsipsUserRepository(Protocol):
    """NSIPS の主体解決に必要なユーザーの最小契約。"""

    def get_by_id(self, user_id: UserId) -> NsipsUser | None: ...


class NsipsTenantAccessRepository(Protocol):
    """NSIPS の認可に必要な法人アクセスの最小契約。"""

    def get_store_access_record(self, store_id: StoreId) -> NsipsStoreRecord | None: ...

    def store_access_mode(self, record: NsipsStoreRecord) -> StoreAccessModeLiteral: ...

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> NsipsPermission | None: ...


class NsipsUnitOfWork(Protocol):
    """取込台帳と薬歴受付への反映を同じトランザクションで確定する境界。"""

    @property
    def nsips_import_files(self) -> NsipsImportFileRepository: ...

    @property
    def care_receptions(self) -> NsipsCareReceptionGateway: ...

    @property
    def tenant_access(self) -> NsipsTenantAccessRepository: ...

    @property
    def users(self) -> NsipsUserRepository: ...

    def commit(self) -> None: ...

    def nested_transaction(self) -> AbstractContextManager[None]: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


type NsipsUnitOfWorkFactory = Callable[[], NsipsUnitOfWork]
