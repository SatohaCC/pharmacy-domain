"""Issue #974: 処方マトリクスの取得途中で確定済み受付が減っても KeyError(500) にならない回帰テスト。

リポジトリの応答が呼び出し間（または件数取得と行取得の間）で変化する同時実行を模し、
総件数・表示列・直前回が一貫したスナップショット（安全側クランプ済み）で返ることを固定する。
"""

from collections.abc import Sequence
from contextlib import AbstractContextManager, nullcontext
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Self, cast

from app.application.medication_history.ports import (
    PRESCRIPTION_MATRIX_OFFSET_CAP,
    MedicationHistoryPermission,
    MedicationHistoryRepository,
    MedicationHistoryStoreRecord,
    MedicationHistoryTenantAccessRepository,
)
from app.application.medication_history.service import MedicationHistoryService
from app.application.tenant_access.contracts import StoreAccessModeLiteral
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import CareEvent
from app.domain.medication_history.identifiers import CareEventId, CarePatientId
from app.domain.medication_history.value_objects import (
    ClinicalProfile,
    MedicationEntry,
    NsipsChangePolicy,
    ResolvedCareSettings,
)
from app.domain.store.identifiers import StoreId

_TENANT = TenantId("tenant-1")
_STORE = StoreId("store-1")
_PATIENT = CarePatientId("patient-1")
_USER_ID = UserId("user-1")
_PATIENT_REF = "pat_000000000001"


class _StubAffiliation:
    """宣言契約（scope_type / tenant_id）だけを持つ所属スタブ。"""

    def __init__(self, scope_type: str, tenant_id: TenantId | None) -> None:
        self.scope_type = scope_type
        self.tenant_id = tenant_id


class _StubUser:
    """宣言契約（id / affiliation / is_active_at）だけを持つユーザースタブ。"""

    def __init__(self, user_id: UserId, affiliation: _StubAffiliation) -> None:
        self.id = user_id
        self.affiliation = affiliation

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        return True


class _StubRoleAssignment:
    """宣言契約（role / scope）だけを持つロール付与スタブ。"""

    def __init__(self, role: str, scope: _StubAffiliation) -> None:
        self.role = role
        self.scope = scope


class _StubRoleAssignmentRepository:
    def __init__(self, roles: Sequence[_StubRoleAssignment]) -> None:
        self._roles = roles

    def list_active_for_user(
        self, user_id: UserId, now: AwareDatetime
    ) -> Sequence[_StubRoleAssignment]:
        return self._roles


class _StubStoreRecord:
    @property
    def store_id(self) -> StoreId:
        return _STORE

    @property
    def tenant_id(self) -> TenantId:
        return _TENANT

    @property
    def name(self) -> str:
        return "テスト薬局"

    @property
    def brand_name(self) -> str | None:
        return None

    @property
    def business_status(self) -> str:
        return "active"

    @property
    def closed_store_view_enabled(self) -> bool:
        return False

    @property
    def system_input_status(self) -> str:
        return "active"


class _StubPermission:
    def __init__(self, store_id: StoreId, operation: str) -> None:
        self.store_id = store_id
        self.operation = operation

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        return True


class _StubTenantAccessRepository:
    """処方マトリクス取得に必要な読み取りだけを返すスタブ。"""

    def __init__(self) -> None:
        self._record = _StubStoreRecord()
        self._permission = _StubPermission(_STORE, "medication_history_read")

    def get_store_access_record(self, store_id: StoreId) -> MedicationHistoryStoreRecord | None:
        return self._record if store_id == _STORE else None

    def list_tenant_stores(self, tenant_id: TenantId) -> tuple[MedicationHistoryStoreRecord, ...]:
        return (self._record,)

    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]:
        return {_STORE.value: "テスト薬局"}

    def store_access_mode(self, record: MedicationHistoryStoreRecord) -> StoreAccessModeLiteral:
        return "full"

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> MedicationHistoryPermission | None:
        return self._permission

    def list_active_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[MedicationHistoryPermission, ...]:
        return (self._permission,)

    def list_active_store_admins_for_user(self, tenant_id: TenantId, user_id: UserId) -> tuple:
        return ()

    def add_comprehensive_audit_log(self, log: object) -> None:
        return None


class _StubUserRepository:
    def __init__(self, user: _StubUser) -> None:
        self._user = user

    def get_by_id(self, user_id: UserId) -> _StubUser | None:
        return self._user if self._user.id == user_id else None


