"""用語集の分類と公開ドメイン型を突合する。"""

import argparse
import ast
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from pathlib import Path

GLOSSARIES = {
    "docs/pharmacy/glossary.md": frozenset({"foundation"}),
    "docs/pharmacy/01-organization/glossary.md": frozenset(
        {
            "auth",
            "corporate",
            "store",
            "staff",
            "tenant_access",
            "facility_compliance",
        }
    ),
    "docs/pharmacy/02-reference/glossary.md": frozenset({"medicine_catalog", "external_parties"}),
    "docs/pharmacy/03-patient-coverage/glossary.md": frozenset({"patient", "coverage"}),
    "docs/pharmacy/04-prescription-dispensing/glossary.md": frozenset(
        {"reception_entry", "prescription", "prescription_review", "dispensing"}
    ),
    "docs/pharmacy/05-pharmaceutical-care/glossary.md": frozenset({"medication_history"}),
    "docs/pharmacy/06-home-care/glossary.md": frozenset({"home_care"}),
    "docs/pharmacy/07-reimbursement-billing/glossary.md": frozenset(
        {"reimbursement", "payment", "billing_claim"}
    ),
    "docs/pharmacy/08-inventory-retail/glossary.md": frozenset({"inventory", "retail"}),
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
    ("staff/professional_development.py", "DevelopmentCategory"): "VO",
    ("staff/professional_development.py", "VerificationStatus"): "VO",
    ("staff/professional_development.py", "DevelopmentTitle"): "Primitive",
    ("staff/professional_development.py", "OrganizerName"): "Primitive",
    ("staff/professional_development.py", "EvaluationFramework"): "Primitive",
    ("staff/professional_development.py", "EvidenceReference"): "Primitive",
    ("staff/professional_development.py", "VerificationNote"): "Primitive",
    ("staff/professional_development.py", "ProfessionalDevelopmentRecord"): "Entity",
    ("staff/leave.py", "LeaveCategory"): "VO",
    ("staff/leave.py", "StaffLeaveRecord"): "Entity",
    ("staff/leave.py", "CombinedStoreTenure"): "VO",
    ("staff/regulatory_notices.py", "PharmacistRegulatoryNotice"): "Entity",
    ("staff/regulatory_notices.py", "PharmacistMovementKind"): "VO",
    ("staff/regulatory_notices.py", "PharmacistNoticeRecipientKind"): "VO",
    ("staff/regulatory_notices.py", "PharmacistNoticeStatus"): "VO",
    ("staff/family_pharmacist_assessment.py", "FamilyPharmacistAssessment"): "Entity",
    ("staff/family_pharmacist_assessment.py", "FamilyPharmacistRequirementInput"): "VO",
    ("corporate/succession.py", "SuccessionIdempotencyKey"): "Primitive",
    ("corporate/succession.py", "SuccessionKind"): "VO",
    ("corporate/succession.py", "StoreIdContinuity"): "VO",
    ("corporate/succession.py", "SuccessionStatus"): "VO",
    ("corporate/retention_export.py", "CustodianName"): "Primitive",
    ("corporate/retention_export.py", "RetentionExportId"): "Identifier",
    ("corporate/retention_export.py", "RetentionExportIdempotencyKey"): "Primitive",
    ("corporate/retention_export.py", "RetentionExportJob"): "Entity",
    ("corporate/retention_export.py", "RetentionExportManifest"): "VO",
    ("corporate/retention_export.py", "RetentionExportStatus"): "VO",
    ("corporate/retention_export.py", "RetentionRecordType"): "VO",
    ("corporate/retention_export.py", "RetentionScope"): "VO",
    ("corporate/reimbursement_master.py", "MasterFailureReason"): "Primitive",
    ("corporate/reimbursement_master.py", "MasterRegion"): "Primitive",
    ("corporate/reimbursement_master.py", "MasterVersion"): "Primitive",
    ("corporate/reimbursement_master.py", "ReimbursementMasterKind"): "VO",
    ("corporate/reimbursement_master.py", "ReimbursementMasterRollout"): "Entity",
    ("corporate/reimbursement_master.py", "ReimbursementMasterRolloutId"): "Identifier",
    ("corporate/reimbursement_master.py", "StoreMasterApplication"): "Entity",
    ("corporate/reimbursement_master.py", "StoreMasterApplicationId"): "Identifier",
    ("corporate/reimbursement_master.py", "StoreMasterApplicationStatus"): "VO",
    ("corporate/succession.py", "SuccessionRecordType"): "VO",
    ("corporate/succession.py", "ConsentPolicy"): "VO",
    ("corporate/succession.py", "SuccessionScope"): "VO",
    ("corporate/succession.py", "DataSuccession"): "Entity",
    ("facility_compliance/history.py", "DispensingPointInTime"): "VO",
    ("facility_compliance/history.py", "GroupAssessmentRecord"): "VO",
    ("facility_compliance/standards.py", "FacilityStandardRequirementVersion"): "Entity",
    ("facility_compliance/standards.py", "ExternalPerformanceSummary"): "Entity",
    ("facility_compliance/standards.py", "EvidenceReferenceSnapshot"): "VO",
    ("facility_compliance/standards.py", "ComplianceResult"): "VO",
    ("facility_compliance/standards.py", "ComplianceAssessment"): "Entity",
    ("facility_compliance/standards.py", "FacilityStandardNotificationKind"): "VO",
    ("facility_compliance/standards.py", "FacilityStandardNotificationStatus"): "VO",
    ("facility_compliance/standards.py", "FacilityStandardNotification"): "Entity",
    ("facility_compliance/standards.py", "SpecialDispensingBasicCategory"): "VO",
    ("facility_compliance/standards.py", "TargetAddOn"): "VO",
    ("facility_compliance/standards.py", "AddOnBillingDecision"): "VO",
    ("facility_compliance/periodic.py", "PeriodicRegulatoryReport"): "Entity",
    ("facility_compliance/periodic.py", "PeriodicReportKind"): "VO",
    ("facility_compliance/periodic.py", "PeriodicReportStatus"): "VO",
    ("facility_compliance/periodic.py", "MedicalSafetyInspection"): "Entity",
    ("facility_compliance/periodic.py", "MedicalSafetyInspectionItem"): "VO",
    ("facility_compliance/periodic.py", "MedicalSafetyInspectionItemResult"): "VO",
    ("medication_history/model.py", "CarePatientId"): "Identifier",
    ("medication_history/model.py", "CareEventId"): "Identifier",
    ("medication_history/model.py", "NsipsChangePolicy"): "VO",
    ("medication_history/model.py", "HistoryOrder"): "VO",
    ("medication_history/model.py", "PatientListSortOrder"): "VO",
    ("medication_history/model.py", "PatientSex"): "VO",
    ("medication_history/model.py", "DailyProgressStatus"): "VO",
    ("medication_history/model.py", "DrugMatchCategory"): "VO",
    ("medication_history/model.py", "CareStatusFilter"): "VO",
    ("medication_history/model.py", "MedicationEntry"): "VO",
    ("medication_history/model.py", "PatientNameQuery"): "VO",
    ("medication_history/model.py", "DrugNameQuery"): "VO",
    ("medication_history/text_search.py", "TextSearchQuery"): "VO",
    ("medication_history/model.py", "CheckItem"): "Primitive",
    ("medication_history/model.py", "EventTypeName"): "Primitive",
    ("medication_history/model.py", "CareSettings"): "VO",
    ("medication_history/model.py", "ResolvedCareSettings"): "VO",
    ("medication_history/model.py", "CustomEventType"): "Entity",
    ("medication_history/model.py", "ClinicalProfile"): "VO",
    ("medication_history/model.py", "ClinicalProfileSnapshot"): "VO",
    ("medication_history/model.py", "MedicationDraft"): "VO",
    ("medication_history/model.py", "CareEvent"): "Entity",
    ("medication_history/revisions.py", "RevisionKind"): "VO",
    ("medication_history/revisions.py", "RevisionReason"): "Primitive",
    ("medication_history/revisions.py", "NsipsReceiptVersion"): "Primitive",
    ("medication_history/revisions.py", "MedicationRevision"): "Entity",
    ("medication_history/revisions.py", "NsipsDifferenceConfirmation"): "VO",
    ("medication_history/revisions.py", "CareEventRelationType"): "VO",
    ("medication_history/revisions.py", "CareEventLink"): "Entity",
    ("medication_history/revisions.py", "FollowUpHandover"): "Entity",
    ("facility_compliance/identifiers.py", "PeriodicRegulatoryReportId"): "Identifier",
    ("facility_compliance/identifiers.py", "MedicalSafetyInspectionId"): "Identifier",
    ("staff/relations.py", "StaffRelationLabel"): "Primitive",
    ("staff/relations.py", "StaffRelation"): "Entity",
    ("staff/statutory_posts.py", "StatutoryPostScope"): "VO",
    ("staff/statutory_posts.py", "StatutoryPostType"): "VO",
    ("staff/statutory_posts.py", "StatutoryPostAssignment"): "Entity",
    ("staff/work_fte.py", "FteRule"): "VO",
    ("store/history.py", "FacilityLicense"): "Entity",
    ("store/history.py", "InsuranceDesignation"): "Entity",
    ("store/history.py", "PublicProgramDesignation"): "Entity",
    ("store/history.py", "PharmacyRecognition"): "Entity",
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
SYMBOL = r"[A-Za-z_][A-Za-z0-9_]*"
CODE_REF = re.compile(
    rf"((?:domain|application)/(?:{SYMBOL}/)+{SYMBOL}\.py)::({SYMBOL}(?:\.{SYMBOL})?)"
)
ENUM_PAIR = re.compile(r"- `([^`]+)` = `([^`]+)`")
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


def section_items(file: Path, heading: str) -> Iterator[tuple[int, str]]:
    in_section = False
    in_comment = False
    fence = ""
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        if in_comment:
            _, end, line = line.partition("-->")
            if not end:
                continue
            in_comment = False
        marker = FENCE.match(line)
        if marker and not fence:
            fence = marker[1]
            continue
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end() :].strip():
                fence = ""
            continue
        line = re.sub(r"<!--.*?-->", "", line)
        line, comment, _ = line.partition("<!--")
        in_comment = bool(comment)
        heading_match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if heading_match:
            in_section = heading_match[1] == heading
        elif in_section and line.strip():
            yield number, line.strip()


