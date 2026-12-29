"""Issue #860: corporate → store.mappers（Application 非契約）import 是正の検証テスト。"""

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
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain.contract import ContractCheck

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_ROOT.parent
_PYPROJECT_PATH = _BACKEND_ROOT / "pyproject.toml"
_CORPORATE_CONTRACT_NAME = (
    "Application corporate context may only import identifiers and public contracts "
    "from other contexts"
)
_TARGET_IMPORTER = "app.application.corporate.reimbursement_master_service"
_TARGET_IMPORTED = "app.application.store.mappers"
_TARGET_EXEMPTION_EXPR = f"{_TARGET_IMPORTER} -> {_TARGET_IMPORTED}"

# Issue #860 着手時点で corporate 契約に存在する他グループ（#858/#859）の個別免除。
# 他グループの是正で減ることは許容し、新規免除の追加のみを検出する。
_PREEXISTING_OTHER_CORPORATE_EXEMPTIONS: frozenset[str] = frozenset(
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
    """ContractCheck.metadata['invalid_chains'] から違反エッジを抽出する。"""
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
        "check_application_import_contracts_860", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    checker_fn = getattr(module, "check_application_import_contracts", None)
    assert callable(checker_fn)
    return cast(Callable[[str, Path, grimp.ImportGraph], list[str]], checker_fn)


def _with_retained_corporate_exemption(pyproject_text: str) -> str:
    """corporate 契約の ignore_imports に対象免除行を残した pyproject テキストを返す。"""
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
        _TARGET_EXEMPTION_EXPR in lines[index]
        for index in range(ignores_index + 1, closing_index)
    )
    if not already_present:
        lines.insert(closing_index, f'    "{_TARGET_EXEMPTION_EXPR}", # #860 陳腐化検証用\n')
    return "".join(lines)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_corporate_application_has_no_direct_store_non_contract_imports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: corporate から store 非契約モジュールへの直接 import が 0 件。"""
    assert not app_import_graph.direct_import_exists(
        importer=_TARGET_IMPORTER, imported=_TARGET_IMPORTED
    ), f"Issue #860 対象の直接 import が残存しています: {_TARGET_EXEMPTION_EXPR}"

    cross_store_non_contract_imports: list[tuple[str, str]] = []
    corporate_modules = sorted(
        module
        for module in app_import_graph.modules
        if module.startswith("app.application.corporate")
    )
    for importer in corporate_modules:
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if imported == "app.application.store" or (
                imported.startswith("app.application.store.")
                and imported != "app.application.store.contracts"
                and not imported.startswith("app.application.store.contracts.")
            ):
                cross_store_non_contract_imports.append((importer, imported))

    assert cross_store_non_contract_imports == [], (
        "app.application.corporate 配下に app.application.store 非契約への直接 import が"
        f"残っています: {cross_store_non_contract_imports}"
    )


