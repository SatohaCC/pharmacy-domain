"""Issue #861: corporate → store（Domain 非 ID 4 対）の import 境界是正および回帰保護テスト。"""

from __future__ import annotations

import copy
import importlib.util
import re
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import cast

import grimp
import importlinter.configuration
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck
from sqlalchemy import Engine, text

from app.application.auth.contracts import AuthPrincipal
from app.application.store.commands import StoreCommandService
from app.infrastructure.clock import SystemClock, Uuid4Generator
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.persistence.store_unit_of_work import SqlAlchemyStoreUnitOfWorkFactory
from app.main import create_app
from app.presentation.dependencies import get_current_auth_principal, get_store_commands
from tests.sqlite_template import prepare_head_sqlite_db

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_CORPORATE_CONTRACT_NAME = (
    "Application corporate context may only import identifiers and public contracts "
    "from other contexts"
)
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

# 合併テストで店舗 ID 順（辞書順）を決定的にする固定店舗 ID: prior < early < later。
_STORE_PRIOR_ID = "00000000-0000-4000-8000-000000000001"
_STORE_EARLY_ID = "00000000-0000-4000-8000-000000000002"
_STORE_LATER_ID = "00000000-0000-4000-8000-000000000003"

# Issue #861 で是正対象の 4 モジュール対（corporate → store Domain 非 ID）。
_ISSUE_861_TARGET_PAIRS: tuple[tuple[str, str], ...] = (
    ("app.application.corporate.ports", "app.domain.store.repositories"),
    ("app.application.corporate.reimbursement_master_ports", "app.domain.store.repositories"),
    ("app.application.corporate.succession_service", "app.domain.store.exceptions"),
    ("app.application.corporate.succession_service", "app.domain.store.value_objects"),
)

# Issue #861 着手時点で corporate 契約に存在していた #861 以外の追跡免除（#858〜#860）。
# 将来これらが解消されて減少するのは許容し、新規免除の追加（すり替え）のみを禁止する。
_PREEXISTING_NON_861_CORPORATE_EXEMPTIONS: frozenset[str] = frozenset(
    {
        "app.application.corporate.reimbursement_master_service -> app.application.auth.ports",
        "app.application.corporate.reimbursement_master_ports -> app.domain.auth.repositories",
        "app.application.corporate.reimbursement_master_service -> app.domain.auth.value_objects",
    }
)


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter が受け取る文字列表現へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_corporate_contract_config() -> tuple[dict[str, object], dict[str, object]]:
    """backend/pyproject.toml からセッション設定と corporate 契約定義を読み込む。"""
    raw_document: object = tomllib.loads(_PYPROJECT_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw_document, dict)
    tool_section = raw_document.get("tool")
    assert isinstance(tool_section, dict)
    importlinter_section = tool_section.get("importlinter")
    assert isinstance(importlinter_section, dict)
    raw_contracts = importlinter_section.get("contracts")
    assert isinstance(raw_contracts, list)

    session_options: dict[str, object] = {
        str(key): _normalize_option_value(value)
        for key, value in importlinter_section.items()
        if key != "contracts"
    }
    if "root_packages" not in session_options:
        root_package = session_options.pop("root_package", None)
        assert isinstance(root_package, str)
        session_options["root_packages"] = [root_package]

    matched = [
        {str(key): value for key, value in item.items()}
        for item in raw_contracts
        if isinstance(item, dict) and item.get("name") == _CORPORATE_CONTRACT_NAME
    ]
    assert len(matched) == 1, f"corporate 契約が 1 件見つかりません: {len(matched)} 件"
    return session_options, matched[0]


def _build_forbidden_contract(
    session_options: dict[str, object],
    contract_config: dict[str, object],
) -> ForbiddenContract:
    """TOML 契約定義から ForbiddenContract 実体を生成する。"""
    contract_name = contract_config.get("name")
    assert isinstance(contract_name, str)
    contract_options: dict[str, object] = {
        key: _normalize_option_value(value)
        for key, value in contract_config.items()
        if key not in {"name", "type", "id"}
    }
    return ForbiddenContract(
        name=contract_name,
        session_options=dict(session_options),
        contract_options=contract_options,
    )