def _confirmed_event(chron_index: int) -> CareEvent:
    """時系列順の1回分（chron_index=0 が最古）に相当する確定済み受付を用意する。"""
    occurred = AwareDatetime(datetime(2026, 1, 1, 9, 0, tzinfo=UTC) + timedelta(days=chron_index))
    return CareEvent(
        id=CareEventId(f"ev-{chron_index}"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        store_id=_STORE,
        event_type_id="prescription",
        event_type_name="処方箋受付",
        occurred_at=occurred,
        created_at=occurred,
        created_by=_USER_ID,
        settings=ResolvedCareSettings(None, None, (), NsipsChangePolicy.REOPEN),
        version=3,
        confirmed_by=_USER_ID,
        confirmed_at=AwareDatetime(occurred.value + timedelta(minutes=10)),
        public_ref=f"cev-{chron_index}",
        dispensed_medications=(
            MedicationEntry(
                brand_name="連続薬A",
                dosage="朝食後",
                dose_per_time=f"{chron_index}錠",
                frequency_per_day="1回",
                days="7日",
            ),
        ),
    )


def _boundary_event(index: int) -> CareEvent:
    """int 境界付近の添字でも組み立てられるよう、日付を固定した確定済み受付を用意する。"""
    occurred = AwareDatetime(datetime(2026, 1, 1, 9, 0, tzinfo=UTC))
    return CareEvent(
        id=CareEventId(f"ev-boundary-{index}"),
        tenant_id=_TENANT,
        patient_id=_PATIENT,
        store_id=_STORE,
        event_type_id="prescription",
        event_type_name="処方箋受付",
        occurred_at=occurred,
        created_at=occurred,
        created_by=_USER_ID,
        settings=ResolvedCareSettings(None, None, (), NsipsChangePolicy.REOPEN),
        version=3,
        confirmed_by=_USER_ID,
        confirmed_at=AwareDatetime(occurred.value + timedelta(minutes=10)),
        public_ref=f"cev-boundary-{index}",
        dispensed_medications=(
            MedicationEntry(
                brand_name="連続薬A",
                dosage="朝食後",
                dose_per_time=f"{index}錠",
                frequency_per_day="1回",
                days="7日",
            ),
        ),
    )


class _ShrinkingMatrixRepository:
    """最新順の確定済み受付一覧を保持し、取得途中の同時増減を模すリポジトリスタブ。"""

    def __init__(
        self,
        events_newest_first: list[CareEvent],
        *,
        shrink_after_first_call: bool = False,
        shrink_before_rows: bool = False,
        grow_before_rows_event: CareEvent | None = None,
    ) -> None:
        self._events = list(events_newest_first)
        self._shrink_after_first_call = shrink_after_first_call
        self._shrink_before_rows = shrink_before_rows
        self._grow_before_rows_event = grow_before_rows_event
        self._call_count = 0
        # 巨大 offset 時に全履歴を要求していないことを検証するための記録。
        self.confirmed_event_requests: list[tuple[int | None, int]] = []
        self.matrix_window_requests: list[int] = []
        self.matrix_window_returned_counts: list[int] = []

    def get_profile_by_public_ref(
        self, tenant_id: TenantId, public_ref: str
    ) -> tuple[CarePatientId, ClinicalProfile]:
        profile = ClinicalProfile(allergies=(), adverse_reactions=(), public_ref=_PATIENT_REF)
        return _PATIENT, profile

    def count_all_events_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int:
        return len(self._events)

    def list_confirmed_actual_events(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        limit: int | None = 50,
        offset: int = 0,
    ) -> tuple[tuple[CareEvent, ...], int]:
        self._call_count += 1
        self.confirmed_event_requests.append((limit, offset))
        total_count = len(self._events)
        if self._shrink_before_rows and self._call_count == 1:
            # 件数取得後に行取得へ進む前に最古の確定済み受付が取り消された状態。
            self._events.pop()
        if self._grow_before_rows_event is not None and self._call_count == 1:
            # 件数取得後に行取得へ進む前に新しい確定済み受付が先頭へ入った状態。
            self._events.insert(0, self._grow_before_rows_event)
        if limit is None:
            sliced = tuple(self._events[offset:])
        else:
            sliced = tuple(self._events[offset : offset + limit])
        if self._shrink_after_first_call and self._call_count == 1:
            # 初回取得の直後に最古の確定済み受付が取り消された状態。
            self._events.pop()
        return sliced, total_count

    def list_prescription_matrix_window(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        requested_offset: int,
    ) -> tuple[tuple[tuple[int, CareEvent], ...], int]:
        """単一スナップショットで総件数と必要添字だけを返す本番リポジトリ相当の応答を模す。"""
        self._call_count += 1
        self.matrix_window_requests.append(requested_offset)
        reported_total = len(self._events)
        if self._shrink_before_rows and self._call_count == 1:
            # 件数取得後に最古が消えた不整合応答（総件数 > 実在する先頭からの行）を模す。
            self._events.pop()
            indexed = tuple(enumerate(self._events))
            self.matrix_window_returned_counts.append(len(indexed))
            return indexed, reported_total
        if self._grow_before_rows_event is not None and self._call_count == 1:
            # 件数3取得後に新しい確定済み受付が入り、行だけ4件になる不整合応答を模す。
            self._events.insert(0, self._grow_before_rows_event)
            indexed = tuple(enumerate(self._events))
            self.matrix_window_returned_counts.append(len(indexed))
            return indexed, reported_total
        snapshot = list(self._events)
        total_count = len(snapshot)
        # 実 SQL と同じ共有上限で丸めてから有効 offset を確定する。
        bounded_offset = min(max(requested_offset, 0), PRESCRIPTION_MATRIX_OFFSET_CAP)
        effective_offset = min(bounded_offset, max(0, total_count - 3)) if total_count else 0
        needed = {0, 1, effective_offset + 1, effective_offset + 2, effective_offset + 3}
        indexed = tuple((index, snapshot[index]) for index in sorted(needed) if index < total_count)
        self.matrix_window_returned_counts.append(len(indexed))
        if self._shrink_after_first_call and self._call_count == 1:
            # 取得完了後に最古の確定済み受付が取り消された状態（返したスナップショットは不変）。
            self._events.pop()
        return indexed, total_count

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"処方マトリクス取得では呼ばないリポジトリ操作: {name}")


