"""固定シードによる法人集約の決定論的シミュレーションテスト。"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.corporate.entities import Corporation
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import CorporateAddress, CorporationName, RepresentativeName
from app.domain.corporate.value_objects import (
    CorporationCategory,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange


@dataclass(frozen=True)
class SimulationResult:
    """決定論的シミュレーションの最終状態と操作トレース。"""

    seed: int
    corporation: Corporation
    history: tuple[CorporationRevision, ...]
    trace: tuple[str, ...]


def _snapshot_from(corporation: Corporation, revision: CorporationRevision) -> CorporationSnapshot:
    return CorporationSnapshot(
        corporation_id=corporation.id,
        corporation_key=corporation.corporation_key,
        category=corporation.category,
        name=revision.name,
        representative_name=revision.representative_name,
        corporate_number=revision.corporate_number,
        address=revision.address,
        status=revision.status,
        usage_status=revision.usage_status,
        period=revision.period,
        created_at=corporation.created_at,
        updated_at=corporation.updated_at,
        recorded_at=revision.recorded_at,
        source_recorded_at=revision.recorded_at,
        kind=revision.kind,
        surviving_corporation_id=revision.surviving_corporation_id,
    )


def _default_invariant_check(
    corporation: Corporation,
    history: list[CorporationRevision],
    previous_history: tuple[CorporationRevision, ...],
) -> None:
    if corporation.updated_at < corporation.created_at:
        raise AssertionError("updated_at が created_at より前になっています。")
    if len(history) < len(previous_history):
        raise AssertionError("履歴長が減少しています。")
    if tuple(history[: len(previous_history)]) != previous_history:
        raise AssertionError("過去の履歴エントリが改変されました。")
    for idx in range(1, len(history)):
        if history[idx].recorded_at < history[idx - 1].recorded_at:
            raise AssertionError("履歴の recorded_at が単調非減少ではありません。")
    if corporation.category == CorporationCategory.INDIVIDUAL and any(
        rev.corporate_number is not None for rev in history
    ):
        raise AssertionError("個人区分に法人番号が設定されています。")


def run_corporation_simulation(
    seed: int,
    steps: int = 40,
    *,
    invariant_hook: Callable[
        [int, Corporation, list[CorporationRevision], tuple[CorporationRevision, ...]], None
    ]
    | None = None,
) -> SimulationResult:
    """固定シードの PRNG と決定論的クロックで法人集約の操作列を再生する。"""
    rng = random.Random(seed)
    base_time = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
    current_time = base_time
    base_date = date(2026, 1, 1)

    category = rng.choice([CorporationCategory.CORPORATION, CorporationCategory.INDIVIDUAL])
    corp_id = CorporationId(f"sim-corp-{seed}")
    corporation = Corporation.register(
        id=corp_id,
        category=category,
        name=CorporationName("初期薬局"),
        address=CorporateAddress("東京都千代田区1-1"),
        recorded_at=AwareDatetime(current_time),
        representative_name=RepresentativeName("代表 太郎"),
    )
    history: list[CorporationRevision] = [
        corporation.registration(EffectiveDateRange(valid_from=base_date))
    ]
    corporation.validate_registration(history[0])
    trace: list[str] = [f"register:{category.value}"]

    for step in range(1, steps + 1):
        current_time += timedelta(minutes=rng.randint(1, 120))
        recorded_at = AwareDatetime(current_time)
        effective_date = base_date + timedelta(days=rng.randint(0, 60))
        baseline = _snapshot_from(corporation, history[-1])
        previous_snapshot = tuple(history)
        action = rng.choice(["update_profile", "usage_status", "dissolve"])

        try:
            if action == "update_profile":
                revision = corporation.update_profile(
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                    baseline=baseline,
                    name=CorporationName(f"薬局-{step}"),
                )
                corporation = corporation.after_recording(revision)
                history.append(revision)
                trace.append(f"{step}:update_profile:ok")
            elif action == "usage_status":
                next_usage = rng.choice(
                    [CorporationUsageStatus.ACTIVE, CorporationUsageStatus.SUSPENDED]
                )
                revision = corporation.record_usage_status_change(
                    next_usage,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                    baseline=baseline,
                )
                corporation = corporation.after_recording(revision)
                history.append(revision)
                trace.append(f"{step}:usage_status:{next_usage.value}:ok")
            else:
                was_dissolved = corporation.status == CorporationStatus.DISSOLVED
                revision = corporation.change_status(
                    CorporationStatus.DISSOLVED,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                    baseline=baseline,
                )
                corporation = corporation.after_recording(revision)
                history.append(revision)
                assert not was_dissolved
                trace.append(f"{step}:dissolve:ok")
        except DomainError as exc:
            # 解散後の状態変更・利用開始は必ずドメイン例外で拒否されること。
            trace.append(f"{step}:{action}:rejected:{exc.code}")

        try:
            _default_invariant_check(corporation, history, previous_snapshot)
            if invariant_hook is not None:
                invariant_hook(step, corporation, history, previous_snapshot)
        except AssertionError as exc:
            raise AssertionError(f"不変条件違反 (seed={seed}, step={step}): {exc}") from exc

    return SimulationResult(
        seed=seed,
        corporation=corporation,
        history=tuple(history),
        trace=tuple(trace),
    )


def test_deterministic_simulation_reproduces_identical_results_for_same_seed() -> None:
    """同一シードで 2 回シミュレーション実行したときトレースと最終状態が完全一致すること。"""
    first = run_corporation_simulation(seed=20261209, steps=50)
    second = run_corporation_simulation(seed=20261209, steps=50)

    assert first.trace == second.trace
    assert first.corporation == second.corporation
    assert first.history == second.history
    assert len(first.history) >= 2


@pytest.mark.parametrize("seed", [101, 202, 303, 404, 505])
def test_deterministic_simulation_preserves_invariants_across_seeds(seed: int) -> None:
    """複数シードの連続操作でも法人集約の不変条件が維持されること。"""
    result = run_corporation_simulation(seed=seed, steps=40)
    assert result.corporation.updated_at >= result.corporation.created_at
    assert len(result.history) <= 41


def test_deterministic_simulation_reports_reproducible_seed_on_violation() -> None:
    """不変条件違反を検出したとき再現可能な seed と step を含むエラーを送出すること。"""

    def break_at_step_three(
        step: int,
        _corp: Corporation,
        _history: list[CorporationRevision],
        _prev: tuple[CorporationRevision, ...],
    ) -> None:
        if step == 3:
            raise AssertionError("意図的な不変条件破損")

    with pytest.raises(AssertionError, match=r"seed=777, step=3"):
        run_corporation_simulation(seed=777, steps=10, invariant_hook=break_at_step_three)