def _extract_invalid_edges(result: ContractCheck) -> set[tuple[str, str]]:
    """ContractCheck.metadata['invalid_chains'] から違反エッジ (importer, imported) を抽出する。"""
    raw_invalid_chains = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_invalid_chains, list)

    edges: set[tuple[str, str]] = set()
    for chain_group in raw_invalid_chains:
        if not isinstance(chain_group, dict):
            continue
        chains = chain_group.get("chains", [])
        if not isinstance(chains, list):
            continue
        for chain in chains:
            if not isinstance(chain, list):
                continue
            for link in chain:
                if not isinstance(link, dict):
                    continue
                importer = link.get("importer")
                imported = link.get("imported")
                if isinstance(importer, str) and isinstance(imported, str):
                    edges.add((importer, imported))
    return edges


def _is_structural_allowance(expr: str) -> bool:
    """identifiers / contracts の公開境界を示す構造許可式か判定する。"""
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.[a-z_]+)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_corporate_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から corporate 契約の生テキストブロックを抽出する。"""
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(pyproject_text)
        chunk = pyproject_text[start:end]
        first_line_end = chunk.find("\n") + 1
        next_section = re.search(
            r"(?m)^[ \t]*\[(?![ \t]*\[tool\.importlinter\.contracts\]\])",
            chunk[first_line_end:],
        )
        if next_section is not None:
            chunk = chunk[: first_line_end + next_section.start()]
        if f'name = "{_CORPORATE_CONTRACT_NAME}"' in chunk:
            return chunk
    raise AssertionError("pyproject.toml から corporate 契約ブロックを抽出できませんでした。")


def _load_checker_function() -> Callable[[str, Path, grimp.ImportGraph], list[str]]:
    """scripts/backend/check-application-import-contracts.py の検査関数を動的ロードする。"""
    script_path = _REPO_ROOT / "scripts" / "backend" / "check-application-import-contracts.py"
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_861", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    checker_fn = getattr(module, "check_application_import_contracts", None)
    assert callable(checker_fn)
    return cast(Callable[[str, Path, grimp.ImportGraph], list[str]], checker_fn)


def _with_retained_corporate_exemption(
    pyproject_text: str,
    importer: str,
    imported: str,
) -> str:
    """corporate 契約の ignore_imports に対象免除行を残した pyproject テキストを返す。"""
    entry = f"{importer} -> {imported}"
    lines = pyproject_text.splitlines(keepends=True)
    contract_name_line = f'name = "{_CORPORATE_CONTRACT_NAME}"'
    name_index = next(
        (index for index, line in enumerate(lines) if line.strip() == contract_name_line),
        None,
    )
    assert name_index is not None
    ignores_index = next(
        (
            index
            for index in range(name_index + 1, len(lines))
            if re.match(r"\s*ignore_imports\s*=\s*\[", lines[index])
        ),
        None,
    )
    assert ignores_index is not None
    closing_index = next(
        (
            index
            for index in range(ignores_index + 1, len(lines))
            if lines[index].strip().startswith("]")
        ),
        None,
    )
    assert closing_index is not None
    already_present = any(
        entry in lines[index] for index in range(ignores_index + 1, closing_index)
    )
    if not already_present:
        lines.insert(closing_index, f'    "{entry}", # #861 陳腐化検証用\n')
    return "".join(lines)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_corporate_application_has_no_direct_store_domain_non_id_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: corporate から app.domain.store 非 ID への直接 import が 0 件。"""
    remaining_target_pairs = [
        (importer, imported)
        for importer, imported in _ISSUE_861_TARGET_PAIRS
        if app_import_graph.direct_import_exists(importer=importer, imported=imported)
    ]
    assert remaining_target_pairs == [], (
        f"Issue #861 対象の直接 import が残存しています: {remaining_target_pairs}"
    )

    cross_store_non_id_imports: list[tuple[str, str]] = []
    corporate_modules = sorted(
        module
        for module in app_import_graph.modules
        if module.startswith("app.application.corporate")
    )
    for importer in corporate_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported == "app.domain.store" or (
                imported.startswith("app.domain.store.")
                and imported != "app.domain.store.identifiers"
            ):
                cross_store_non_id_imports.append((importer, imported))

    assert cross_store_non_id_imports == [], (
        "app.application.corporate 配下に app.domain.store 非 ID への直接 import が残っています: "
        f"{cross_store_non_id_imports}"
    )


