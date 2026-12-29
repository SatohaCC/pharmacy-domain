"""Issue #866: 薬歴Portの宣言契約だけで主体解決・認可判定が動作する検証テスト。

fakeは MedicationHistoryUnitOfWork の宣言契約（users の id・is_active_at・affiliation、
role_assignments.list_active_for_user、tenant_access.list_active_store_admins_for_user）
だけを満たす最小実装とし、実User・実RoleAssignment・実StoreAdminGrantは使わない。
宣言契約を満たす実装で MedicationHistoryService の操作開始（_operation）と
認可区分の判定が AttributeError なく動作することを示す。
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from types import TracebackType
from typing import Self, cast

import pytest

from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.medication_history.ports import (
    MedicationHistoryPermission,
    MedicationHistoryRepository,
    MedicationHistoryStoreRecord,
    MedicationHistoryTenantAccessRepository,
)
from app.application.medication_history.reception import (
    ImportedReception,
    ParsedNsipsCsv,
)
from app.application.medication_history.service import MedicationHistoryService
from app.application.tenant_access.contracts import StoreAccessModeLiteral
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_TENANT = TenantId("tenant-1")
_OTHER_TENANT = TenantId("tenant-2")
_STORE = StoreId("store-1")
_USER_ID = UserId("user-1")
_STORE_NAMES = {_STORE.value: "テスト薬局"}


class _StubAffiliation:
    """宣言契約（scope_type / tenant_id）だけを持つ所属スタブ。"""

    def __init__(self, scope_type: str, tenant_id: TenantId | None) -> None:
        self.scope_type = scope_type
        self.tenant_id = tenant_id


class _StubUser:
    """宣言契約（id / affiliation / is_active_at）だけを持つユーザースタブ。"""

    def __init__(
        self,
        user_id: UserId,
        affiliation: _StubAffiliation,
        *,
        active: bool = True,
    ) -> None:
        self.id = user_id
        self.affiliation = affiliation
        self._active = active

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        return self._active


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


class _StubStoreAdminGrant:
    """宣言契約（store_id）だけを持つ店舗管理者付与スタブ。"""

    def __init__(self, store_id: StoreId) -> None:
        self.store_id = store_id


class _StubTenantAccessRepository:
    """薬歴の法人アクセス契約の最小スタブ。主体解決に必要な読み取りだけを返す。"""

    def __init__(self, store_admins: Sequence[_StubStoreAdminGrant]) -> None:
        self._store_admins = store_admins

    def get_store_access_record(self, store_id: StoreId) -> MedicationHistoryStoreRecord | None:
        return None

    def list_tenant_stores(self, tenant_id: TenantId) -> tuple[MedicationHistoryStoreRecord, ...]:
        return ()

    def list_tenant_store_names(self, tenant_id: TenantId) -> dict[str, str]:
        return dict(_STORE_NAMES)

    def store_access_mode(
        self, record: MedicationHistoryStoreRecord
    ) -> StoreAccessModeLiteral:
        return "full"

    def get_active_permission(
        self,
        tenant_id: TenantId,
        user_id: UserId,
        operation: str,
        store_id: StoreId | None,
    ) -> MedicationHistoryPermission | None:
        return None

    def list_active_permissions_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[MedicationHistoryPermission, ...]:
        return ()

    def list_active_store_admins_for_user(
        self, tenant_id: TenantId, user_id: UserId
    ) -> tuple[_StubStoreAdminGrant, ...]:
        return tuple(self._store_admins)

    def add_comprehensive_audit_log(self, log: object) -> None:
        raise AssertionError("主体解決テストでは監査ログを追加しない。")


class _StubUserRepository:
    def __init__(self, user: _StubUser | None) -> None:
        self._user = user

    def get_by_id(self, user_id: UserId) -> _StubUser | None:
        if self._user is not None and self._user.id == user_id:
            return self._user
        return None


class _UnusedMedicationHistoryRepository:
    """主体解決では未使用のため、呼び出されたら即座に失敗する。"""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"主体解決テストでは薬歴リポジトリを呼ばない: {name}")


class _StubUnitOfWork:
    """MedicationHistoryUnitOfWork の宣言契約だけを満たす最小実装。"""

    def __init__(
        self,
        user: _StubUser | None,
        roles: Sequence[_StubRoleAssignment],
        store_admins: Sequence[_StubStoreAdminGrant],
    ) -> None:
        self._users = _StubUserRepository(user)
        self._role_assignments = _StubRoleAssignmentRepository(roles)
        self._tenant_access = _StubTenantAccessRepository(store_admins)

    @property
    def medication_history(self) -> MedicationHistoryRepository:
        return cast(MedicationHistoryRepository, _UnusedMedicationHistoryRepository())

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


class _UnusedReceptionParser:
    def parse(self, payload: str) -> ImportedReception:
        raise AssertionError("主体解決テストでは受付パーサーを呼ばない。")


class _UnusedNsipsCsvParser:
    def parse(self, payload: str) -> ParsedNsipsCsv:
        raise AssertionError("主体解決テストではCSVパーサーを呼ばない。")


def _tenant_affiliation(tenant_id: TenantId) -> _StubAffiliation:
    return _StubAffiliation("tenant", tenant_id)


def _service(unit: _StubUnitOfWork) -> MedicationHistoryService:
    def factory() -> _StubUnitOfWork:
        return unit

    return MedicationHistoryService(
        factory,
        _FixedClock(),
        _FixedIdGenerator(),
        _UnusedReceptionParser(),
        _UnusedNsipsCsvParser(),
    )


def test_corp_admin_actor_resolves_from_declared_contract_only() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _tenant_affiliation(_TENANT)),
        roles=[_StubRoleAssignment("tenant_admin", _tenant_affiliation(_TENANT))],
        store_admins=[],
    )
    service = _service(unit)

    with service._operation(_USER_ID.value, _TENANT.value) as (_uow, ctx, _now):
        assert ctx.user.id == _USER_ID
        assert ctx.tenant_id == _TENANT
        assert ctx.is_corp_admin is True
        assert ctx.is_corp_viewer is False
        assert ctx.managed_store_ids == frozenset()
        assert ctx.admin_tier == "corporation_admin"


def test_store_admin_actor_gets_managed_store_ids() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _tenant_affiliation(_TENANT)),
        roles=[],
        store_admins=[_StubStoreAdminGrant(_STORE)],
    )
    service = _service(unit)

    with service._operation(_USER_ID.value, _TENANT.value) as (_uow, ctx, _now):
        assert ctx.is_corp_admin is False
        assert ctx.managed_store_ids == frozenset({_STORE.value})
        assert ctx.admin_tier == "store_admin"


def test_plain_user_resolves_as_store_user() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _tenant_affiliation(_TENANT)),
        roles=[],
        store_admins=[],
    )
    service = _service(unit)

    with service._operation(_USER_ID.value, _TENANT.value) as (_uow, ctx, _now):
        assert ctx.is_corp_admin is False
        assert ctx.is_corp_viewer is False
        assert ctx.managed_store_ids == frozenset()
        assert ctx.admin_tier == "store_user"


def test_inactive_actor_is_denied() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _tenant_affiliation(_TENANT), active=False),
        roles=[_StubRoleAssignment("tenant_admin", _tenant_affiliation(_TENANT))],
        store_admins=[],
    )
    service = _service(unit)

    with (
        pytest.raises(ApplicationAuthorizationError),
        service._operation(_USER_ID.value, _TENANT.value),
    ):
        pass


def test_other_tenant_actor_is_denied() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _tenant_affiliation(_OTHER_TENANT)),
        roles=[_StubRoleAssignment("tenant_admin", _tenant_affiliation(_OTHER_TENANT))],
        store_admins=[],
    )
    service = _service(unit)

    with (
        pytest.raises(ApplicationAuthorizationError),
        service._operation(_USER_ID.value, _TENANT.value),
    ):
        pass


def test_vendor_scoped_actor_is_denied() -> None:
    unit = _StubUnitOfWork(
        user=_StubUser(_USER_ID, _StubAffiliation("vendor", None)),
        roles=[],
        store_admins=[],
    )
    service = _service(unit)

    with (
        pytest.raises(ApplicationAuthorizationError),
        service._operation(_USER_ID.value, _TENANT.value),
    ):
        pass


def test_missing_actor_is_denied() -> None:
    unit = _StubUnitOfWork(user=None, roles=[], store_admins=[])
    service = _service(unit)

    with (
        pytest.raises(ApplicationAuthorizationError),
        service._operation(_USER_ID.value, _TENANT.value),
    ):
        pass
