"""薬歴コンテキスト識別子（identifiers.py）の配置と不変条件テスト。

Issue #836 に基づき、``CarePatientId``・``CareEventId`` が
``app.domain.medication_history.identifiers`` へ一元化されていること、
``model.py`` に定義・再公開が残っていないこと、``CareEvent`` の型ヒントが
正しく解決されること、および既存識別子を含む ``EntityId`` の不変条件を
AAA 形式で検証する。
"""

from dataclasses import FrozenInstanceError
from typing import get_type_hints

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.identifiers import EntityId
from app.domain.medication_history import identifiers, model
from app.domain.medication_history.identifiers import (
    CareEventLinkId,
    FollowUpRecordId,
    MedicationRevisionId,
)

_IDENTIFIERS_MODULE = "app.domain.medication_history.identifiers"


def _require_identifier_type(name: str) -> type[EntityId]:
    """identifiers モジュールに定義された EntityId サブクラスを取得する。"""
    id_type = getattr(identifiers, name, None)
    assert isinstance(id_type, type), f"{_IDENTIFIERS_MODULE} に {name} が定義されていません。"
    assert issubclass(id_type, EntityId), f"{name} は EntityId のサブクラスである必要があります。"
    return id_type


def _assert_entity_id_invariants(id_type: type[EntityId]) -> None:
    """EntityId 具象型の parse・空文字拒否・前後空白拒否・不変性を検証する。"""
    # 準備・操作: 前後空白を含む外部入力を parse で正規化する
    parsed = id_type.parse("  sample-01_A  ")

    # 検証: 正規化結果・文字列表現・値等価性が満たされること
    assert isinstance(parsed, id_type)
    assert parsed.value == "sample-01_A"
    assert str(parsed) == "sample-01_A"
    assert parsed == id_type("sample-01_A")

    # 操作・検証: 空文字・空白のみは直接生成・parse のいずれでも拒否されること
    for empty_value in ("", "   "):
        with pytest.raises(DomainValidationError) as exc_info:
            id_type(empty_value)
        assert exc_info.value.code == "INVALID_ID_FORMAT"

    with pytest.raises(DomainValidationError) as parsed_empty_exc:
        id_type.parse("   ")
    assert parsed_empty_exc.value.code == "INVALID_ID_FORMAT"

    # 操作・検証: 前後空白を含む直接生成は拒否されること
    for padded_value in (" sample-01", "sample-01 ", " sample-01 "):
        with pytest.raises(DomainValidationError) as padded_exc:
            id_type(padded_value)
        assert padded_exc.value.code == "INVALID_ID_FORMAT"

    # 操作・検証: 生成済みインスタンスは不変であり属性書き換えを拒否すること
    with pytest.raises(FrozenInstanceError):
        parsed.value = "other-02"  # type: ignore[misc]
    assert parsed.value == "sample-01_A"


@pytest.mark.parametrize("identifier_name", ["CarePatientId", "CareEventId"])
def test_care_identifiers_are_defined_in_identifiers_module(identifier_name: str) -> None:
    """CarePatientId・CareEventId が identifiers モジュールで EntityId 派生として定義される。"""
    # 準備・操作: identifiers モジュールから対象の識別子クラスを取得する
    id_type = _require_identifier_type(identifier_name)

    # 検証: identifiers モジュール自身の定義であり EntityId のサブクラスであること
    assert id_type.__module__ == _IDENTIFIERS_MODULE
    assert issubclass(id_type, EntityId)


@pytest.mark.parametrize("identifier_name", ["CarePatientId", "CareEventId"])
def test_care_identifiers_satisfy_entity_id_invariants(identifier_name: str) -> None:
    """CarePatientId・CareEventId が EntityId の不変条件を満たす。"""
    # 準備: identifiers モジュールから対象の識別子クラスを取得する
    id_type = _require_identifier_type(identifier_name)

    # 操作・検証: parse、空文字拒否、前後空白拒否、不変性を満たすこと
    _assert_entity_id_invariants(id_type)


@pytest.mark.parametrize("identifier_name", ["CarePatientId", "CareEventId"])
def test_model_does_not_define_or_reexport_care_identifiers(identifier_name: str) -> None:
    """model モジュールに CarePatientId・CareEventId が定義・再公開されていない。"""
    # 準備・操作: model モジュール上の属性有無を確認する
    exists_on_model = hasattr(model, identifier_name)

    # 検証: model モジュールに識別子が残存していないこと
    assert not exists_on_model, (
        f"app.domain.medication_history.model に {identifier_name} が残っています。"
    )


def test_care_event_type_hints_resolve_to_identifiers_module_types() -> None:
    """CareEvent の id・patient_id 型ヒントが identifiers 側の識別子型へ解決される。"""
    # 準備: identifiers モジュール側の期待する識別子型を取得する
    care_event_id_type = _require_identifier_type("CareEventId")
    care_patient_id_type = _require_identifier_type("CarePatientId")

    # 操作: CareEvent クラスの型ヒントを実行時解決する
    hints = get_type_hints(model.CareEvent)

    # 検証: id と patient_id がそれぞれ identifiers の識別子型へ解決されること
    assert hints["id"] is care_event_id_type
    assert hints["patient_id"] is care_patient_id_type


@pytest.mark.parametrize(
    "id_type",
    [MedicationRevisionId, CareEventLinkId, FollowUpRecordId],
)
def test_existing_identifiers_remain_importable_and_satisfy_invariants(
    id_type: type[EntityId],
) -> None:
    """既存識別子が引き続き identifiers から取得でき EntityId の不変条件を満たす。"""
    # 準備・検証: identifiers モジュールで定義された EntityId サブクラスであること
    assert id_type.__module__ == _IDENTIFIERS_MODULE
    assert issubclass(id_type, EntityId)

    # 操作・検証: parse、空文字拒否、前後空白拒否、不変性を満たすこと
    _assert_entity_id_invariants(id_type)
