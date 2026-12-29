"""Application 層コンテキスト間 import-linter 契約の網羅・免除健全性を検査する。"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

import grimp
import importlinter.configuration

# 既存 9 契約（初期 6 契約 + #850 の Domain 3 契約）。消滅・改名を検出する。
EXISTING_NINE_CONTRACT_NAMES = (
    "Domain layer must remain pure",
    "Application layer must not depend on outer layers or frameworks",
    "Presentation layer must not depend on Domain, Infrastructure, or Composition Root",
    "Presentation layer may only import Application public contracts",
    "Application public contracts must remain self-contained",
    "Infrastructure layer must not depend on Presentation or FastAPI",
    "Domain foundation must not depend on other domain contexts",
    "Domain contexts may only import identifiers from other domain contexts",
    "Domain identifiers must only depend on domain foundation",
)

FOUNDATION_CONTRACT_NAME = "Application foundation must not depend on other contexts"
PUBLIC_CONTRACTS_CONTRACT_NAME = (
    "Application public contracts must only depend on foundation errors and public contracts"
)

EXPECTED_FORBIDDEN_MODULES = ["app.domain.*", "app.application.*"]

# 基底契約（foundation）の固定ルール許可セット（厳密免除は 0 件でなければならない）。
FOUNDATION_FIXED_IGNORES = frozenset(
    {
        "app.application.foundation -> app.domain.foundation",
        "app.application.foundation -> app.domain.foundation.**",
        "app.application.foundation.** -> app.domain.foundation",
        "app.application.foundation.** -> app.domain.foundation.**",
    }
)

PUBLIC_CONTRACTS_SOURCE_MODULES = [
    "app.application.*.contracts",
    "app.application.*.contracts.**",
]

# 公開契約自己完結強化契約の固定ルール許可セット（厳密免除は 0 件でなければならない）。
PUBLIC_CONTRACTS_FIXED_IGNORES = frozenset(
    f"{source} -> {destination}"
    for source in PUBLIC_CONTRACTS_SOURCE_MODULES
    for destination in (
        "app.application.foundation.errors",
        "app.application.*.contracts",
        "app.application.*.contracts.**",
    )
)

# 追跡 Issue 番号（#0 や #123abc のような番号でない参照は認めない）。
_TRACKING_ISSUE_PATTERN = re.compile(r"#[1-9]\d*(?![0-9A-Za-z_])")


def business_contract_name(context: str) -> str:
    """業務コンテキスト契約の規約名を返す。"""
    return (
        f"Application {context} context may only import identifiers and public contracts "
        "from other contexts"
    )


_BUSINESS_CONTRACT_NAME_PREFIX = "Application "
_BUSINESS_CONTRACT_NAME_SUFFIX = (
    " context may only import identifiers and public contracts from other contexts"
)


def _business_context_from_contract_name(name: str) -> str | None:
    """業務契約の規約名からコンテキスト名を取り出す（規約名でない場合は None）。"""
    if not name.startswith(_BUSINESS_CONTRACT_NAME_PREFIX):
        return None
    if not name.endswith(_BUSINESS_CONTRACT_NAME_SUFFIX):
        return None
    start = len(_BUSINESS_CONTRACT_NAME_PREFIX)
    end = len(name) - len(_BUSINESS_CONTRACT_NAME_SUFFIX)
    if end < start:
        return None
    return name[start:end]


def fixed_business_ignores(context: str) -> frozenset[str]:
    """業務コンテキスト契約で常に許可される固定ルール 18 件を返す。"""
    sources = (f"app.application.{context}", f"app.application.{context}.**")
    destinations = (
        f"app.domain.{context}",
        f"app.domain.{context}.**",
        "app.domain.foundation",
        "app.domain.foundation.**",
        "app.application.foundation",
        "app.application.foundation.**",
        "app.domain.*.identifiers",
        "app.application.*.contracts",
        "app.application.*.contracts.**",
    )
    return frozenset(
        f"{source} -> {destination}" for source in sources for destination in destinations
    )


# identifiers / contracts の公開境界だけを指す構造許可は、追跡コメント不要の固定ルールとして扱う。
_STRUCTURAL_IGNORES = frozenset(
    {
        "app.** -> app.domain.*.identifiers",
        "app.** -> app.application.*.contracts",
        "app.** -> app.application.*.contracts.**",
    }
)
_STRUCTURAL_DESTINATIONS = (
    "app.domain.*.identifiers",
    "app.application.*.contracts",
    "app.application.*.contracts.**",
)


def _structural_allowances(application_contexts: set[str]) -> frozenset[str]:
    """実在する Application コンテキスト名から構造許可式の集合を生成する。"""
    sources = {"app.domain", "app.domain.**"}
    for context in application_contexts:
        sources.add(f"app.application.{context}")
        sources.add(f"app.application.{context}.**")
    return frozenset(
        {
            *_STRUCTURAL_IGNORES,
            *(
                f"{source} -> {destination}"
                for source in sources
                for destination in _STRUCTURAL_DESTINATIONS
            ),
        }
    )


def _is_structural_allowance(expression: str, application_contexts: set[str]) -> bool:
    """identifiers / contracts 公開境界の構造許可表現か判定する。"""
    return expression in _structural_allowances(application_contexts)


def _discover_contexts(layer_dir: Path) -> set[str]:
    """指定レイヤー直下のサブパッケージ（コンテキスト）を列挙する。"""
    contexts: set[str] = set()
    if not layer_dir.is_dir():
        return contexts
    for entry in layer_dir.iterdir():
        if not entry.is_dir() or entry.name == "__pycache__":
            continue
        if any(entry.rglob("*.py")):
            contexts.add(entry.name)
    return contexts


def _forbidden_modules_valid(
    context: str,
    values: list[str] | None,
    application_contexts: set[str],
    domain_contexts: set[str],
) -> bool:
    """禁止モジュールがワイルドカード形式か、完全な明示列挙形式か判定する。"""
    if values is None:
        return False
    if values == EXPECTED_FORBIDDEN_MODULES:
        return True
    expected = {
        *(f"app.domain.{name}" for name in domain_contexts - {"foundation", context}),
        *(f"app.application.{name}" for name in application_contexts - {"foundation", context}),
    }
    return len(values) == len(expected) and set(values) == expected


def _parse_contracts(pyproject_text: str) -> list[dict[str, object]]:
    """pyproject.toml テキストから import-linter 契約一覧を取り出す。"""
    try:
        document: object = tomllib.loads(pyproject_text)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"pyproject.toml の解析に失敗しました: {error}") from error
    if not isinstance(document, dict):
        # 設定検証のエラー契約を呼び出し元・テスト全体で ValueError に統一する。
        raise ValueError("pyproject.toml のルートが辞書ではありません。")  # noqa: TRY004
    tool_section: object = document.get("tool")
    if not isinstance(tool_section, dict):
        raise ValueError("pyproject.toml に [tool] セクションがありません。")  # noqa: TRY004
    importlinter_section: object = tool_section.get("importlinter")
    if not isinstance(importlinter_section, dict):
        raise ValueError("pyproject.toml に [tool.importlinter] セクションがありません。")  # noqa: TRY004
    raw_contracts: object = importlinter_section.get("contracts")
    if not isinstance(raw_contracts, list):
        raise ValueError("pyproject.toml に [[tool.importlinter.contracts]] がありません。")  # noqa: TRY004
    contracts: list[dict[str, object]] = []
    for item in raw_contracts:
        if not isinstance(item, dict):
            raise ValueError("import-linter 契約定義が辞書形式ではありません。")  # noqa: TRY004
        contracts.append({str(key): value for key, value in item.items()})
    return contracts


def _contract_name(contract: dict[str, object]) -> str:
    """契約名を取り出す（文字列でなければ空文字を返す）。"""
    value = contract.get("name")
    return value if isinstance(value, str) else ""


def _string_list(value: object) -> list[str] | None:
    """文字列リストであればそのまま返し、そうでなければ None を返す。"""
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return [str(item) for item in value]
    return None


def _ignore_imports(contract: dict[str, object], label: str, violations: list[str]) -> list[str]:
    """契約の ignore_imports を読み出す（未定義は空、型不正は違反として記録する）。"""
    if "ignore_imports" not in contract:
        return []
    values = _string_list(contract.get("ignore_imports"))
    if values is None:
        violations.append(f"ignore_imports が文字列リストではありません: {label}")
        return []
    return values


def _indirect_imports_allowed(contract: dict[str, object]) -> bool:
    """allow_indirect_imports が有効化されているか判定する。"""
    value = contract.get("allow_indirect_imports")
    if value is True:
        return True
    return isinstance(value, str) and value.lower() == "true"


def _is_strict_destination(context: str, destination: str) -> bool:
    """厳密免除先が他コンテキストの非 identifiers / 非 contracts か判定する。"""
    parts = destination.split(".")
    if len(parts) < 3 or parts[0] != "app":
        return False
    layer, destination_context = parts[1], parts[2]
    if layer not in {"domain", "application"}:
        return False
    if destination_context in {context, "foundation"}:
        return False
    if layer == "domain" and len(parts) >= 4 and parts[3] == "identifiers":
        return False
    return not (layer == "application" and len(parts) >= 4 and parts[3] == "contracts")


def _check_exact_ignores(
    contract: dict[str, object],
    label: str,
    expected: frozenset[str],
    violations: list[str],
) -> None:
    """基底契約・公開契約強化契約の ignore_imports が固定許可セットと完全一致するか検証する。"""
    ignores = _ignore_imports(contract, label, violations)
    if len(ignores) != len(set(ignores)):
        violations.append(f"ignore_imports に重複があります: {label}")
    actual = set(ignores)
    for missing in sorted(expected - actual):
        violations.append(f"固定ルール許可が不足しています: {label}: {missing}")
    for extra in sorted(actual - expected):
        violations.append(f"固定ルール外の免除が含まれています（厳密免除は不可）: {label}: {extra}")


def _find_contracts_by_name(
    contracts: list[dict[str, object]], name: str
) -> list[dict[str, object]]:
    """指定名の契約をすべて返す。"""
    return [contract for contract in contracts if _contract_name(contract) == name]


def _extract_contract_blocks(pyproject_text: str) -> list[str]:
    """pyproject.toml から各 [[tool.importlinter.contracts]] の生テキストブロックを抽出する。

    TOML ではテーブルヘッダー前の空白が許容されるため、行頭の空白を許して抽出する。
    抽出できなかったブロックの免除は、設定全体から取得した厳密免除として
    _check_tracking_comments 側で対応付け失敗として検出される。
    """
    pattern = re.compile(r"(?m)^[ \t]*\[\[tool\.importlinter\.contracts\]\]")
    matches = list(pattern.finditer(pyproject_text))
    blocks: list[str] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(pyproject_text)
        lines = pyproject_text[start:end].splitlines(keepends=True)
        cut = len(lines)
        for line_index, line in enumerate(lines[1:], start=1):
            stripped = line.lstrip()
            if stripped.startswith("[") and not stripped.startswith(
                "[[tool.importlinter.contracts]]"
            ):
                cut = line_index
                break
        blocks.append("".join(lines[:cut]))
    return blocks


# 親 Issue と対象 Issue 自身は後続追跡として認めない。
_NON_TRACKING_ISSUE_NUMBERS = frozenset({832, 851})

_IGNORE_ENTRY_PATTERN = re.compile(r"""^(?:"([^"]+)"|'([^']+)')\s*,?\s*(?:#(.*))?$""")