def test_pyproject_removes_issue_861_exemptions_without_adding_new_exemptions() -> None:
    """AC-02 / INV-C1: #861 の 4 免除行が削除され、新規免除のすり替え追加もない。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contract_config = _load_corporate_contract_config()
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignore_strings = [str(item) for item in raw_ignores]
    strict_exemptions = {expr for expr in ignore_strings if not _is_structural_allowance(expr)}

    target_expressions = {
        f"{importer} -> {imported}" for importer, imported in _ISSUE_861_TARGET_PAIRS
    }
    remaining_targets = sorted(strict_exemptions & target_expressions)
    assert remaining_targets == [], (
        f"pyproject.toml に Issue #861 の免除行が残存しています: {remaining_targets}"
    )

    store_domain_exemptions = sorted(
        expr
        for expr in strict_exemptions
        if "-> app.domain.store" in expr and not expr.endswith("-> app.domain.store.identifiers")
    )
    assert store_domain_exemptions == [], (
        f"corporate 契約に store Domain 非 ID への免除が残存しています: {store_domain_exemptions}"
    )

    unexpected_new_exemptions = sorted(
        strict_exemptions - _PREEXISTING_NON_861_CORPORATE_EXEMPTIONS
    )
    assert unexpected_new_exemptions == [], (
        f"corporate 契約に新しい直接 import 免除が追加されています: {unexpected_new_exemptions}"
    )

    raw_block = _extract_corporate_contract_raw_block(pyproject_text)
    assert not re.search(r"#861(?![0-9A-Za-z_])", raw_block), (
        "pyproject.toml の corporate 契約ブロックに #861 の追跡コメントが残存しています。"
    )


def test_corporate_importlinter_contract_passes_without_store_domain_non_id_exemptions(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: store 非 ID 免除なしで corporate の import-linter 契約を通過する。"""
    session_options, contract_config = _load_corporate_contract_config()
    stripped_config = dict(contract_config)
    raw_ignores = stripped_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    stripped_config["ignore_imports"] = [
        str(item)
        for item in raw_ignores
        if _is_structural_allowance(str(item)) or "-> app.domain.store" not in str(item)
    ]

    contract = _build_forbidden_contract(session_options, stripped_config)
    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "store Domain 非 ID 免除を除いた corporate 契約が現行グラフで違反しました: "
        f"{sorted(_extract_invalid_edges(result))}"
    )


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_861_TARGET_PAIRS)
def test_falsification_reintroducing_issue_861_import_fails_corporate_contract(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 対象 4 対のいずれかを再導入すると実契約が違反として失敗する。"""
    session_options, contract_config = _load_corporate_contract_config()
    contract = _build_forbidden_contract(session_options, contract_config)
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=importer, imported=imported)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        f"{importer} -> {imported} の再導入が現行 corporate 契約で拒否されませんでした"
        "（pyproject.toml に免除が残っている可能性があります）。"
    )
    assert (importer, imported) in _extract_invalid_edges(result)


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_861_TARGET_PAIRS)
def test_falsification_retaining_issue_861_exemption_is_detected_as_stale_by_checker_script(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-02 / INV-T1: 対象 4 対の免除を pyproject.toml に残すと検査スクリプトが stale 検出する。"""
    checker = _load_checker_function()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    mutated_text = _with_retained_corporate_exemption(pyproject_text, importer, imported)
    application_dir = _BACKEND_ROOT / "app" / "application"

    violations = checker(mutated_text, application_dir, copy.deepcopy(app_import_graph))

    assert any(
        "stale" in violation and importer in violation and imported in violation
        for violation in violations
    ), (
        f"{importer} -> {imported} の免除残存が stale exemption として検出されませんでした"
        f"（直接 import が残存している可能性があります）: {violations}"
    )


def _vendor_principal() -> AuthPrincipal:
    """ベンダー管理者の認証プリンシパルを返す。"""
    return AuthPrincipal(
        user_id="vendor-1",
        email="admin@vendor.example.com",
        display_name="システム管理者",
        scope_type="vendor",
        tenant_id=None,
        roles=("vendor_admin",),
    )


def _tenant_principal(user_id: str, tenant_id: str) -> AuthPrincipal:
    """法人管理者の認証プリンシパルを返す。"""
    return AuthPrincipal(
        user_id=user_id,
        email=f"{user_id}@example.com",
        display_name="法人管理者",
        scope_type="tenant",
        tenant_id=tenant_id,
        roles=("tenant_admin",),
    )


def _create_seeded_client(tmp_path: Path, db_filename: str) -> tuple[FastAPI, TestClient]:
    """テスト用の独立 SQLite DB とベンダーユーザーを準備して FastAPI と TestClient を返す。"""
    db_path = tmp_path / db_filename
    prepare_head_sqlite_db(db_path)
    seed_engine = create_app_engine(str(db_path))
    try:
        with seed_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES ('vendor-1', 'admin@vendor.example.com', NULL, '管理者', "
                    "'vendor', NULL, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                )
            )
    finally:
        seed_engine.dispose()
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal
    return app, TestClient(app, headers=_HEADERS)


def _register_corporation(client: TestClient, name: str) -> str:
    """テスト用の法人を登録して ID を返す。"""
    response = client.post(
        "/api/corporations",
        json={
            "category": "corporation",
            "name": name,
            "representative_name": f"{name}代表",
            "valid_from": "2025-01-01",
        },
    )
    assert response.status_code == 201, response.text
    return cast(str, response.json()["id"])


class _FixedNextStoreIdGenerator:
    """供給された店舗 ID を次回発行として返し、残りは実物 UUID 生成へ委譲する。"""

    def __init__(self) -> None:
        self._delegate = Uuid4Generator()
        self._pending_store_id: str | None = None

    def supply_next_store_id(self, store_id: str) -> None:
        """次の店舗登録で発行される店舗 ID を固定値で供給する。"""
        assert self._pending_store_id is None
        self._pending_store_id = store_id

    def new_id(self) -> str:
        """固定店舗 ID が供給されていればそれを、なければ UUID を返す。"""
        if self._pending_store_id is not None:
            store_id = self._pending_store_id
            self._pending_store_id = None
            return store_id
        return self._delegate.new_id()


def _override_store_commands_with_fixed_ids(
    app: FastAPI,
    db_path: Path,
) -> tuple[_FixedNextStoreIdGenerator, Engine]:
    """店舗登録へ固定 ID を供給できるよう StoreCommandService の依存を差し替える。"""
    generator = _FixedNextStoreIdGenerator()
    engine = create_app_engine(str(db_path))
    service = StoreCommandService(
        uow_factory=SqlAlchemyStoreUnitOfWorkFactory(engine),
        clock=SystemClock(),
        id_generator=generator,
    )
    app.dependency_overrides[get_store_commands] = lambda: service
    return generator, engine


def _register_store(
    client: TestClient,
    corporation_id: str,
    name: str,
    *,
    effective_from: str,
    store_id: str | None = None,
    store_id_generator: _FixedNextStoreIdGenerator | None = None,
) -> str:
    """テスト用の店舗を登録して ID を返す。固定 ID 指定時は生成器へ事前に供給する。"""
    brand = client.post(
        f"/api/corporations/{corporation_id}/store-brands",
        json={"name": f"{name}屋号"},
    )
    assert brand.status_code == 201, brand.text
    if store_id is not None:
        assert store_id_generator is not None
        store_id_generator.supply_next_store_id(store_id)
    store = client.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": name,
            "corporation_id": corporation_id,
            "business_status": "open",
            "effective_from": effective_from,
        },
    )
    assert store.status_code == 201, store.text
    registered_id = cast(str, store.json()["id"])
    if store_id is not None:
        assert registered_id == store_id
    return registered_id


