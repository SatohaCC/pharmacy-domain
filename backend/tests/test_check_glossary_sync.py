"""用語集と実装の双方向検査を CLI から確認する。"""

import subprocess
import sys
from pathlib import Path

import pytest

CHECKER = (
    Path(__file__).resolve().parents[2]
    / ".agents"
    / "skills"
    / "domain-glossary-sync"
    / "scripts"
    / "check-glossary-sync.py"
)
HEADER = (
    "| 業務語 | 型名 | 分類 | モジュール | 定義・不変条件（1行） | 備考・混同注意 |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
)


def write(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    write(tmp_path, "docs/pharmacy/glossary.md", HEADER)
    write(
        tmp_path,
        "docs/pharmacy/01-organization/glossary.md",
        HEADER
        + "| 店舗 | `Store` | Entity | `store/entities.py` | 店舗の業務単位 | — |\n"
        + "| 開設者 | `-` | Concept | `-` | 法人が担う役割 | — |\n"
        + "| グループ判定 | `GroupAssessment` | Planned | `-` | 基準日時点の判定結果 | — |\n",
    )
    write(tmp_path, "docs/pharmacy/02-reference/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/03-patient-coverage/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/04-prescription-dispensing/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/05-pharmaceutical-care/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/06-home-care/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/07-reimbursement-billing/glossary.md", HEADER)
    write(tmp_path, "docs/pharmacy/08-inventory-retail/glossary.md", HEADER)
    write(
        tmp_path,
        "backend/app/domain/store/entities.py",
        "from abc import ABC, abstractmethod\n"
        "class _Private: pass\n"
        "class Base(ABC):\n    @abstractmethod\n    def validate(self): ...\n"
        "class Store(Base):\n    def validate(self): pass\n",
    )
    return tmp_path


def verify(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(CHECKER), "--root", str(repo)],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_tc06_scans_top_level_classes_and_reports_unclassified_modules(repo: Path) -> None:
    assert verify(repo).returncode == 0

    write(
        repo,
        "backend/app/domain/store/new_models.py",
        "from abc import ABC\nclass NewType(ABC): pass\n",
    )
    write(repo, "backend/app/domain/store/primitives.py", "class NewName: pass\n")

    result = verify(repo)
    assert result.returncode == 1
    assert "store/new_models.py::NewType" in result.stderr
    assert "分類ルール" in result.stderr
    assert "store/primitives.py::NewName" in result.stderr
    assert "未登録" in result.stderr


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("| 店舗 | `Missing` | Entity | `store/entities.py` | 定義 | — |", "実装がありません"),
        ("| 店舗 | `Store` | VO | `store/entities.py` | 定義 | — |", "正しい分類は Entity"),
        ("| 店舗 | `Store` | Entity | `staff/entities.py` | 定義 | — |", "実装がありません"),
        ("| 店舗 | `Store` | Entity | `store/entities.py` | 定義 |", "6列"),
        ("店舗 | `Store` | Entity | `store/entities.py` | 定義", "6列"),
        ("| 店舗 | `Store` | Concept | `-` | 定義 | — |", "Concept の型名とモジュール"),
        ("| 店舗 | `Store` | Entity | `store/entities.py` | 定義 | — |\n" * 2, "重複"),
    ],
)
def test_tc07_rejects_invalid_rows(repo: Path, row: str, message: str) -> None:
    write(repo, "docs/pharmacy/01-organization/glossary.md", HEADER + row + "\n")

    result = verify(repo)
    assert result.returncode == 1
    assert message in result.stderr


def test_tc07_checks_module_and_glossary_even_for_the_same_class_name(repo: Path) -> None:
    write(repo, "backend/app/domain/staff/entities.py", "class Store: pass\n")
    write(
        repo,
        "docs/pharmacy/glossary.md",
        HEADER + "| 店舗 | `Store` | Entity | `store/entities.py` | 定義 | — |\n",
    )

    result = verify(repo)
    assert result.returncode == 1
    assert "staff/entities.py::Store は未登録" in result.stderr
    assert "対象モジュールではありません" in result.stderr


def test_tc08_rejects_planned_type_implemented_in_another_context(repo: Path) -> None:
    assert verify(repo).returncode == 0

    write(repo, "backend/app/domain/facility_compliance/model.py", "class GroupAssessment: pass\n")

    result = verify(repo)
    assert result.returncode == 1
    assert "facility_compliance/model.py::GroupAssessment" in result.stderr
    assert "Planned から昇格" in result.stderr


def test_tc07_ignores_example_tables_inside_code_fences(repo: Path) -> None:
    write(repo, "docs/pharmacy/glossary.md", "```md\n" + HEADER + "```\n")

    result = verify(repo)
    assert result.returncode == 1
    assert "6列の用語表がありません" in result.stderr


