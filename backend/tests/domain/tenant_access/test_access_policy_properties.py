"""店舗アクセス制御と操作権限ポリシーのプロパティベーステスト。"""

from __future__ import annotations

from typing import cast

from hypothesis import given
from hypothesis import strategies as st

from app.domain.tenant_access.value_objects import (
    StoreAccessMode,
    StoreBusinessState,
    StoreSystemInputState,
    TenantOperation,
    evaluate_store_access_mode,
)

_BUSINESS_STATES = st.sampled_from(list(StoreBusinessState))
_INPUT_STATES = st.sampled_from(list(StoreSystemInputState))
_OPERATIONS = st.sampled_from(list(TenantOperation))


@given(
    business_status=_BUSINESS_STATES,
    closed_view=st.booleans(),
    system_input_status=_INPUT_STATES,
    operation=_OPERATIONS,
)
def test_store_access_mode_and_operation_invariants(
    business_status: StoreBusinessState,
    closed_view: bool,
    system_input_status: StoreSystemInputState,
    operation: TenantOperation,
) -> None:
    """営業状態・入力状態・閲覧オプションの全組み合わせでアクセス制御不変条件を満たすこと。"""
    mode = evaluate_store_access_mode(
        business_status,
        closed_view_option_enabled=closed_view,
        system_input_status=system_input_status,
    )
    allowed = operation.is_allowed_in_store_mode(mode)

    # 準備中止店舗はオプションや入力状態にかかわらず常にアクセス不可。
    if business_status == StoreBusinessState.PREPARATION_CANCELLED:
        assert mode == StoreAccessMode.DENIED

    # 営業中・準備中は入力状態が ENABLED なら FULL、READ_ONLY なら READ_ONLY になる。
    if business_status in (StoreBusinessState.OPEN, StoreBusinessState.PREPARING):
        expected_mode = (
            StoreAccessMode.FULL
            if system_input_status == StoreSystemInputState.ENABLED
            else StoreAccessMode.READ_ONLY
        )
        assert mode == expected_mode

    # 閉店・休止は閲覧オプションで READ_ONLY / DENIED が決まり、FULL にならない。
    if business_status in (StoreBusinessState.CLOSED, StoreBusinessState.SUSPENDED):
        assert mode == (StoreAccessMode.READ_ONLY if closed_view else StoreAccessMode.DENIED)
        # 直前の assert で mode が READ_ONLY / DENIED に絞り込まれ、strict_equality が
        # FULL との比較を重なりなしと判定するため、型だけを広げて同じ比較を残す。
        assert cast(StoreAccessMode, mode) != StoreAccessMode.FULL

    # 閲覧専用モードでは薬歴閲覧のみ許可され、書込・確定・設定変更はすべて拒否される。
    if operation == TenantOperation.MEDICATION_HISTORY_READ:
        assert allowed == (mode != StoreAccessMode.DENIED)
    else:
        assert allowed == (mode == StoreAccessMode.FULL)