class _IntBoundaryMatrixRepository(_ShrinkingMatrixRepository):
    """総件数が int 上限を超える境界で実 SQL が返す窓だけを再現するスタブ。"""

    _TOTAL = 2_147_483_652

    def __init__(self) -> None:
        self.matrix_window_requests: list[int] = []

    def count_all_events_for_patient(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...] | None = None,
    ) -> int:
        return self._TOTAL

    def list_prescription_matrix_window(
        self,
        tenant_id: TenantId,
        patient_id: CarePatientId,
        visible_stores: tuple[StoreId, ...],
        *,
        actual_until: AwareDatetime,
        requested_offset: int,
    ) -> tuple[tuple[tuple[int, CareEvent], ...], int]:
        """共有上限で丸めた有効 offset の窓（最新2件＋遡行先最大3件）を SQL 相当で返す。"""
        self.matrix_window_requests.append(requested_offset)
        bounded_offset = min(max(requested_offset, 0), PRESCRIPTION_MATRIX_OFFSET_CAP)
        effective_offset = min(bounded_offset, self._TOTAL - 3)
        indices = sorted(
            index
            for index in {0, 1, effective_offset + 1, effective_offset + 2, effective_offset + 3}
            if index < self._TOTAL
        )
        return tuple((index, _boundary_event(index)) for index in indices), self._TOTAL


class _StubUnitOfWork:
    """MedicationHistoryUnitOfWork の宣言契約だけを満たす最小実装。"""

    def __init__(self, medication_history: _ShrinkingMatrixRepository) -> None:
        affiliation = _StubAffiliation("tenant", _TENANT)
        self._users = _StubUserRepository(_StubUser(_USER_ID, affiliation))
        self._role_assignments = _StubRoleAssignmentRepository(
            [_StubRoleAssignment("tenant_admin", affiliation)]
        )
        self._tenant_access = _StubTenantAccessRepository()
        self._medication_history = medication_history

    @property
    def medication_history(self) -> MedicationHistoryRepository:
        return cast(MedicationHistoryRepository, self._medication_history)

    @property
    def tenant_access(self) -> MedicationHistoryTenantAccessRepository:
        return self._tenant_access

    @property
    def users(self) -> _StubUserRepository:
        return self._users

    @property
    def role_assignments(self) -> _StubRoleAssignmentRepository:
        return self._role_assignments

    def has_active_insurance_pharmacist_qualification(
        self, tenant_id: TenantId, user_id: UserId, now: AwareDatetime
    ) -> bool:
        return False

    def commit(self) -> None:
        return None

    def nested_transaction(self) -> AbstractContextManager[None]:
        return nullcontext()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None


class _FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 1, 15, 9, 0, tzinfo=UTC)


class _FixedIdGenerator:
    def new_id(self) -> str:
        return "stub-id"


def _service(unit: _StubUnitOfWork) -> MedicationHistoryService:
    def factory() -> _StubUnitOfWork:
        return unit

    return MedicationHistoryService(factory, _FixedClock(), _FixedIdGenerator())