def _has_valid_tracking_issue(comment: str) -> bool:
    """コメントに後続 Issue の有効な追跡番号があるか判定する。"""
    return any(
        int(match.group(0)[1:]) not in _NON_TRACKING_ISSUE_NUMBERS
        for match in _TRACKING_ISSUE_PATTERN.finditer(comment)
    )


def _strict_exemptions_from_contracts(
    contracts: list[dict[str, object]],
    business_contexts: set[str],
    application_contexts: set[str],
) -> set[tuple[str, str]]:
    """設定全体として解析した契約から厳密免除の (コンテキスト, 免除式) 集合を取り出す。"""
    expected: set[tuple[str, str]] = set()
    for contract in contracts:
        sources = _string_list(contract.get("source_modules"))
        if sources is None or len(sources) != 1:
            continue
        context = sources[0].removeprefix("app.application.")
        if context not in business_contexts:
            continue
        fixed = fixed_business_ignores(context)
        for expr in _string_list(contract.get("ignore_imports")) or []:
            if expr not in fixed and not _is_structural_allowance(expr, application_contexts):
                expected.add((context, expr))
    return expected


def _check_tracking_comments(
    pyproject_text: str,
    contracts: list[dict[str, object]],
    business_contexts: set[str],
    application_contexts: set[str],
    violations: list[str],
) -> None:
    """厳密免除ごとに追跡 Issue 番号付きインラインコメントがあるか検証する。

    検証対象の免除式は生テキストブロックではなく設定全体（contracts）から
    取得した値を正本とする。契約ブロックを抽出・解析できなかった免除は
    追跡コメントに対応付けられないため失敗させる（fail-closed）。
    生テキスト側では単一引用符・二重引用符のいずれの文字列形式でも
    インラインコメントを拾い、有効な後続 Issue 番号のない免除は失敗させる。
    """
    collected: dict[tuple[str, str], list[str]] = {}
    for block in _extract_contract_blocks(pyproject_text):
        try:
            parsed: object = tomllib.loads(block)
        except tomllib.TOMLDecodeError:
            continue
        if not isinstance(parsed, dict):
            continue
        tool_section: object = parsed.get("tool")
        if not isinstance(tool_section, dict):
            continue
        importlinter_section: object = tool_section.get("importlinter")
        if not isinstance(importlinter_section, dict):
            continue
        contract_list: object = importlinter_section.get("contracts")
        if not isinstance(contract_list, list) or not contract_list:
            continue
        contract = contract_list[0]
        if not isinstance(contract, dict):
            continue
        sources = _string_list(contract.get("source_modules"))
        if sources is None or len(sources) != 1:
            continue
        source = sources[0]
        context = source.removeprefix("app.application.")
        if context not in business_contexts:
            continue
        in_ignores = False
        for line in block.splitlines():
            stripped = line.strip()
            if not in_ignores:
                opening = re.match(r"^ignore_imports\s*=\s*\[(.*)$", stripped)
                if opening is None:
                    continue
                in_ignores = True
                rest = opening.group(1).strip()
                if rest.startswith("]"):
                    break
                if rest:
                    entry = _IGNORE_ENTRY_PATTERN.match(rest)
                    if entry is not None:
                        expr = entry.group(1) or entry.group(2) or ""
                        collected.setdefault((context, expr), []).append(entry.group(3) or "")
                continue
            if stripped.startswith("]"):
                break
            entry = _IGNORE_ENTRY_PATTERN.match(stripped)
            if entry is None:
                continue
            expr = entry.group(1) or entry.group(2) or ""
            collected.setdefault((context, expr), []).append(entry.group(3) or "")
    for context, expr in sorted(
        _strict_exemptions_from_contracts(contracts, business_contexts, application_contexts)
    ):
        comments = collected.get((context, expr))
        if not comments or any(not _has_valid_tracking_issue(comment) for comment in comments):
            violations.append(
                f"追跡 Issue 番号付きコメントがありません: app.application.{context}: {expr}"
            )