def _store_corporation_periods(client: TestClient, store_id: str) -> list[dict[str, object]]:
    """店舗の所属法人履歴を返す。"""
    response = client.get(f"/api/stores/{store_id}/corporations")
    assert response.status_code == 200, response.text
    return cast(list[dict[str, object]], response.json())


def test_merge_corporation_preserves_store_transfer_audit_atomicity_and_error_contracts(
    tmp_path: Path,
) -> None:
    """AC-03: 合併時の店舗切替で認可・原子ロールバック・例外コード・監査伝播が不変である。"""
    db_filename = "merge_store_boundary.db"
    app, client = _create_seeded_client(tmp_path, db_filename)
    fixed_store_ids, store_engine = _override_store_commands_with_fixed_ids(
        app, tmp_path / db_filename
    )
    with client:
        parent_id = _register_corporation(client, "合併存続法人")
        child_id = _register_corporation(client, "合併消滅法人")
        other_id = _register_corporation(client, "経由法人")
        store_early = _register_store(
            client,
            child_id,
            "先行店舗",
            effective_from="2025-06-01",
            store_id=_STORE_EARLY_ID,
            store_id_generator=fixed_store_ids,
        )
        # 合併時の店舗切替は店舗 ID 順に処理されるため、404 ケースでは切替可能な先行店舗が
        # 失敗する後発店舗より先に処理されるよう、固定店舗 ID で ID 順序を保証する。
        store_later = _register_store(
            client,
            child_id,
            "後発店舗",
            effective_from="2025-08-01",
            store_id=_STORE_LATER_ID,
            store_id_generator=fixed_store_ids,
        )
        assert store_early < store_later

        # 認可境界: 法人管理者による合併確定は 403 で拒否され、状態は変わらない。
        app.dependency_overrides[get_current_auth_principal] = lambda: _tenant_principal(
            "tenant-admin-1", child_id
        )
        denied = client.post(
            f"/api/corporations/{child_id}/merge",
            json={
                "surviving_corporation_id": parent_id,
                "effective_date": "2025-10-01",
                "evidence": "権限外合併試行",
            },
        )
        assert denied.status_code == 403, denied.text
        app.dependency_overrides[get_current_auth_principal] = _vendor_principal

        # 店舗の効力日不整合（get_at が None）は 404 STORE_NOT_FOUND かつ全体ロールバック。
        # 先行店舗は後発店舗より ID 順で先に切替済みのはずのため、失敗後に所属と履歴が
        # 試行前へ巻き戻ることを検証する（処理順を固定しないと巻き戻しを検出できない）。
        early_periods_before_404 = _store_corporation_periods(client, store_early)
        later_periods_before_404 = _store_corporation_periods(client, store_later)
        missing_at_date = client.post(
            f"/api/corporations/{child_id}/merge",
            json={
                "surviving_corporation_id": parent_id,
                "effective_date": "2025-07-01",
                "evidence": "後発店舗開始前の合併試行",
            },
        )
        assert missing_at_date.status_code == 404, missing_at_date.text
        assert missing_at_date.json()["code"] == "STORE_NOT_FOUND"
        assert client.get(f"/api/corporations/{child_id}").json()["status"] == "active"
        assert client.get(f"/api/stores/{store_early}").json()["corporation_id"] == child_id
        assert client.get(f"/api/stores/{store_later}").json()["corporation_id"] == child_id
        assert _store_corporation_periods(client, store_early) == early_periods_before_404
        assert _store_corporation_periods(client, store_later) == later_periods_before_404

        # 既存の所属法人切替より前の効力日は 422 で拒否され、全体ロールバックされる。
        moved_out = client.patch(
            f"/api/stores/{store_early}/corporation",
            json={
                "corporation_id": other_id,
                "effective_date": "2025-07-15",
                "evidence": "一時移管",
            },
        )
        assert moved_out.status_code == 200, moved_out.text
        moved_back = client.patch(
            f"/api/stores/{store_early}/corporation",
            json={
                "corporation_id": child_id,
                "effective_date": "2025-09-01",
                "evidence": "再移管",
            },
        )
        assert moved_back.status_code == 200, moved_back.text

        # 422 ケースでは失敗する先行店舗より ID 順で先に切替可能な店舗を処理させるため、
        # ID が先行店舗より小さい店舗を用意する。この店舗が先に切替済みのはずであり、
        # 失敗後に所属と履歴が試行前へ巻き戻ることを検証する。
        store_prior = _register_store(
            client,
            child_id,
            "先行切替店舗",
            effective_from="2025-08-01",
            store_id=_STORE_PRIOR_ID,
            store_id_generator=fixed_store_ids,
        )
        assert store_prior < store_early < store_later
        prior_periods_before_422 = _store_corporation_periods(client, store_prior)
        early_periods_before_422 = _store_corporation_periods(client, store_early)

        retroactive_merge = client.post(
            f"/api/corporations/{child_id}/merge",
            json={
                "surviving_corporation_id": parent_id,
                "effective_date": "2025-08-15",
                "evidence": "切替順逆転の合併試行",
            },
        )
        assert retroactive_merge.status_code == 422, retroactive_merge.text
        assert client.get(f"/api/corporations/{child_id}").json()["status"] == "active"
        assert client.get(f"/api/stores/{store_early}").json()["corporation_id"] == child_id
        assert client.get(f"/api/stores/{store_later}").json()["corporation_id"] == child_id
        assert client.get(f"/api/stores/{store_prior}").json()["corporation_id"] == child_id
        assert _store_corporation_periods(client, store_prior) == prior_periods_before_422
        assert _store_corporation_periods(client, store_early) == early_periods_before_422

        # 正常系: 全店舗とも存続法人へ切替わり、根拠と記録者が店舗所属法人履歴へ伝播する。
        merged = client.post(
            f"/api/corporations/{child_id}/merge",
            json={
                "surviving_corporation_id": parent_id,
                "effective_date": "2025-10-01",
                "evidence": "合併契約書（監査検証）",
            },
        )
        assert merged.status_code == 200, merged.text
        assert merged.json()["status"] == "merged_out"

        for store_id in (store_early, store_later, store_prior):
            store_resp = client.get(f"/api/stores/{store_id}")
            assert store_resp.status_code == 200, store_resp.text
            assert store_resp.json()["corporation_id"] == parent_id

            periods_resp = client.get(f"/api/stores/{store_id}/corporations")
            assert periods_resp.status_code == 200, periods_resp.text
            latest_period = periods_resp.json()[-1]
            assert latest_period["corporation_id"] == parent_id
            assert latest_period["valid_from"] == "2025-10-01"
            assert latest_period["valid_to"] is None
            assert latest_period["evidence"] == "合併契約書（監査検証）"
            assert latest_period["recorded_by"] == "vendor-1"
    store_engine.dispose()