def declared_value(node: ast.stmt, name: str) -> bool:
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return node.name == name
    if isinstance(node, ast.AnnAssign):
        return isinstance(node.target, ast.Name) and node.target.id == name
    if isinstance(node, ast.Assign):
        return any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    return False


@cache
def read_module(file: Path) -> ast.Module:
    return ast.parse(file.read_text(encoding="utf-8"), filename=str(file))


def resolve_symbol(app: Path, reference: str) -> ast.stmt | None:
    match = CODE_REF.fullmatch(reference)
    if match is None:
        return None
    module, symbol = match.groups()
    file = (app / module).resolve()
    if not file.is_relative_to(app.resolve()) or not file.is_file():
        return None
    owner, _, member = symbol.partition(".")
    declaration = next(
        (node for node in read_module(file).body if declared_value(node, owner)), None
    )
    if member:
        if not isinstance(declaration, ast.ClassDef):
            return None
        return next((node for node in declaration.body if declared_value(node, member)), None)
    return declaration


def enum_values(app: Path, reference: str) -> set[str] | None:
    declaration = resolve_symbol(app, reference)
    if not isinstance(declaration, ast.ClassDef) or not any(
        ast.unparse(base).rsplit(".", 1)[-1] in {"Enum", "StrEnum"} for base in declaration.bases
    ):
        return None
    values: set[str] = set()
    for node in declaration.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        names = [target.id for target in targets if isinstance(target, ast.Name)]
        if any(
            name.startswith("_") and name.endswith("_") and not name.startswith("__")
            for name in names
        ):
            return None
        if not any(not name.startswith("__") for name in names):
            continue
        if isinstance(value, ast.Tuple) and value.elts:
            value = value.elts[0]
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            return None
        values.add(value.value)
    return values or None