def _newest_first_six() -> list[CareEvent]:
    return [_confirmed_event(index) for index in range(5, -1, -1)]


def _newest_first(count: int) -> list[CareEvent]:
    return [_confirmed_event(index) for index in range(count - 1, -1, -1)]


def test_prescription_matrix_when_receptions_shrink_between_repository_calls() -> None:
    # 準備: 確定済み受付6件を最新順に保持し、初回取得直後の6件→5件減少を模す。
    unit = _StubUnitOfWork(
        _ShrinkingMatrixRepository(_newest_first_six(), shrink_after_first_call=True)
    )
    service = _service(unit)

    # 操作: 最古を表示する offset=3 でマトリクスを取得する（旧実装では KeyError: 5）。
    view = service.get_patient_prescription_matrix(
        _USER_ID.value, _TENANT.value, _STORE.value, _PATIENT_REF, offset=3
    )

    # 検証: 取得開始時点のスナップショット（6件・offset=3）として一貫して返る。
    assert view.total_confirmed_count == 6
    assert view.offset == 3
    assert view.has_older is False
    assert view.has_newer is True
    assert [column.event_ref for column in view.columns] == ["cev-0", "cev-1", "cev-5"]
    assert [column.is_latest for column in view.columns] == [False, False, True]
    cells = view.groups[0].rows[0].cells
    leftmost = cells[0]
    middle = cells[1]
    latest = cells[2]
    assert leftmost is not None and middle is not None and latest is not None
    assert leftmost.previous is None
    assert middle.previous is not None and middle.previous.dose_per_time == "0錠"
    assert latest.previous is not None and latest.previous.dose_per_time == "4錠"


def test_prescription_matrix_clamps_offset_when_repository_count_and_rows_diverge() -> None:
    # 準備: 件数取得後に最古の確定済み受付が消え、総件数6・行5件という応答のずれを模す。
    unit = _StubUnitOfWork(_ShrinkingMatrixRepository(_newest_first_six(), shrink_before_rows=True))
    service = _service(unit)

    # 操作: 最古を表示する offset=3 でマトリクスを取得する（旧実装では KeyError: 5）。
    view = service.get_patient_prescription_matrix(
        _USER_ID.value, _TENANT.value, _STORE.value, _PATIENT_REF, offset=3
    )

    # 検証: 実件数5件に合わせて offset が安全側（5-3=2）へ補正され、列が一貫して返る。
    assert view.total_confirmed_count == 5
    assert view.offset == 2
    assert view.has_older is False
    assert view.has_newer is True
    assert [column.event_ref for column in view.columns] == ["cev-1", "cev-2", "cev-5"]
    assert [column.is_latest for column in view.columns] == [False, False, True]


def test_prescription_matrix_when_receptions_grow_between_count_and_rows() -> None:
    # 準備: 件数は3件だが行取得前に新しい確定済み受付が先頭へ入り4件になる不整合を模す。
    repository = _ShrinkingMatrixRepository(
        _newest_first(3), grow_before_rows_event=_confirmed_event(3)
    )
    service = _service(_StubUnitOfWork(repository))

    # 操作: 最新側を表示する offset=0 で取得する。
    # （旧実装では総件数3・has_older=False のまま4件目を直前回に使った）
    view = service.get_patient_prescription_matrix(
        _USER_ID.value, _TENANT.value, _STORE.value, _PATIENT_REF, offset=0
    )

    # 検証: 実在する4件と一貫する総件数・遡行可否・直前回で返る。
    assert view.total_confirmed_count == 4
    assert view.offset == 0
    assert view.has_older is True
    assert view.has_newer is False
    assert [column.event_ref for column in view.columns] == ["cev-1", "cev-2", "cev-3"]
    assert [column.is_latest for column in view.columns] == [False, False, True]
    cells = view.groups[0].rows[0].cells
    leftmost = cells[0]
    middle = cells[1]
    latest = cells[2]
    assert leftmost is not None and middle is not None and latest is not None
    assert leftmost.previous is not None and leftmost.previous.dose_per_time == "0錠"
    assert middle.previous is not None and middle.previous.dose_per_time == "1錠"
    assert latest.previous is not None and latest.previous.dose_per_time == "2錠"


