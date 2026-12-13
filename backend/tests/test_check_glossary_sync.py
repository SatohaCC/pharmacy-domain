"""用語集と実装の双方向検査を CLI から確認する。"""

import subprocess
import sys
from pathlib import Path

import pytest

CHECKER = Path(__file__).resolve().parents[2] / "scripts" / "check-glossary-sync.py"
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