def test_reimbursement_master_rollout_resolves_multi_corp_stores_and_rolls_back_missing_store(
    tmp_path: Path,
) -> None:
    """AC-03: 算定用マスタ配信の複数法人店舗解決・不存在店舗ロールバック・認可が不変である。"""
    app, client = _create_seeded_client(tmp_path, "rollout_store_boundary.db")
    base = "/api/vendor/reimbursement-master-rollouts"
    with client:
        corp_a = _register_corporation(client, "配信法人A")
        corp_b = _register_corporation(client, "配信法人B")
        store_a = _register_store(client, corp_a, "配信店舗A", effective_from="2025-01-01")
        store_b = _register_store(client, corp_b, "配信店舗B", effective_from="2025-01-01")

        # 複数法人の店舗を指定した配信で各店舗の所属法人 ID が正しく記録される。
        created = client.post(
            base,
            json={
                "kind": "drug_price",
                "version": "2025-04",
                "region": "東京都",
                "effective_date": "2025-04-01",
                "store_ids": [store_a, store_b],
                "source_reference": "薬価基準収載資料",
                "evidence": "配信元資料確認済み",
            },
        )
        assert created.status_code == 201, created.text
        by_store = {item["store_id"]: item for item in created.json()["store_applications"]}
        assert set(by_store) == {store_a, store_b}
        assert by_store[store_a]["corporation_id"] == corp_a
        assert by_store[store_b]["corporation_id"] == corp_b

        # 実在店舗と不存在店舗が混在する場合は 404 で全体ロールバックし、配信版は増えない。
        partial_missing = client.post(
            base,
            json={
                "kind": "drug_price",
                "version": "2025-10",
                "region": "大阪府",
                "effective_date": "2025-10-01",
                "store_ids": [store_a, "store-does-not-exist"],
                "source_reference": "薬価基準収載資料",
                "evidence": "不存在店舗混在テスト",
            },
        )
        assert partial_missing.status_code == 404, partial_missing.text
        listed = client.get(base)
        assert listed.status_code == 200, listed.text
        assert len(listed.json()["items"]) == 1

        # 認可境界: 法人管理者は配信登録を 403 で拒否される。
        app.dependency_overrides[get_current_auth_principal] = lambda: _tenant_principal(
            "tenant-admin-1", corp_a
        )
        denied = client.post(
            base,
            json={
                "kind": "drug_price",
                "version": "2026-04",
                "region": "神奈川県",
                "effective_date": "2026-04-01",
                "store_ids": [store_a],
                "source_reference": "薬価基準収載資料",
                "evidence": "権限外配信試行",
            },
        )
        assert denied.status_code == 403, denied.text


