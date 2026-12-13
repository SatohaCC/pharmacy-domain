"""用語集の分類と公開ドメイン型を突合する。"""

import argparse
import ast
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

GLOSSARIES = {
    "docs/pharmacy/glossary.md": frozenset({"foundation"}),
    "docs/pharmacy/01-organization/glossary.md": frozenset(
        {"auth", "corporate", "store", "staff", "tenant_access"}
    ),
}
STANDARD_MODULES = {
    "entities.py": "Entity",
    "value_objects.py": "VO",
    "primitives.py": "Primitive",
    "identifiers.py": "Identifier",
}
CLASSIFICATIONS = {
    ("corporate/history.py", "CorporationHistory"): "VO",
    ("corporate/services.py", "CorporateRelationValidationRule"): "VO",
    ("staff/appointments.py", "DeclarationState"): "VO",
    ("staff/appointments.py", "StaffAppointment"): "Entity",
    ("staff/attendance.py", "WorkKind"): "VO",
    ("staff/attendance.py", "WorkSpan"): "VO",
    ("staff/attendance.py", "WorkRecord"): "Entity",
    ("staff/qualifications.py", "QualificationKind"): "Primitive",
    ("staff/qualifications.py", "QualificationIdentifier"): "Primitive",
    ("staff/qualifications.py", "StaffQualification"): "Entity",
    ("staff/relations.py", "StaffRelationLabel"): "Primitive",
    ("staff/relations.py", "StaffRelation"): "Entity",
    ("staff/statutory_posts.py", "StatutoryPostScope"): "VO",
    ("staff/statutory_posts.py", "StatutoryPostType"): "VO",
    ("staff/statutory_posts.py", "StatutoryPostAssignment"): "Entity",
    ("staff/work_fte.py", "FteRule"): "VO",
    ("store/history.py", "FacilityLicense"): "Entity",
    ("store/history.py", "InsuranceDesignation"): "Entity",
    ("store/history.py", "StoreBrandAssignment"): "Entity",
    ("store/history.py", "StoreHistory"): "VO",
    ("store/history.py", "StoreLocation"): "Entity",
    ("store/history.py", "StoreOperationRevision"): "VO",
    ("tenant_access/value_objects.py", "JobTitleName"): "Primitive",
}
COLUMNS = (
    "業務語",
    "型名",
    "分類",
    "モジュール",
    "定義・不変条件（1行）",
    "備考・混同注意",
)
TABLE_SEPARATOR = re.compile(r":?-{3,}:?")
CELL_SEPARATOR = re.compile(r"(?<!\\)\|")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
IMPLEMENTED_CATEGORIES = frozenset(STANDARD_MODULES.values())
type Model = tuple[str, str]


