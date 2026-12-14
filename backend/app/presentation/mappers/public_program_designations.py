"""公費指定の公開契約と API 入出力の変換。"""

from app.application.store.contracts import (
    PublicProgramDesignationItem,
    PublicProgramKindValue,
    RegisterPublicProgramDesignationInput,
    UpdatePublicProgramDesignationInput,
)
from app.presentation.dto.public_program_designations import (
    PublicProgramDesignationListResponse,
    PublicProgramDesignationResponse,
    RegisterPublicProgramDesignationRequest,
    UpdatePublicProgramDesignationRequest,
)


def to_register_input(
    body: RegisterPublicProgramDesignationRequest, *, recorded_by: str
) -> RegisterPublicProgramDesignationInput:
    """登録リクエストを公開入力契約へ変換する。"""
    return RegisterPublicProgramDesignationInput(
        kind=body.kind,  # type: ignore[arg-type]
        number=body.number,
        authority=body.authority,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        confirmed=body.confirmed,
        predecessor_id=body.predecessor_id,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_update_input(
    body: UpdatePublicProgramDesignationRequest, *, recorded_by: str
) -> UpdatePublicProgramDesignationInput:
    """更新リクエストを公開入力契約へ変換する。"""
    return UpdatePublicProgramDesignationInput(
        number=body.number,
        authority=body.authority,
        valid_from=body.valid_from,
        valid_to=body.valid_to,
        confirmed=body.confirmed,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_kind_value(kind: str | None) -> PublicProgramKindValue | None:
    """一覧絞込の制度種別を公開入力契約へ変換する。"""
    return kind  # type: ignore[return-value]


def to_designation_response(
    item: PublicProgramDesignationItem,
) -> PublicProgramDesignationResponse:
    """指定の公開結果を API レスポンスへ変換する。"""
    return PublicProgramDesignationResponse(
        id=item.id,
        store_id=item.store_id,
        corporation_id=item.corporation_id,
        kind=item.kind,
        number=item.number,
        authority=item.authority,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        confirmed=item.confirmed,
        predecessor_id=item.predecessor_id,
        recorded_at=item.recorded_at,  # type: ignore[arg-type]
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_designation_list_response(
    items: tuple[PublicProgramDesignationItem, ...],
) -> PublicProgramDesignationListResponse:
    """指定履歴を一覧レスポンスへ変換する。"""
    return PublicProgramDesignationListResponse(
        items=[to_designation_response(item) for item in items],
        total=len(items),
    )