# Issue #860 で是正対象のモジュール対（corporate → store Application 非契約）。
_ISSUE_860_TARGET_PAIR: tuple[str, str] = (
    "app.application.corporate.reimbursement_master_service",
    "app.application.store.mappers",
)
_ISSUE_860_TARGET_PAIRS: tuple[tuple[str, str], ...] = (_ISSUE_860_TARGET_PAIR,)


def test_corporate_application_has_no_direct_store_mappers_import(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: corporate から store 非契約モジュールへの直接 import が 0 件。"""
    importer, imported = _ISSUE_860_TARGET_PAIR
    assert not app_import_graph.direct_import_exists(importer=importer, imported=imported), (
        f"Issue #860 対象の直接 import が残存しています: {importer} -> {imported}"
    )

    cross_store_non_contract_imports: list[tuple[str, str]] = []
    corporate_modules = sorted(
        module
        for module in app_import_graph.modules
        if module.startswith("app.application.corporate")
    )
    for corporate_module in corporate_modules:
        for direct_import in sorted(
            app_import_graph.find_modules_directly_imported_by(corporate_module)
        ):
            if direct_import == "app.application.store" or (
                direct_import.startswith("app.application.store.")
                and direct_import != "app.application.store.contracts"
                and not direct_import.startswith("app.application.store.contracts.")
            ):
                cross_store_non_contract_imports.append((corporate_module, direct_import))

    assert cross_store_non_contract_imports == [], (
        "app.application.corporate 配下に app.application.store 非契約への直接 import が"
        f"残っています: {cross_store_non_contract_imports}"
    )


def test_pyproject_removes_issue_860_exemption() -> None:
    """AC-02 / INV-C1: #860 の免除行と追跡コメントが削除されている。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contract_config = _load_corporate_contract_config()
    raw_ignores = contract_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    ignore_strings = [str(item) for item in raw_ignores]
    strict_exemptions = {expr for expr in ignore_strings if not _is_structural_allowance(expr)}

    importer, imported = _ISSUE_860_TARGET_PAIR
    assert f"{importer} -> {imported}" not in strict_exemptions, (
        f"pyproject.toml に Issue #860 の免除行が残存しています: {importer} -> {imported}"
    )

    raw_block = _extract_corporate_contract_raw_block(pyproject_text)
    assert not re.search(r"#860(?![0-9A-Za-z_])", raw_block), (
        "pyproject.toml の corporate 契約ブロックに #860 の追跡コメントが残存しています。"
    )


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_860_TARGET_PAIRS)
def test_falsification_reintroducing_issue_860_import_fails_corporate_contract(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 対象 import を再導入すると実契約が違反として失敗する。"""
    session_options, contract_config = _load_corporate_contract_config()
    contract = _build_forbidden_contract(session_options, contract_config)
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=importer, imported=imported)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        f"{importer} -> {imported} の再導入が現行 corporate 契約で拒否されませんでした"
        "（pyproject.toml に免除が残っている可能性があります）。"
    )
    assert (importer, imported) in _extract_invalid_edges(result)


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_860_TARGET_PAIRS)
def test_falsification_retaining_issue_860_exemption_is_detected_as_stale(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-02 / INV-T1: 対象免除を pyproject.toml に残すと検査スクリプトが stale 検出する。"""
    checker = _load_checker_function()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    mutated_text = _with_retained_corporate_exemption(pyproject_text, importer, imported)
    application_dir = _BACKEND_ROOT / "app" / "application"

    violations = checker(mutated_text, application_dir, copy.deepcopy(app_import_graph))

    assert any(
        "stale" in violation and importer in violation and imported in violation
        for violation in violations
    ), (
        f"{importer} -> {imported} の免除残存が stale exemption として検出されませんでした"
        f"（直接 import が残存している可能性があります）: {violations}"
    )

@pytest.mark.parametrize(("importer", "imported"), _ISSUE_860_TARGET_PAIRS)
def test_falsification_retaining_issue_860_exemption_is_detected_as_stale(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-02 / INV-T1: 対象免除を pyproject.toml に残すと検査スクリプトが stale 検出する。"""
    checker = _load_checker_function()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    mutated_text = _with_retained_corporate_exemption(pyproject_text, importer, imported)
    application_dir = _BACKEND_ROOT / "app" / "application"

    violations = checker(mutated_text, application_dir, copy.deepcopy(app_import_graph))
    stale_violations = [
        violation
        for violation in violations
        if "stale" in violation and importer in violation and imported in violation
    ]

    assert len(stale_violations) == 1, (
        f"{importer} -> {imported} の免除残存が stale exemption として検出されませんでした"
        f"（直接 import が残存している可能性があります）: {violations}"
    )
