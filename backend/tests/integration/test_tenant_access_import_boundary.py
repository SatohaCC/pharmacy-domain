"""Issue #910: tenant_access → 他コンテキスト直接 import 6 対の是正境界と最後の法人管理者保護の検証。

集約元 #881（auth Domain 非 ID 3 対）/ #882（staff Application 非契約 1 対）/
#883（staff Domain 非 ID 1 対）/ #884（store Domain 非 ID 1 対）。
"""

from __future__ import annotations

import ast
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.foundation.errors import ApplicationConflictError
from app.application.tenant_access.service import ensure_not_last_active_corporation_admin
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_TENANT_ACCESS_DIR = _BACKEND_ROOT / "app" / "application" / "tenant_access"
_CONTRACT_NAME = (
    "Application tenant_access context may only import identifiers and public contracts "
    "from other contexts"
)

# Issue #910 で是正対象の 6 モジュール対（import 元 → import 先）。
_TARGET_PAIRS: tuple[tuple[str, str], ...] = (
    ("app.application.tenant_access.ports", "app.domain.auth.entities"),
    ("app.application.tenant_access.service", "app.domain.auth.entities"),
    ("app.application.tenant_access.service", "app.domain.auth.value_objects"),
    ("app.application.tenant_access.service", "app.application.staff.ports"),
    ("app.application.tenant_access.service", "app.domain.staff.entities"),
    ("app.application.tenant_access.service", "app.domain.store.value_objects"),
)


def _direct_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def test_tenant_access_has_no_direct_cross_context_imports() -> None:
    """対象 6 対の直接 import が tenant_access 配下に残っていない（AC-01）。"""
    for importer, imported in _TARGET_PAIRS:
        module_file = _TENANT_ACCESS_DIR / f"{importer.rsplit('.', 1)[-1]}.py"
        assert imported not in _direct_imports(module_file), (
            f"{importer} が {imported} を直接 import している"
        )


def test_tenant_access_exemptions_are_removed() -> None:
    """対象 6 対の免除行が pyproject.toml から削除されている（AC-02）。"""
    document = tomllib.loads((_BACKEND_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contracts = document["tool"]["importlinter"]["contracts"]
    matched = [contract for contract in contracts if contract.get("name") == _CONTRACT_NAME]
    assert len(matched) == 1
    ignore_imports = matched[0].get("ignore_imports", [])
    for importer, imported in _TARGET_PAIRS:
        assert f"{importer} -> {imported}" not in ignore_imports


_NOW = AwareDatetime(datetime(2026, 12, 29, 12, 0, tzinfo=UTC))
_TENANT_ID = TenantId("tenant-1")
_OTHER_TENANT_ID = TenantId("tenant-2")
_TARGET_ID = UserId("user-target")
_OTHER_ID = UserId("user-other")


@dataclass(frozen=True)
class _FakeUser:
    id: UserId
    active: bool = True

    def is_active_at(self, as_of: AwareDatetime) -> bool:
        return self.active


@dataclass(frozen=True)
class _FakeRole:
    user_id: UserId
    role: str
    scope: SimpleNamespace


def _role(user_id: UserId, role: str, tenant_id: TenantId = _TENANT_ID) -> _FakeRole:
    return _FakeRole(
        user_id=user_id,
        role=role,
        scope=SimpleNamespace(scope_type="tenant", tenant_id=tenant_id),
    )


class _FakeUnitOfWork:
    """最後の法人管理者保護が使う最小 Port（list_tenant_users / list_active_for_users）の Fake。"""

    def __init__(self, users: tuple[_FakeUser, ...], roles: tuple[_FakeRole, ...]) -> None:
        self._users = users
        self._roles = roles
        self.tenant_access = SimpleNamespace(list_tenant_users=lambda tenant_id: self._users)
        self.role_assignments = SimpleNamespace(
            list_active_for_users=lambda user_ids, now: tuple(
                role for role in self._roles if role.user_id in user_ids
            )
        )


def _ensure(uow: _FakeUnitOfWork) -> None:
    ensure_not_last_active_corporation_admin(
        uow,  # type: ignore[arg-type]
        _TENANT_ID,
        _TARGET_ID,
        _NOW,
        message="最後の有効な法人管理者は変更できません。",
    )


def test_last_admin_guard_passes_when_other_active_admin_exists() -> None:
    uow = _FakeUnitOfWork(
        users=(_FakeUser(_TARGET_ID), _FakeUser(_OTHER_ID)),
        roles=(_role(_TARGET_ID, "tenant_admin"), _role(_OTHER_ID, "tenant_admin")),
    )
    _ensure(uow)


@pytest.mark.parametrize(
    "users,roles",
    [
        # 対象のみが法人管理者
        ((_FakeUser(_TARGET_ID),), (_role(_TARGET_ID, "tenant_admin"),)),
        # 他の法人管理者はいるが利用停止中・期限切れ（is_active_at が False）
        (
            (_FakeUser(_TARGET_ID), _FakeUser(_OTHER_ID, active=False)),
            (_role(_TARGET_ID, "tenant_admin"), _role(_OTHER_ID, "tenant_admin")),
        ),
        # 他者は法人一般者（閲覧専用）のみ
        (
            (_FakeUser(_TARGET_ID), _FakeUser(_OTHER_ID)),
            (_role(_TARGET_ID, "tenant_admin"), _role(_OTHER_ID, "tenant_viewer")),
        ),
        # 他者の法人管理者ロールは別法人のスコープ
        (
            (_FakeUser(_TARGET_ID), _FakeUser(_OTHER_ID)),
            (
                _role(_TARGET_ID, "tenant_admin"),
                _role(_OTHER_ID, "tenant_admin", _OTHER_TENANT_ID),
            ),
        ),
    ],
)
def test_last_admin_guard_rejects_without_other_active_admin(
    users: tuple[_FakeUser, ...], roles: tuple[_FakeRole, ...]
) -> None:
    with pytest.raises(ApplicationConflictError) as exc_info:
        _ensure(_FakeUnitOfWork(users=users, roles=roles))
    assert exc_info.value.code == "LAST_CORPORATION_ADMIN_PROTECTED"
    assert exc_info.value.message == "最後の有効な法人管理者は変更できません。"