def test_prescription_matrix_huge_offset_fetches_only_newest_two_and_selected_previous_three() -> (
    None
):
    # 準備: 確定済み受付20件を保持し、総件数を超える巨大な offset を渡す。
    repository = _ShrinkingMatrixRepository(_newest_first(20))
    service = _service(_StubUnitOfWork(repository))

    # 操作: 巨大な offset で取得する（旧実装では offset+4 件を上限として全履歴を要求した）。
    view = service.get_patient_prescription_matrix(
        _USER_ID.value, _TENANT.value, _STORE.value, _PATIENT_REF, offset=10**12
    )

    # 検証: 最古側へクランプされつつ、リポジトリへは最新2件＋遡行先3件分の範囲しか要求していない。
    assert view.total_confirmed_count == 20
    assert view.offset == 17
    assert view.has_older is False
    assert view.has_newer is True
    assert [column.event_ref for column in view.columns] == ["cev-0", "cev-1", "cev-19"]
    assert repository.matrix_window_requests == [10**12]
    assert repository.matrix_window_returned_counts == [4]
    assert repository.confirmed_event_requests == []


def test_prescription_matrix_at_int_offset_boundary_can_step_to_oldest_window() -> None:
    # 準備: 可視件数 2_147_483_652・最古窓の offset は 2_147_483_649。
    # 旧 int32 上限 2_147_483_647 では has_older=True のまま次要求が同じ窓へ
    # 丸められ遷移がループし、最古窓へも届かなかった。
    repository = _IntBoundaryMatrixRepository()
    service = _service(_StubUnitOfWork(repository))

    # 操作: 旧 int32 上限の offset で取得する。
    at_int_cap = service.get_patient_prescription_matrix(
        _USER_ID.value, _TENANT.value, _STORE.value, _PATIENT_REF, offset=2_147_483_647
    )

    # 検証: 総件数は縮まず、次へ進める窓として一貫して返る。
    assert at_int_cap.total_confirmed_count == 2_147_483_652
    assert at_int_cap.offset == 2_147_483_647
    assert at_int_cap.has_older is True
    assert at_int_cap.has_newer is True
    assert [column.event_ref for column in at_int_cap.columns] == [
        "cev-boundary-2147483649",
        "cev-boundary-2147483648",
        "cev-boundary-0",
    ]
    cells = at_int_cap.groups[0].rows[0].cells
    leftmost = cells[0]
    assert leftmost is not None and leftmost.previous is not None
    assert leftmost.previous.dose_per_time == "2147483650錠"

    # 操作: フロントエンドと同じく応答 offset+1 で次の古い窓を要求する。
    next_older = service.get_patient_prescription_matrix(
        _USER_ID.value,
        _TENANT.value,
        _STORE.value,
        _PATIENT_REF,
        offset=at_int_cap.offset + 1,
    )

    # 検証: 同じ窓へ丸め直されず、1つ古い窓へ進む。
    assert next_older.total_confirmed_count == 2_147_483_652
    assert next_older.offset == at_int_cap.offset + 1
    assert next_older.has_older is True
    assert next_older.has_newer is True
    assert [column.event_ref for column in next_older.columns] == [
        "cev-boundary-2147483650",
        "cev-boundary-2147483649",
        "cev-boundary-0",
    ]
    assert [column.event_ref for column in next_older.columns] != [
        column.event_ref for column in at_int_cap.columns
    ]

    # 操作: さらに offset+1 で最古窓を要求する。
    oldest = service.get_patient_prescription_matrix(
        _USER_ID.value,
        _TENANT.value,
        _STORE.value,
        _PATIENT_REF,
        offset=next_older.offset + 1,
    )

    # 検証: 最古窓へ到達し、古い側への遷移は止まる。
    assert oldest.total_confirmed_count == 2_147_483_652
    assert oldest.offset == 2_147_483_649
    assert oldest.has_older is False
    assert oldest.has_newer is True
    assert [column.event_ref for column in oldest.columns] == [
        "cev-boundary-2147483651",
        "cev-boundary-2147483650",
        "cev-boundary-0",
    ]
    oldest_leftmost = oldest.groups[0].rows[0].cells[0]
    assert oldest_leftmost is not None and oldest_leftmost.previous is None

    # 操作: 最古窓から offset-1 で新しい窓へ戻る。
    back_newer = service.get_patient_prescription_matrix(
        _USER_ID.value,
        _TENANT.value,
        _STORE.value,
        _PATIENT_REF,
        offset=oldest.offset - 1,
    )

    # 検証: 新しい側への遷移も別の窓へ戻り、古い側へ再び進める。
    assert back_newer.offset == next_older.offset
    assert back_newer.has_older is True
    assert back_newer.has_newer is True
    assert [column.event_ref for column in back_newer.columns] == [
        column.event_ref for column in next_older.columns
    ]
    assert repository.matrix_window_requests == [
        2_147_483_647,
        2_147_483_648,
        2_147_483_649,
        2_147_483_648,
    ]
