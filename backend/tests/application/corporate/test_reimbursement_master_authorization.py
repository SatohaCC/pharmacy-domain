"""Issue #905 / INV-A1: 算定用マスタ配信のベンダー認可判定が Port 化後も不変であること。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from types import TracebackType

import pytest

from app.application.corporate.contracts import (
    ListReimbursementMasterRolloutsQuery,
    RegisterReimbursementMasterRolloutInput,
)
from app.application.corporate.reimbursement_master_ports import (
    AuditedRollout,
    AuditedStoreApplication,
)
from app.application.corporate.reimbursement_master_service import (
    ReimbursementMasterRolloutService,
)
from app.application.foundation.errors import ApplicationAuthorizationError
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import (
    CorporationId,
    ReimbursementMasterRolloutId,
)
from app.domain.corporate.value_objects import ReimbursementMasterKind
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_NOW = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _FakeAffiliation:
    scope_type: str
    tenant_id: TenantId | None = None


@dataclass(frozen=True, slots=True)
class _FakeActor:
    affiliation: _FakeAffiliation
    active: bool = True

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        return self.active


_VENDOR_ACTOR = _FakeActor(affiliation=_FakeAffiliation(scope_type="vendor"))
_TENANT_ACTOR = _FakeActor(
    affiliation=_FakeAffiliation(scope_type="tenant", tenant_id=TenantId("corp-1"))
)
_INACTIVE_VENDOR_ACTOR = _FakeActor(
    affiliation=_FakeAffiliation(scope_type="vendor"),
    active=False,
)
# AuthScope の不変条件では生じないが、旧判定（AuthScope.vendor() との等値）との
# 等価性を固定するため、vendor かつ tenant_id ありも拒否対象として含める。
_VENDOR_WITH_TENANT_ACTOR = _FakeActor(
    affiliation=_FakeAffiliation(scope_type="vendor", tenant_id=TenantId("corp-1"))
)


class _FakeReadGateway:
    """参照系認可ゲートウェイの Fake。"""

    def __init__(self, actor: _FakeActor | None) -> None:
        self._actor = actor

    def get_user(self, user_id: str) -> _FakeActor | None:
        return self._actor


class _FakeActorRepository:
    """書込系主体解決リポジトリの Fake。"""

    def __init__(self, actor: _FakeActor | None) -> None:
        self._actor = actor

    def get_by_id(self, user_id: UserId) -> _FakeActor | None:
        return self._actor


class _FakeRollouts:
    def add(self, rollout: object, *, recorded_by: str | None, evidence: str | None = None) -> None:
        raise AssertionError("認可拒否時に配信版を保存してはならない")

    def get(self, rollout_id: ReimbursementMasterRolloutId) -> None:
        return None

    def list_all(self) -> tuple[()]:
        return ()


class _FakeApplications:
    def append(self, item: object, *, recorded_by: str | None) -> None:
        raise AssertionError("認可拒否時に適用記録を保存してはならない")

    def get(self, application_id: object) -> None:
        return None


class _FakeUnitOfWork:
    """認可判定だけを検証する Unit of Work の Fake。"""

    def __init__(self, actor: _FakeActor | None) -> None:
        self._users = _FakeActorRepository(actor)
        self.committed = False

    @property
    def rollouts(self) -> _FakeRollouts:
        return _FakeRollouts()

    @property
    def applications(self) -> _FakeApplications:
        return _FakeApplications()

    def get_store_corporation_id(self, store_id: StoreId) -> CorporationId | None:
        return CorporationId("corp-1")

    @property
    def users(self) -> _FakeActorRepository:
        return self._users

    def add_audit_log(self, **kwargs: object) -> None:
        raise AssertionError("認可拒否時に監査ログを追記してはならない")

    def commit(self) -> None:
        self.committed = True

    def __enter__(self) -> _FakeUnitOfWork:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None


class _FakeQueries:
    def get_rollout(self, rollout_id: ReimbursementMasterRolloutId) -> AuditedRollout | None:
        return None

    def list_rollouts(self) -> tuple[AuditedRollout, ...]:
        return ()

    def list_rollouts_filtered(
        self, *, kind: ReimbursementMasterKind | None, region: str | None
    ) -> tuple[AuditedRollout, ...]:
        return ()

    def list_applications_for_rollout(
        self, rollout_id: ReimbursementMasterRolloutId
    ) -> tuple[AuditedStoreApplication, ...]:
        return ()

    def list_applications_for_rollouts(
        self, rollout_ids: tuple[ReimbursementMasterRolloutId, ...]
    ) -> tuple[AuditedStoreApplication, ...]:
        return ()


class _FakeClock:
    def now(self) -> datetime:
        return _NOW


class _FakeIdGenerator:
    def __init__(self) -> None:
        self._count = 0

    def new_id(self) -> str:
        self._count += 1
        return f"00000000-0000-4000-8000-{self._count:012d}"


def _service(actor: _FakeActor | None) -> tuple[ReimbursementMasterRolloutService, _FakeUnitOfWork]:
    uow = _FakeUnitOfWork(actor)
    service = ReimbursementMasterRolloutService(
        uow_factory=lambda: uow,
        queries=_FakeQueries(),
        read_gateway=_FakeReadGateway(actor),
        clock=_FakeClock(),
        id_generator=_FakeIdGenerator(),
    )
    return service, uow


def _register_input() -> RegisterReimbursementMasterRolloutInput:
    return RegisterReimbursementMasterRolloutInput(
        kind="drug_price",
        version="2026-04",
        region="東京都",
        effective_date=date(2026, 4, 1),
        store_ids=("store-1",),
    )


def test_active_vendor_actor_can_list_rollouts() -> None:
    """AC-03 / INV-A1: 有効なベンダー主体の参照は従来どおり許可される。"""
    service, _ = _service(_VENDOR_ACTOR)

    result = service.list_rollouts(
        ListReimbursementMasterRolloutsQuery(),
        actor_user_id="vendor-1",
        scope_type="vendor",
        tenant_id=None,
    )

    assert result == ()


@pytest.mark.parametrize(
    "actor",
    [_TENANT_ACTOR, _INACTIVE_VENDOR_ACTOR, _VENDOR_WITH_TENANT_ACTOR, None],
)
def test_non_vendor_or_inactive_actor_cannot_list_rollouts(
    actor: _FakeActor | None,
) -> None:
    """AC-03 / INV-A1: 非ベンダー・無効・不存在主体の参照は従来どおり拒否される。"""
    service, _ = _service(actor)

    with pytest.raises(ApplicationAuthorizationError):
        service.list_rollouts(
            ListReimbursementMasterRolloutsQuery(),
            actor_user_id="actor-1",
            scope_type="vendor",
            tenant_id=None,
        )


def test_tenant_scope_type_cannot_list_rollouts_even_for_vendor_actor() -> None:
    """AC-03 / INV-A1: scope_type が vendor でない参照は主体によらず拒否される。"""
    service, _ = _service(_VENDOR_ACTOR)

    with pytest.raises(ApplicationAuthorizationError):
        service.list_rollouts(
            ListReimbursementMasterRolloutsQuery(),
            actor_user_id="vendor-1",
            scope_type="tenant",
            tenant_id="corp-1",
        )


@pytest.mark.parametrize(
    "actor",
    [_TENANT_ACTOR, _INACTIVE_VENDOR_ACTOR, _VENDOR_WITH_TENANT_ACTOR, None],
)
def test_non_vendor_or_inactive_actor_cannot_register_rollout(
    actor: _FakeActor | None,
) -> None:
    """AC-03 / INV-A1: 非ベンダー・無効・不存在主体の書込は保存・確定なしで拒否される。"""
    service, uow = _service(actor)

    with pytest.raises(ApplicationAuthorizationError):
        service.register_rollout(
            _register_input(),
            actor_user_id="actor-1",
            scope_type="vendor",
            tenant_id=None,
        )

    assert uow.committed is False


def test_tenant_scope_type_cannot_register_rollout_even_for_vendor_actor() -> None:
    """AC-03 / INV-A1: scope_type が vendor でない書込は保存・確定なしで拒否される。"""
    service, uow = _service(_VENDOR_ACTOR)

    with pytest.raises(ApplicationAuthorizationError):
        service.register_rollout(
            _register_input(),
            actor_user_id="vendor-1",
            scope_type="tenant",
            tenant_id="corp-1",
        )

    assert uow.committed is False
