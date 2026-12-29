"""Issue #908: staff → auth / tenant_access import 是正の境界検証テスト。"""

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
_STAFF_CONTRACT_NAME = (
    "Application staff context may only import identifiers and public contracts "
    "from other contexts"
)

# Issue #908 で是正対象の 25 モジュール対（集約元 #870 / #871 / #875 / #876）。
_ISSUE_908_TARGET_PAIRS: tuple[tuple[str, str], ...] = (
    (
        "app.application.staff.ports",
        "app.application.auth.ports",
    ),
    (
        "app.application.staff.regulatory_notice_service",
        "app.application.auth.ports",
    ),
    (
        "app.application.staff.service",
        "app.application.auth.ports",
    ),
    (
        "app.application.staff.appointment_service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.family_pharmacist_service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.ports",
        "app.domain.auth.repositories",
    ),
    (
        "app.application.staff.professional_development_service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.regulatory_notice_service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.schedule_service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.service",
        "app.domain.auth.entities",
    ),
    (
        "app.application.staff.service",
        "app.domain.auth.exceptions",
    ),
    (
        "app.application.staff.service",
        "app.domain.auth.primitives",
    ),
    (
        "app.application.staff.service",
        "app.domain.auth.value_objects",
    ),
    (
        "app.application.staff.statutory_post_service",
        "app.domain.auth.entities",
    ),
    (
        "app.application.staff.appointment_service",
        "app.application.tenant_access.service",
    ),
    (
        "app.application.staff.ports",
        "app.application.tenant_access.ports",
    ),
    (
        "app.application.staff.schedule_service",
        "app.application.tenant_access.ports",
    ),
    (
        "app.application.staff.service",
        "app.application.tenant_access.service",
    ),
    (
        "app.application.staff.statutory_post_service",
        "app.application.tenant_access.service",
    ),
    (
        "app.application.staff.appointment_service",
        "app.domain.tenant_access.entities",
    ),
    (
        "app.application.staff.appointment_service",
        "app.domain.tenant_access.value_objects",
    ),
    (
        "app.application.staff.schedule_service",
        "app.domain.tenant_access.value_objects",
    ),
    (
        "app.application.staff.service",
        "app.domain.tenant_access.entities",
    ),
    (
        "app.application.staff.service",
        "app.domain.tenant_access.value_objects",
    ),
    (
        "app.application.staff.statutory_post_service",
        "app.domain.tenant_access.value_objects",
    ),
)


def _normalize_option_value(value: object) -> object:
    """TOML の真偽値オプションを import-linter が受け取る文字列表現へ揃える。"""
    if isinstance(value, bool):
        return str(value)
    return value


def _load_staff_contract_config() -> tuple[dict[str, object], dict[str, object]]:
    """backend/pyproject.toml からセッション設定と staff 契約定義を読み込む。"""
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
        if isinstance(item, dict) and item.get("name") == _STAFF_CONTRACT_NAME
    ]
    assert len(matched) == 1, f"staff 契約が 1 件見つかりません: {len(matched)} 件"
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
    raw_invalid_chains: object = result.metadata.get("invalid_chains", [])
    assert isinstance(raw_invalid_chains, list)

    edges: set[tuple[str, str]] = set()
    for chain_group in raw_invalid_chains:
        if not isinstance(chain_group, dict):
            continue
        chains: object = chain_group.get("chains", [])
        if not isinstance(chains, list):
            continue
        for chain in chains:
            if not isinstance(chain, list):
                continue
            for link in chain:
                if not isinstance(link, dict):
                    continue
                importer: object = link.get("importer")
                imported: object = link.get("imported")
                if isinstance(importer, str) and isinstance(imported, str):
                    edges.add((importer, imported))
    return edges


def _is_structural_allowance(expr: str) -> bool:
    """identifiers / contracts 公開境界を示す構造許可式か判定する。"""
    return bool(
        re.fullmatch(
            r"app\.(?:domain|application\.[a-z_]+)(?:\.\*\*)? -> "
            r"(?:app\.domain\.\*\.identifiers|app\.application\.\*\.contracts(?:\.\*\*)?)",
            expr,
        )
    )


def _extract_staff_contract_raw_block(pyproject_text: str) -> str:
    """pyproject.toml から staff 契約の生テキストブロックを抽出する。"""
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
        if f'name = "{_STAFF_CONTRACT_NAME}"' in chunk:
            return chunk
    raise AssertionError("pyproject.toml から staff 契約ブロックを抽出できません。")