def check_application_import_contracts(
    pyproject_text: str,
    application_dir: Path,
    graph: grimp.ImportGraph,
) -> list[str]:
    """Application 契約の網羅・免除健全性・stale exemption を検査し違反一覧を返す。"""
    violations: list[str] = []
    try:
        contracts = _parse_contracts(pyproject_text)
    except ValueError as error:
        return [str(error)]

    defined_names = {_contract_name(contract) for contract in contracts}
    for existing_name in EXISTING_NINE_CONTRACT_NAMES:
        if existing_name not in defined_names:
            violations.append(f"既存契約が失われています: {existing_name}")

    if not application_dir.is_dir():
        violations.append(f"Application ディレクトリが見つかりません: {application_dir}")
        return violations

    for entry in sorted(application_dir.iterdir(), key=lambda path: path.name):
        if entry.is_file() and entry.suffix == ".py" and entry.name != "__init__.py":
            violations.append(
                f"application 直下に .py ファイルが存在します（__init__.py のみ許可）: {entry.name}"
            )
    subpackages: set[str] = set()
    for entry in application_dir.iterdir():
        if not entry.is_dir() or entry.name == "__pycache__":
            continue
        if any(entry.rglob("*.py")):
            subpackages.add(entry.name)
    business_contexts = subpackages - {"foundation"}
    domain_contexts = _discover_contexts(application_dir.parent / "domain")

    # 新規 9 契約に allow_indirect_imports の有効化がないかと契約名の重複を検査する。
    # 実在コンテキスト名との文字列突合を維持しつつ、規約名の形をした業務契約は
    # 起点（source_modules）の形にかかわらず対象に含める。
    expected_new_contract_names = {
        FOUNDATION_CONTRACT_NAME,
        PUBLIC_CONTRACTS_CONTRACT_NAME,
        *(business_contract_name(context) for context in business_contexts),
    }
    new_contracts: list[dict[str, object]] = []
    for contract in contracts:
        contract_name = _contract_name(contract)
        if contract_name in expected_new_contract_names or (
            _business_context_from_contract_name(contract_name) is not None
        ):
            new_contracts.append(contract)
    for contract in contracts:
        contract_context = _business_context_from_contract_name(_contract_name(contract))
        if contract_context is not None and contract_context not in business_contexts:
            violations.append(
                f"実在しないコンテキストの業務契約が残っています: {_contract_name(contract)}"
            )
    for contract in new_contracts:
        if _indirect_imports_allowed(contract):
            violations.append(
                f"allow_indirect_imports を有効化してはいけません: {_contract_name(contract)}"
            )
        if sum(1 for item in new_contracts if _contract_name(item) == _contract_name(contract)) > 1:
            violations.append(f"新規契約名が重複しています: {_contract_name(contract)}")

    # 基底契約（foundation）と公開契約自己完結強化契約は固定許可セットとの完全一致を検証する。
    foundation_matches = _find_contracts_by_name(contracts, FOUNDATION_CONTRACT_NAME)
    if len(foundation_matches) != 1:
        violations.append(
            f"基底契約が 1 件定義されている必要があります（実測: {len(foundation_matches)} 件）: "
            f"{FOUNDATION_CONTRACT_NAME}"
        )
    else:
        foundation = foundation_matches[0]
        if _string_list(foundation.get("source_modules")) != ["app.application.foundation"]:
            violations.append("基底契約の source_modules が不正です: app.application.foundation")
        if _string_list(foundation.get("forbidden_modules")) != EXPECTED_FORBIDDEN_MODULES:
            violations.append(
                f"基底契約の forbidden_modules が不正です: {EXPECTED_FORBIDDEN_MODULES}"
            )
        _check_exact_ignores(
            foundation, FOUNDATION_CONTRACT_NAME, FOUNDATION_FIXED_IGNORES, violations
        )

    reinforcement_matches = _find_contracts_by_name(contracts, PUBLIC_CONTRACTS_CONTRACT_NAME)
    if len(reinforcement_matches) != 1:
        violations.append(
            "公開契約自己完結強化契約が 1 件定義されている必要があります"
            f"（実測: {len(reinforcement_matches)} 件）: {PUBLIC_CONTRACTS_CONTRACT_NAME}"
        )
    else:
        reinforcement = reinforcement_matches[0]
        if _string_list(reinforcement.get("source_modules")) != PUBLIC_CONTRACTS_SOURCE_MODULES:
            violations.append(
                "公開契約自己完結強化契約の source_modules が不正です: "
                f"{PUBLIC_CONTRACTS_SOURCE_MODULES}"
            )
        if _string_list(reinforcement.get("forbidden_modules")) != EXPECTED_FORBIDDEN_MODULES:
            violations.append(
                "公開契約自己完結強化契約の forbidden_modules が不正です: "
                f"{EXPECTED_FORBIDDEN_MODULES}"
            )
        _check_exact_ignores(
            reinforcement,
            PUBLIC_CONTRACTS_CONTRACT_NAME,
            PUBLIC_CONTRACTS_FIXED_IGNORES,
            violations,
        )

    # サブパッケージと業務コンテキスト契約の 1 対 1 一致を検証する。
    contracts_by_source: dict[str, list[dict[str, object]]] = {}
    for contract in contracts:
        sources = _string_list(contract.get("source_modules"))
        if sources is not None and len(sources) == 1 and sources[0].startswith("app.application."):
            contracts_by_source.setdefault(sources[0], []).append(contract)

    strict_pairs: list[tuple[str, str]] = []
    seen_strict_pairs: set[tuple[str, str]] = set()
    for context in sorted(business_contexts):
        source = f"app.application.{context}"
        matched = contracts_by_source.get(source, [])
        if len(matched) != 1:
            violations.append(
                f"契約未定義または重複しています（実測: {len(matched)} 件）: {source}"
            )
            continue
        contract = matched[0]
        if _contract_name(contract) != business_contract_name(context):
            violations.append(
                f"契約名が規約と一致しません: {source}: 期待={business_contract_name(context)} "
                f"実測={_contract_name(contract)}"
            )
        if contract.get("type") != "forbidden":
            violations.append(f"契約 type が forbidden ではありません: {source}")
        forbidden_values = _string_list(contract.get("forbidden_modules"))
        if not _forbidden_modules_valid(context, forbidden_values, subpackages, domain_contexts):
            violations.append(
                f"forbidden_modules が不正です: {source}: "
                f"許可形式は {EXPECTED_FORBIDDEN_MODULES} か完全な明示列挙です"
            )
        ignores = _ignore_imports(contract, source, violations)
        fixed = fixed_business_ignores(context)
        prefix = f"app.application.{context}"
        for expr in ignores:
            if expr in fixed or _is_structural_allowance(expr, subpackages):
                continue
            if "*" in expr:
                violations.append(f"個別免除にワイルドカードは使用できません: {source}: {expr}")
                continue
            parts = [part.strip() for part in expr.split(" -> ")]
            if len(parts) != 2 or not parts[0] or not parts[1]:
                violations.append(f"個別免除の形式が不正です: {source}: {expr}")
                continue
            importer, imported = parts
            if importer != prefix and not importer.startswith(f"{prefix}."):
                violations.append(f"他コンテキスト起点の免除が混在しています: {source}: {expr}")
                continue
            if not _is_strict_destination(context, imported):
                violations.append(f"許可先への不要な免除または不正な免除先です: {source}: {expr}")
                continue
            pair = (importer, imported)
            if pair in seen_strict_pairs:
                violations.append(f"重複した個別免除があります: {source}: {expr}")
                continue
            seen_strict_pairs.add(pair)
            strict_pairs.append(pair)

    for source in sorted(contracts_by_source):
        contract_context = source.removeprefix("app.application.")
        if contract_context not in subpackages:
            violations.append(f"削除済みコンテキストの残骸契約が残っています: {source}")

    _check_tracking_comments(pyproject_text, contracts, business_contexts, subpackages, violations)

    for importer, imported in strict_pairs:
        try:
            exists = graph.direct_import_exists(importer=importer, imported=imported)
        except Exception:
            # グラフにモジュールが存在しない場合も stale exemption として扱う
            # （grimp の Rust 側の例外は grimp.exceptions の型とは別クラスである）。
            exists = False
        if not exists:
            violations.append(
                f"stale exemption（グラフ上に存在しない免除）: {importer} -> {imported}"
            )
    return violations


