"""薬局認定の公開契約と API 入出力の変換。"""

from app.application.store.contracts import (
    ConfirmPharmacyRecognitionInput,
    PharmacyRecognitionItem,
    PharmacyRecognitionKindValue,
    PharmacyRecognitionStatusValue,
    RegisterPharmacyRecognitionInput,
    UpdatePharmacyRecognitionInput,
)
from app.presentation.dto.pharmacy_recognitions import (
    ConfirmPharmacyRecognitionRequest,
    PharmacyRecognitionListResponse,
    PharmacyRecognitionResponse,
    RegisterPharmacyRecognitionRequest,
    UpdatePharmacyRecognitionRequest,
)


def to_register_input(
    body: RegisterPharmacyRecognitionRequest, *, recorded_by: str
) -> RegisterPharmacyRecognitionInput:
    """登録リクエストを公開入力契約へ変換する。"""
    return RegisterPharmacyRecognitionInput(
        kind=body.kind,  # type: ignore[arg-type]
        authority=body.authority,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        status=body.status,  # type: ignore[arg-type]
        predecessor_id=body.predecessor_id,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_update_input(
    body: UpdatePharmacyRecognitionRequest, *, recorded_by: str
) -> UpdatePharmacyRecognitionInput:
    """更新リクエストを公開入力契約へ変換する。"""
    return UpdatePharmacyRecognitionInput(
        authority=body.authority,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        status=body.status,  # type: ignore[arg-type]
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_confirm_input(
    body: ConfirmPharmacyRecognitionRequest, *, recorded_by: str
) -> ConfirmPharmacyRecognitionInput:
    """認定確認リクエストを公開入力契約へ変換する。終了日の明示的な null と省略を区別する。"""
    return ConfirmPharmacyRecognitionInput(
        authority=body.authority,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        evidence=body.evidence,
        recorded_by=recorded_by,
        update_valid_to="valid_to" in body.model_fields_set,
    )


def to_kind_value(kind: str | None) -> PharmacyRecognitionKindValue | None:
    """一覧絞込の認定区分を公開入力契約へ変換する。"""
    return kind  # type: ignore[return-value]


def to_status_value(status: str | None) -> PharmacyRecognitionStatusValue | None:
    """一覧絞込の確認状態を公開入力契約へ変換する。"""
    return status  # type: ignore[return-value]


def to_recognition_response(
    item: PharmacyRecognitionItem,
) -> PharmacyRecognitionResponse:
    """薬局認定の公開結果を API レスポンスへ変換する。"""
    return PharmacyRecognitionResponse(
        id=item.id,
        store_id=item.store_id,
        corporation_id=item.corporation_id,
        kind=item.kind,
        authority=item.authority,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        status=item.status,
        predecessor_id=item.predecessor_id,
        recorded_at=item.recorded_at,  # type: ignore[arg-type]
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_recognition_list_response(
    items: tuple[PharmacyRecognitionItem, ...],
) -> PharmacyRecognitionListResponse:
    """薬局認定履歴を一覧レスポンスへ変換する。"""
    return PharmacyRecognitionListResponse(
        items=[to_recognition_response(item) for item in items],
        total=len(items),
    )