def scan_classes(domain: Path) -> Iterator[tuple[Path, ast.ClassDef]]:
    for file in sorted(domain.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                yield file.relative_to(domain), node


def is_model(module: str, node: ast.ClassDef) -> bool:
    if module.endswith("/exceptions.py") and node.name.endswith("Error"):
        return False
    if (module, node.name) == ("foundation/primitives.py", "DomainPrimitive"):
        return True
    if module.endswith("/repositories.py") and any(
        ast.unparse(base).split("[", 1)[0].rsplit(".", 1)[-1] == "Protocol" for base in node.bases
    ):
        return False
    return not any(
        ast.unparse(decorator).rsplit(".", 1)[-1] == "abstractmethod"
        for method in node.body
        if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
        for decorator in method.decorator_list
    )


def cells(line: str) -> tuple[str, ...]:
    return tuple(
        cell.strip()
        for cell in CELL_SEPARATOR.split(line.strip().removeprefix("|").removesuffix("|"))
    )


def read_rows(
    file: Path, glossary: str, problems: list[str]
) -> Iterator[tuple[str, tuple[str, ...]]]:
    lines = file.read_text(encoding="utf-8").splitlines()
    separator_line = 0
    in_table = False
    found = False
    fence = ""
    for number, line in enumerate(lines, start=1):
        marker = FENCE.match(line)
        if marker and not fence:
            fence = marker[1]
            in_table = False
            continue
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        if number == separator_line:
            continue
        if not line.strip():
            in_table = False
            continue
        row = cells(line)
        location = f"{glossary}:{number}"
        if row == COLUMNS:
            found = True
            in_table = True
            separator_line = number + 1
            separator = cells(lines[number]) if number < len(lines) else ()
            if len(separator) != len(COLUMNS) or not all(
                TABLE_SEPARATOR.fullmatch(cell) for cell in separator
            ):
                problems.append(f"{location}: 用語表に6列の区切り行が必要です")
            continue
        if not in_table:
            continue
        if (
            len(row) != len(COLUMNS)
            or not all(row[:5])
            or all(TABLE_SEPARATOR.fullmatch(cell) for cell in row)
        ):
            problems.append(f"{location}: 用語表は6列で、先頭5列が必須です")
            continue
        yield location, row
    if not found:
        problems.append(f"{glossary}: 6列の用語表がありません")


def check_glossary(
    root: Path,
    glossary: str,
    packages: frozenset[str],
    expected: dict[Model, str],
    domain_types: dict[str, list[str]],
    problems: list[str],
) -> None:
    file = root / glossary
    if not file.is_file():
        problems.append(f"{glossary}: 用語集がありません")
        return

    seen: set[Model] = set()
    planned: set[str] = set()
    for location, (_, name_cell, category, module_cell, _, _) in read_rows(
        file, glossary, problems
    ):
        name, module = name_cell.strip("`"), module_cell.strip("`")
        if category == "Concept":
            if (name, module) != ("-", "-"):
                problems.append(f"{location}: Concept の型名とモジュールは - にしてください")
        elif category == "Planned":
            if not name.isidentifier() or name.startswith("_") or module != "-":
                problems.append(f"{location}: Planned は型名とモジュール - が必要です")
                continue
            if name in planned:
                problems.append(f"{location}: Planned の型名が重複しています: {name}")
            planned.add(name)
            for implemented in domain_types.get(name, []):
                problems.append(
                    f"{location}: {implemented} は実装済みです。Planned から昇格してください"
                )
        elif category in IMPLEMENTED_CATEGORIES:
            if (
                not name.isidentifier()
                or name.startswith("_")
                or module.split("/", 1)[0] not in packages
            ):
                problems.append(
                    f"{location}: {module}::{name} は有効な型名・対象モジュールではありません"
                )
                continue
            key = (module, name)
            if key in seen:
                problems.append(f"{location}: {module}::{name} が重複しています")
            seen.add(key)
            correct = expected.get(key)
            if correct is None:
                problems.append(f"{location}: {module}::{name} の対象実装がありません")
            elif category != correct:
                problems.append(f"{location}: {module}::{name} の正しい分類は {correct} です")
        else:
            problems.append(f"{location}: 分類 {category} は定義されていません")

    for module, name in sorted(expected.keys() - seen):
        problems.append(f"{glossary}: {module}::{name} は未登録です")


def check(root: Path) -> list[str]:
    problems: list[str] = []
    expected: dict[str, dict[Model, str]] = {glossary: {} for glossary in GLOSSARIES}
    owners = {
        package: glossary for glossary, packages in GLOSSARIES.items() for package in packages
    }
    domain_types: dict[str, list[str]] = defaultdict(list)
    domain = root / "backend/app/domain"
    if not domain.is_dir():
        return ["backend/app/domain: 実装ディレクトリがありません"]

    for file, node in scan_classes(domain):
        module = file.as_posix()
        domain_types[node.name].append(f"{module}::{node.name}")
        glossary = owners.get(file.parts[0])
        if glossary is None or not is_model(module, node):
            continue
        key = (module, node.name)
        category = CLASSIFICATIONS.get(key)
        if category is None and len(file.parts) == 2:
            category = STANDARD_MODULES.get(file.name)
        if category is None:
            problems.append(f"{module}::{node.name}: 公開型の分類ルールを追加してください")
        else:
            expected[glossary][key] = category

    for glossary, packages in GLOSSARIES.items():
        check_glossary(root, glossary, packages, expected[glossary], domain_types, problems)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        problems = check(args.root)
    except (OSError, SyntaxError, UnicodeError) as error:
        print(f"用語集を検査できません: {error}", file=sys.stderr)
        return 1
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("用語集とドメイン型が一致しています。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