def check_shared_enums(app: Path, file: Path, glossary: str, problems: list[str]) -> None:
    for line, item in section_items(file, "共有する列挙値"):
        location = f"{glossary}:{line}"
        match = ENUM_PAIR.fullmatch(item)
        if match is None:
            problems.append(f"{location}: 列挙は - `コード参照` = `コード参照` で指定してください")
            continue
        left, right = match.groups()
        left_values, right_values = enum_values(app, left), enum_values(app, right)
        if left_values is None or right_values is None:
            problems.append(f"{location}: {left} / {right} の列挙値を読み取れません")
        elif left_values != right_values:
            problems.append(
                f"{location}: 列挙値が不一致です。"
                f"{left} のみ: {sorted(left_values - right_values)} / "
                f"{right} のみ: {sorted(right_values - left_values)}"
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
) -> dict[str, tuple[str, str]]:
    file = root / glossary
    if not file.is_file():
        problems.append(f"{glossary}: 用語集がありません")
        return {}

    terms: dict[str, tuple[str, str]] = {}
    seen: set[Model] = set()
    planned: set[str] = set()
    for location, (term, name_cell, category, module_cell, _, _) in read_rows(
        file, glossary, problems
    ):
        name, module = name_cell.strip("`"), module_cell.strip("`")
        if term in terms:
            problems.append(f"{location}: 業務語「{term}」が重複しています")
        terms[term] = (category, module)
        if category == "Concept":
            if name != "-":
                problems.append(f"{location}: Concept の型名とモジュール欄の形式を確認してください")
            elif (
                module not in {"-", "呼称"} and resolve_symbol(root / "backend/app", module) is None
            ):
                problems.append(f"{location}: 「{term}」のコード参照 {module} に実装がありません")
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
    check_shared_enums(root / "backend/app", file, glossary, problems)
    return terms


def check(root: Path) -> list[str]:
    read_module.cache_clear()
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
