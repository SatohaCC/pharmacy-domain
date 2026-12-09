"""Z3 SMT ソルバーを用いた業務クリティカルな不変条件の形式検証テスト。"""

from __future__ import annotations

# z3-solver に型スタブが同梱されないため、外部型未定義を抑制する。
import z3  # type: ignore[import-untyped]


def _check_store_access_invariant(*, enforce_input_read_only: bool) -> z3.Solver:
    """テナント越境認可および店舗アクセス制御モデルの安全性違反を探索する。"""
    solver = z3.Solver()

    actor_tenant = z3.Int("actor_tenant")
    resource_tenant = z3.Int("resource_tenant")
    is_vendor = z3.Bool("is_vendor")
    is_corp_viewer = z3.Bool("is_corp_viewer")

    # 0=open, 1=preparing, 2=suspended, 3=closed, 4=preparation_cancelled
    business_status = z3.Int("business_status")
    solver.add(business_status >= 0, business_status <= 4)

    closed_view = z3.Bool("closed_view")
    input_read_only = z3.Bool("input_read_only")
    is_write_op = z3.Bool("is_write_op")

    tenant_ok = z3.Or(is_vendor, actor_tenant == resource_tenant)

    is_open_or_preparing = z3.Or(business_status == 0, business_status == 1)
    is_closed_or_suspended = z3.Or(business_status == 2, business_status == 3)

    # mode: 0=denied, 1=read_only, 2=full
    if enforce_input_read_only:
        mode = z3.If(
            is_open_or_preparing,
            z3.If(input_read_only, 1, 2),
            z3.If(z3.And(is_closed_or_suspended, closed_view), 1, 0),
        )
    else:
        # 変異モデル: system_input_status == READ_ONLY ガードを故意に欠落させた状態。
        mode = z3.If(
            is_open_or_preparing,
            2,
            z3.If(z3.And(is_closed_or_suspended, closed_view), 1, 0),
        )

    op_allowed = z3.If(is_write_op, mode == 2, mode != 0)
    viewer_allows = z3.Implies(is_corp_viewer, z3.Not(is_write_op))
    allowed = z3.And(tenant_ok, op_allowed, viewer_allows)

    # 必ず成立すべき安全性不変条件（全入力で破られてはならない）。
    safety_invariant = z3.And(
        z3.Implies(z3.And(z3.Not(is_vendor), actor_tenant != resource_tenant), z3.Not(allowed)),
        z3.Implies(business_status == 4, z3.Not(allowed)),
        z3.Implies(z3.And(is_closed_or_suspended, is_write_op), z3.Not(allowed)),
        z3.Implies(z3.And(input_read_only, is_write_op), z3.Not(allowed)),
        z3.Implies(z3.And(is_corp_viewer, is_write_op), z3.Not(allowed)),
    )

    solver.add(z3.Not(safety_invariant))
    return solver


def test_formal_tenant_and_store_access_invariant() -> None:
    """正常認可モデルは全入力で安全性不変条件を満たし、変異モデルは反例を検出すること。"""
    valid_solver = _check_store_access_invariant(enforce_input_read_only=True)
    assert valid_solver.check() == z3.unsat

    mutated_solver = _check_store_access_invariant(enforce_input_read_only=False)
    assert mutated_solver.check() == z3.sat
    model = mutated_solver.model()
    assert z3.is_true(model.eval(z3.Bool("input_read_only")))
    assert z3.is_true(model.eval(z3.Bool("is_write_op")))


def _check_last_corp_admin_invariant(*, guard_min_admins: int) -> z3.Solver:
    """最後のアクティブ法人管理者ロックアウト防止モデルの違反を探索する。"""
    solver = z3.Solver()

    active_admins = z3.Int("active_admins")
    # 初期状態は必ず 1 人以上のアクティブ法人管理者が存在する。
    solver.add(active_admins >= 1)

    # 1 人の管理者を降格・無効化・期限切れにする操作の実行可否と遷移後人数。
    can_remove = active_admins >= guard_min_admins
    next_active_admins = z3.If(can_remove, active_admins - 1, active_admins)

    # 不変条件: 操作後も少なくとも 1 人のアクティブ法人管理者が残ること。
    solver.add(next_active_admins <= 0)
    return solver


def test_formal_last_corporation_admin_protection() -> None:
    """active_admins > 1 ガードはロックアウトを防ぎ、>= 1 へ緩めると反例が出ること。"""
    valid_solver = _check_last_corp_admin_invariant(guard_min_admins=2)
    assert valid_solver.check() == z3.unsat

    mutated_solver = _check_last_corp_admin_invariant(guard_min_admins=1)
    assert mutated_solver.check() == z3.sat
    model = mutated_solver.model()
    assert model.eval(z3.Int("active_admins")).as_long() == 1


def _check_half_open_interval_invariant(*, strict_upper_bound: bool) -> z3.Solver:
    """半開区間 [valid_from, valid_to) の重なり判定と隣接非重複の矛盾を探索する。"""
    solver = z3.Solver()

    s1, e1 = z3.Ints("s1 e1")
    s2, e2 = z3.Ints("s2 e2")
    has_end1, has_end2 = z3.Bools("has_end1 has_end2")
    day = z3.Int("day")

    solver.add(z3.Implies(has_end1, s1 < e1))
    solver.add(z3.Implies(has_end2, s2 < e2))

    if strict_upper_bound:
        in_r1 = z3.And(s1 <= day, z3.Implies(has_end1, day < e1))
        in_r2 = z3.And(s2 <= day, z3.Implies(has_end2, day < e2))
    else:
        # 変異モデル: 終了日を含めてしまう閉区間バグ (day <= e1)。
        in_r1 = z3.And(s1 <= day, z3.Implies(has_end1, day <= e1))
        in_r2 = z3.And(s2 <= day, z3.Implies(has_end2, day < e2))

    # 1) 共通日 day が存在するなら EffectiveDateRange.overlaps の論理式も必ず True。
    overlaps_formula = z3.And(
        z3.Implies(has_end2, s1 < e2),
        z3.Implies(has_end1, s2 < e1),
    )
    # 2) 隣接区間 (e1 == s2) には共通日 day が存在しない。
    adjacent = z3.And(has_end1, e1 == s2)

    violation = z3.Or(
        z3.And(in_r1, in_r2, z3.Not(overlaps_formula)),
        z3.And(adjacent, in_r1, in_r2),
    )
    solver.add(violation)
    return solver


def test_formal_half_open_date_range_invariants() -> None:
    """半開区間モデルは無反例となり、閉区間へ変異させると隣接日の反例を検出すること。"""
    valid_solver = _check_half_open_interval_invariant(strict_upper_bound=True)
    assert valid_solver.check() == z3.unsat

    mutated_solver = _check_half_open_interval_invariant(strict_upper_bound=False)
    assert mutated_solver.check() == z3.sat
    model = mutated_solver.model()
    assert model.eval(z3.Int("day")).as_long() == model.eval(z3.Int("e1")).as_long()
    assert model.eval(z3.Int("e1")).as_long() == model.eval(z3.Int("s2")).as_long()