def _load_checker_function() -> Callable[[str, Path, grimp.ImportGraph], list[str]]:
    """scripts/backend/check-application-import-contracts.py の検査関数を動的ロードする。"""
    script_path = _REPO_ROOT / "scripts" / "backend" / "check-application-import-contracts.py"
    spec = importlib.util.spec_from_file_location(
        "check_application_import_contracts_908", script_path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    checker_fn = getattr(module, "check_application_import_contracts", None)
    assert callable(checker_fn)
    return cast(Callable[[str, Path, grimp.ImportGraph], list[str]], checker_fn)


def _with_retained_staff_exemption(
    pyproject_text: str,
    importer: str,
    imported: str,
) -> str:
    """staff 契約の ignore_imports に対象免除行を残したテキストを返す。"""
    entry = f"{importer} -> {imported}"
    lines = pyproject_text.splitlines(keepends=True)
    contract_name_line = f'name = "{_STAFF_CONTRACT_NAME}"'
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

    existing_block = "".join(lines[ignores_index : closing_index + 1])
    if entry in existing_block:
        return pyproject_text
    lines.insert(closing_index, f'    "{entry}", # #908\n')
    return "".join(lines)


@pytest.fixture(scope="module")
def app_import_graph() -> grimp.ImportGraph:
    """import-linter 実行環境を初期化し、実アプリの grimp グラフを構築する。"""
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def test_staff_has_no_direct_import_to_auth_or_tenant_access_internals(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-C1: staff から auth / tenant_access 内部への直接 import がない。"""
    forbidden_prefixes = (
        "app.domain.auth.",
        "app.application.auth.",
        "app.domain.tenant_access.",
        "app.application.tenant_access.",
    )
    forbidden_edges: set[tuple[str, str]] = set()
    for importer in sorted(
        module
        for module in app_import_graph.modules
        if module == "app.application.staff"
        or module.startswith("app.application.staff.")
    ):
        for imported in sorted(app_import_graph.find_modules_directly_imported_by(importer)):
            if not imported.startswith(forbidden_prefixes):
                continue
            parts = imported.split(".")
            if len(parts) >= 4 and parts[3] in {"identifiers", "contracts"}:
                continue
            forbidden_edges.add((importer, imported))

    assert forbidden_edges == set(), (
        "app.application.staff から auth / tenant_access の非公開モジュールへの"
        f"直接 import が残っています: {sorted(forbidden_edges)}"
    )


def test_staff_importlinter_contract_passes_without_issue_908_exemptions(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """AC-01 / INV-T1: #908 免除を外した契約で実グラフが import-linter を通過する。"""
    session_options, contracts = _load_staff_contract_config()
    staff_config = dict(contracts)
    raw_ignores = staff_config.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)
    target_exprs = {f"{importer} -> {imported}" for importer, imported in _ISSUE_908_TARGET_PAIRS}
    staff_config["ignore_imports"] = [
        str(expr) for expr in raw_ignores if str(expr) not in target_exprs
    ]
    contract = _build_forbidden_contract(session_options, staff_config)

    result = contract.check(copy.deepcopy(app_import_graph), verbose=False)

    assert result.kept is True, (
        "#908 の免除なしで staff の import-linter 契約を通過できませんでした。"
        f"違反エッジ={sorted(_extract_invalid_edges(result))}"
    )


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_908_TARGET_PAIRS)
def test_actual_staff_contract_rejects_reintroduced_target_import(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-01 / AC-02 / INV-T1: 実際の pyproject.toml 契約が対象 import の再混入を拒否する。"""
    session_options, contracts = _load_staff_contract_config()
    contract = _build_forbidden_contract(session_options, contracts)
    mutated_graph = copy.deepcopy(app_import_graph)
    mutated_graph.add_import(importer=importer, imported=imported)

    result = contract.check(mutated_graph, verbose=False)

    assert result.kept is False, (
        "pyproject.toml の staff 契約が対象 import の再混入を拒否していません"
        "（免除行が残っている可能性があります）。"
    )
    assert (importer, imported) in _extract_invalid_edges(result)


def test_pyproject_removes_issue_908_exemptions_and_adds_no_new_staff_exemptions() -> None:
    """AC-02 / INV-C1: pyproject.toml から #908 免除と追跡コメントが消え新規免除がない。"""
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    _, contracts = _load_staff_contract_config()
    raw_ignores = contracts.get("ignore_imports") or []
    assert isinstance(raw_ignores, list)

    strict_pairs: set[tuple[str, str]] = set()
    for raw_entry in raw_ignores:
        expr = str(raw_entry)
        if _is_structural_allowance(expr):
            continue
        parts = [part.strip() for part in expr.split("->")]
        assert len(parts) == 2 and parts[0] and parts[1], f"個別免除の形式が不正です: {expr!r}"
        strict_pairs.add((parts[0], parts[1]))

    assert strict_pairs == set(), f"個別免除が残っています: {sorted(strict_pairs)}"

    staff_block = _extract_staff_contract_raw_block(pyproject_text)
    for issue_number in (870, 871, 875, 876):
        assert re.search(rf"#{issue_number}(?![0-9A-Za-z_])", staff_block) is None, (
            f"pyproject.toml の staff 契約ブロックに #{issue_number} の"
            "追跡コメントが残っています。"
        )


@pytest.mark.parametrize(("importer", "imported"), _ISSUE_908_TARGET_PAIRS)
def test_checker_script_detects_retained_issue_908_exemption_as_stale(
    app_import_graph: grimp.ImportGraph,
    importer: str,
    imported: str,
) -> None:
    """AC-02 / INV-T1: 現行設定は通過し、#908 免除を残置すると stale exemption で失敗する。"""
    checker = _load_checker_function()
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    application_dir = _BACKEND_ROOT / "app" / "application"

    actual_violations = checker(pyproject_text, application_dir, app_import_graph)
    assert actual_violations == [], f"現行設定の契約検査に違反があります: {actual_violations}"

    pyproject_with_exemption = _with_retained_staff_exemption(
        pyproject_text,
        importer,
        imported,
    )
    stale_violations = checker(pyproject_with_exemption, application_dir, app_import_graph)

    assert any(
        "stale" in violation and importer in violation and imported in violation
        for violation in stale_violations
    ), (
        "#908 の免除を残置しても stale exemption として検出されませんでした"
        f"（実グラフに対象 import が残っています）: {stale_violations}"
    )


def test_tenant_access_service_no_longer_imports_staff_ports(
    app_import_graph: grimp.ImportGraph,
) -> None:
    """INV-C1: staff UoW の最小契約化に伴い tenant_access → staff.ports（#882）も解消する。"""
    imported = app_import_graph.find_modules_directly_imported_by(
        "app.application.tenant_access.service"
    )
    assert "app.application.staff.ports" not in imported
    pyproject_text = _PYPROJECT_PATH.read_text(encoding="utf-8")
    assert (
        '"app.application.tenant_access.service -> app.application.staff.ports"'
        not in pyproject_text
    )