def _build_real_graph(root: Path) -> grimp.ImportGraph:
    """実アプリの grimp グラフを構築する。"""
    backend_dir = str(root / "backend")
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    importlinter.configuration.configure()
    return grimp.build_graph("app", include_external_packages=True)


def main(argv: Sequence[str] | None = None, graph: grimp.ImportGraph | None = None) -> int:
    """CLI エントリポイント。既定でリポジトリルートの実契約と実グラフを検査する。"""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="リポジトリルートディレクトリ",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    pyproject_path = root / "backend" / "pyproject.toml"
    application_dir = root / "backend" / "app" / "application"
    try:
        pyproject_text = pyproject_path.read_text(encoding="utf-8")
    except OSError as error:
        print(f"エラー: pyproject.toml を読み込めません: {error}", file=sys.stderr)
        return 1
    if graph is None:
        try:
            graph = _build_real_graph(root)
        except Exception as error:
            print(f"エラー: import グラフの構築に失敗しました: {error}", file=sys.stderr)
            return 1
    violations = check_application_import_contracts(pyproject_text, application_dir, graph)
    if violations:
        for violation in violations:
            print(f"Application 契約違反: {violation}", file=sys.stderr)
        return 1
    print("Application 層コンテキスト間 import 契約の検査に違反はありませんでした。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