def test_use_case_term_lists_are_not_checked_and_concept_members_are(repo: Path) -> None:
    glossary = repo / "docs/pharmacy/01-organization/glossary.md"
    use_case = "docs/pharmacy/01-organization/use-cases/register.md"
    write(repo, use_case, "# 登録\n\n## 用語\n\n- `未登録語`\n- `開設者`\n")
    assert verify(repo).returncode == 0

    reference = "domain/store/entities.py::Store.validate"
    glossary.write_text(
        glossary.read_text(encoding="utf-8").replace("Concept | `-`", f"Concept | `{reference}`"),
        encoding="utf-8",
    )
    assert verify(repo).returncode == 0

    file = repo / "backend/app/domain/store/entities.py"
    with file.open("a", encoding="utf-8") as code:
        code.write("    corporation_id: str\n")
    glossary.write_text(
        glossary.read_text(encoding="utf-8").replace("Store.validate", "Store.corporation_id"),
        encoding="utf-8",
    )
    assert verify(repo).returncode == 0

    file.write_text(
        file.read_text(encoding="utf-8").replace("corporation_id", "owner_id"), encoding="utf-8"
    )
    write(repo, use_case, "# 登録\n\n## 用語\n\n- `開設者`\n- `未登録語`\n")
    result = verify(repo)
    assert result.returncode == 1
    assert "「開設者」のコード参照" in result.stderr
    assert "Store.corporation_id に実装がありません" in result.stderr


@pytest.mark.parametrize("member", ["_validate_owner", "__post_init__"])
def test_accepts_declared_members_with_leading_underscores(repo: Path, member: str) -> None:
    glossary = repo / "docs/pharmacy/01-organization/glossary.md"
    glossary.write_text(
        glossary.read_text(encoding="utf-8").replace(
            "Concept | `-`", f"Concept | `domain/store/entities.py::Store.{member}`"
        ),
        encoding="utf-8",
    )
    file = repo / "backend/app/domain/store/entities.py"
    with file.open("a", encoding="utf-8") as code:
        code.write(f"    def {member}(self): ...\n")

    assert verify(repo).returncode == 0


@pytest.mark.parametrize(
    "member", ['PAUSED = "paused"', 'PAUSED: str = "paused"', '_PAUSED = "paused"']
)
def test_compares_shared_enum_values(repo: Path, member: str) -> None:
    for module, declaration in (
        ("store", '    OPEN = ("open", True)\n    CLOSED = ("closed", False)\n'),
        ("tenant_access", '    OPEN = "open"\n    CLOSED = "closed"\n'),
    ):
        write(
            repo,
            f"backend/app/domain/{module}/value_objects.py",
            "from enum import StrEnum\nclass Status(StrEnum):\n" + declaration,
        )
    glossary = repo / "docs/pharmacy/01-organization/glossary.md"
    with glossary.open("a", encoding="utf-8") as document:
        document.write(
            "| 営業状態 | `Status` | VO | `store/value_objects.py` | 定義 | — |\n"
            "| 判定用営業状態 | `Status` | VO | `tenant_access/value_objects.py` | 定義 | — |\n"
            "\n## 共有する列挙値\n\n"
            "- `domain/store/value_objects.py::Status` = "
            "`domain/tenant_access/value_objects.py::Status`\n"
        )
    assert verify(repo).returncode == 0

    file = repo / "backend/app/domain/tenant_access/value_objects.py"
    with file.open("a", encoding="utf-8") as code:
        code.write(f"    {member}\n")
    result = verify(repo)
    assert result.returncode == 1
    assert "列挙値が不一致" in result.stderr
    assert "tenant_access/value_objects.py::Status のみ: ['paused']" in result.stderr


@pytest.mark.parametrize(
    ("glossary", "package", "class_name"),
    [
        ("docs/pharmacy/02-reference/glossary.md", "external_parties", "MedicalInstitution"),
        (
            "docs/pharmacy/04-prescription-dispensing/glossary.md",
            "reception_entry",
            "Reception",
        ),
        (
            "docs/pharmacy/04-prescription-dispensing/glossary.md",
            "prescription",
            "PrescriptionDocument",
        ),
        (
            "docs/pharmacy/04-prescription-dispensing/glossary.md",
            "prescription_review",
            "SafetyCheckLog",
        ),
        (
            "docs/pharmacy/04-prescription-dispensing/glossary.md",
            "dispensing",
            "DispensingRecord",
        ),
        ("docs/pharmacy/06-home-care/glossary.md", "home_care", "HomeCareAgreement"),
        (
            "docs/pharmacy/07-reimbursement-billing/glossary.md",
            "reimbursement",
            "ReimbursementStatement",
        ),
        (
            "docs/pharmacy/07-reimbursement-billing/glossary.md",
            "payment",
            "PaymentStatement",
        ),
        (
            "docs/pharmacy/07-reimbursement-billing/glossary.md",
            "billing_claim",
            "MonthlyReceipt",
        ),
        ("docs/pharmacy/08-inventory-retail/glossary.md", "inventory", "PurchaseOrder"),
        ("docs/pharmacy/08-inventory-retail/glossary.md", "retail", "RetailProduct"),
    ],
)
def test_monitors_registered_packages_for_unregistered_and_planned_types(
    repo: Path, glossary: str, package: str, class_name: str
) -> None:
    """追加した用語集パッケージで未登録と Planned 昇格漏れを検知する。"""
    write(
        repo,
        glossary,
        HEADER + f"| 対象型 | `{class_name}` | Planned | `-` | 定義 | — |\n",
    )
    assert verify(repo).returncode == 0

    write(
        repo,
        f"backend/app/domain/{package}/entities.py",
        f"class {class_name}: pass\n",
    )

    result = verify(repo)
    assert result.returncode == 1
    assert f"{glossary}: {package}/entities.py::{class_name} は未登録です" in result.stderr
    assert "Planned から昇格してください" in result.stderr


