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


