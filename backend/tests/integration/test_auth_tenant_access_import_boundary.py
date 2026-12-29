"""Issue #904: auth -> tenant_access（Domain 非ID）import 境界是正の検証テスト。

対象は ``app.application.auth.ports -> app.domain.tenant_access.entities``
の 1 対（旧 #857）。auth 自コンテキストの最小契約 ``AuthStoreAdminGrant``
（Protocol）で置換し、免除なしで境界が保たれることを反証する。
"""

import tomllib
import typing
from collections.abc import Sequence
from pathlib import Path

import grimp
import importlinter.configuration
import pytest

import app.application.auth.ports as auth_ports
from app.domain.store.identifiers import StoreId

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"

_AUTH_SOURCE = "app.application.auth"
_TARGET_EXEMPTION_EXPR = "app.application.auth.ports -> app.domain.tenant_access.entities"
_TENANT_ACCESS_DOMAIN_ROOT = "app.domain.tenant_access"
_ALLOWED_TENANT_ACCESS_DOMAIN_MODULE = "app.domain.tenant_access.identifiers"


class _StubStoreAdminGrant:
    """宣言契約（store_id）だけを持つ店舗管理者付与スタブ。"""

    def __init__(self, store_id: StoreId) -> None:
        self.store_id = store_id


def _is_tenant_access_domain_non_identifier_module(module_name: str) -> bool:
    """app.domain.tenant_access 配下のうち identifiers 以外のモジュールか判定する。"""
    if module_name == _TENANT_ACCESS_DOMAIN_ROOT:
        return True
    return (
        module_name.startswith(f"{_TENANT_ACCESS_DOMAIN_ROOT}.")
        and module_name != _ALLOWED_TENANT_ACCESS_DOMAIN_MODULE
    )


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_auth_application_has_no_non_identifier_tenant_access_domain_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """TC-01 (AC-01 / INV-C1): auth Application 配下に tenant_access Domain 非ID import がない。"""
    auth_modules = sorted(
        module
        for module in app_import_graph.modules
        if module == _AUTH_SOURCE or module.startswith(f"{_AUTH_SOURCE}.")
    )
    assert auth_modules, f"{_AUTH_SOURCE} 配下のモジュールがグラフから検出されませんでした。"

    forbidden_edges = [
        (importer, imported)
        for importer in auth_modules
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer))
        if _is_tenant_access_domain_non_identifier_module(imported)
    ]

    assert forbidden_edges == [], (
        "app.application.auth 配下に app.domain.tenant_access の identifiers 以外への"
        f"直接 import が残存しています: {forbidden_edges}"
    )


def test_pyproject_removes_issue_857_exemption_from_auth_contract() -> None:
    """TC-02 (AC-02 / INV-C1): pyproject.toml の auth 契約から #857 免除が削除されている。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    document: object = tomllib.loads(pyproject_text)
    assert isinstance(document, dict)
    tool_section: object = document.get("tool")
    assert isinstance(tool_section, dict)
    importlinter_section: object = tool_section.get("importlinter")
    assert isinstance(importlinter_section, dict)
    raw_contracts: object = importlinter_section.get("contracts")
    assert isinstance(raw_contracts, list)

    auth_contracts = [
        contract
        for contract in raw_contracts
        if isinstance(contract, dict)
        and contract.get("type") == "forbidden"
        and contract.get("source_modules") == [_AUTH_SOURCE]
    ]
    assert len(auth_contracts) == 1, (
        f"source_modules=[{_AUTH_SOURCE!r}] を持つ Application 契約が "
        f"1 件定義されている必要があります（実測: {len(auth_contracts)} 件）。"
    )
    raw_ignores: object = auth_contracts[0].get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    remaining = [
        str(entry)
        for entry in raw_ignores
        if _is_tenant_access_domain_non_identifier_module(str(entry).split("->")[-1].strip())
    ]

    assert remaining == [], (
        "backend/pyproject.toml の auth 契約に tenant_access Domain 非ID免除が"
        f"残っています: {remaining}"
    )
    assert _TARGET_EXEMPTION_EXPR not in pyproject_text, "pyproject.toml に #857 免除式が残存。"
    assert "#857" not in pyproject_text, "pyproject.toml に #857 追跡コメントが残存。"


def test_authorization_read_gateway_returns_auth_owned_store_admin_contract() -> None:
    """TC-03 (AC-01 / AC-03): 認可読取 Port の戻り値が auth 所有の最小契約である。"""
    grant_contract: object = getattr(auth_ports, "AuthStoreAdminGrant", None)
    assert isinstance(grant_contract, type), (
        "app.application.auth.ports に AuthStoreAdminGrant（Protocol）が定義されていません。"
    )

    # 宣言契約（store_id）だけを持つスタブで契約が充足できること。
    stub = _StubStoreAdminGrant(StoreId("store-1"))
    assert stub.store_id == StoreId("store-1")

    get_hints = typing.get_type_hints(auth_ports.AuthorizationReadGateway.get_active_store_admin)
    assert typing.get_args(get_hints["return"]) == (grant_contract, type(None)), (
        "AuthorizationReadGateway.get_active_store_admin の戻り値は "
        f"AuthStoreAdminGrant | None である必要があります（実測: {get_hints['return']!r}）。"
    )
    list_hints = typing.get_type_hints(
        auth_ports.AuthorizationReadGateway.list_active_store_admins_for_user
    )
    assert typing.get_origin(list_hints["return"]) is Sequence
    assert typing.get_args(list_hints["return"]) == (grant_contract,), (
        "AuthorizationReadGateway.list_active_store_admins_for_user の戻り値は "
        f"Sequence[AuthStoreAdminGrant] である必要があります（実測: {list_hints['return']!r}）。"
    )