@pytest.mark.parametrize(
    ("glossary", "module", "class_name", "category", "standard_module"),
    [
        (
            "docs/pharmacy/05-pharmaceutical-care/glossary.md",
            "medication_history/model.py",
            "NsipsChangePolicy",
            "VO",
            "medication_history/value_objects.py",
        ),
        (
            "docs/pharmacy/01-organization/glossary.md",
            "corporate/services.py",
            "CorporateRelationValidationRule",
            "VO",
            "corporate/value_objects.py",
        ),
        (
            "docs/pharmacy/01-organization/glossary.md",
            "store/history.py",
            "StoreHistory",
            "VO",
            "store/value_objects.py",
        ),
        (
            "docs/pharmacy/01-organization/glossary.md",
            "tenant_access/value_objects.py",
            "JobTitleName",
            "Primitive",
            "tenant_access/primitives.py",
        ),
    ],
)
def test_ac05_rejects_non_standard_placement_without_exemption_and_accepts_standard_file(
    repo: Path,
    glossary: str,
    module: str,
    class_name: str,
    category: str,
    standard_module: str,
) -> None:
    """AC-05 反証テスト: 免除に頼る標準外配置・別標準ファイル配置を拒否し、標準配置は通す。

    Issue #887 の検査器実装前は、CLASSIFICATIONS の免除が残っているため未実装により失敗する。
    """
    glossary_path = repo / glossary
    original_glossary = glossary_path.read_text(encoding="utf-8")
    write(repo, f"backend/app/domain/{module}", f"class {class_name}: pass\n")
    glossary_path.write_text(
        original_glossary
        + f"| 配置検証対象 | `{class_name}` | {category} | `{module}` | 定義 | — |\n",
        encoding="utf-8",
    )

    rejected = verify(repo)
    assert rejected.returncode == 1
    assert f"{module}::{class_name}" in rejected.stderr

    (repo / "backend/app/domain" / module).unlink()
    write(repo, f"backend/app/domain/{standard_module}", f"class {class_name}: pass\n")
    glossary_path.write_text(
        original_glossary
        + f"| 配置検証対象 | `{class_name}` | {category} | `{standard_module}` | 定義 | — |\n",
        encoding="utf-8",
    )

    accepted = verify(repo)
    assert accepted.returncode == 0


@pytest.mark.parametrize("filename", ["model.py", "services.py", "history.py"])
def test_ac05_reports_expected_standard_file_for_vo_in_non_standard_file(
    repo: Path,
    filename: str,
) -> None:
    """AC-05 反証テスト: 標準外ファイルに置いた新規VOを違反検出し期待配置先を示し、標準配置は通す。

    Issue #887 の配置検査実装前は、期待配置先（value_objects.py）の指摘が未実装のため失敗する。
    """
    glossary_path = repo / "docs/pharmacy/01-organization/glossary.md"
    original_glossary = glossary_path.read_text(encoding="utf-8")
    non_standard_module = f"store/{filename}"
    write(repo, f"backend/app/domain/{non_standard_module}", "class SamplePolicy: pass\n")
    glossary_path.write_text(
        original_glossary
        + f"| 検証用方針 | `SamplePolicy` | VO | `{non_standard_module}` | 定義 | — |\n",
        encoding="utf-8",
    )

    rejected = verify(repo)
    assert rejected.returncode == 1
    assert f"{non_standard_module}::SamplePolicy" in rejected.stderr
    assert "value_objects.py" in rejected.stderr

    (repo / "backend/app/domain" / non_standard_module).unlink()
    write(repo, "backend/app/domain/store/value_objects.py", "class SamplePolicy: pass\n")
    glossary_path.write_text(
        original_glossary
        + "| 検証用方針 | `SamplePolicy` | VO | `store/value_objects.py` | 定義 | — |\n",
        encoding="utf-8",
    )

    accepted = verify(repo)
    assert accepted.returncode == 0
