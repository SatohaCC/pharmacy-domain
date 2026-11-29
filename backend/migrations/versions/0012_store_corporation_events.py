"""店舗の所属法人履歴を stores.corporation_id と store_events へ統合する。"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0012_store_corporation_events"
down_revision = "0011_create_stores"
branch_labels = None
depends_on = None

_STORES_CHECKS = (
    sa.CheckConstraint(
        "business_status IN ('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
    ),
    sa.CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
)


def _parse_utc(raw: str | datetime) -> datetime:
    parsed = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="microseconds")


def _parse_date(raw: date | str) -> date:
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    return date.fromisoformat(str(raw))


def _ensure_strictly_increasing(prev_dt: datetime | None, candidate_dt: datetime) -> datetime:
    if prev_dt is not None and candidate_dt <= prev_dt:
        return prev_dt + timedelta(microseconds=1)
    return candidate_dt


def _load_assignments_by_store(
    bind: sa.Connection,
    *,
    has_revisions: bool,
) -> dict[str, list[dict[str, Any]]]:
    if has_revisions:
        source = (
            "r.recorded_at, r.valid_from, r.valid_to, r.evidence, r.recorded_by "
            "FROM store_operator_assignments a "
            "JOIN store_operator_assignment_revisions r ON r.assignment_id = a.id "
            "ORDER BY a.store_id ASC, a.id ASC, r.recorded_at ASC"
        )
    else:
        source = (
            "a.recorded_at, a.valid_from, a.valid_to, a.evidence, a.recorded_by "
            "FROM store_operator_assignments a ORDER BY a.store_id ASC, a.id ASC"
        )
    rows = (
        bind.execute(
            sa.text(
                "SELECT a.id AS assignment_id, a.store_id, a.operator_corporation_id, " + source
            )
        )
        .mappings()
        .all()
    )
    by_assignment: dict[str, list[sa.RowMapping]] = {}
    for row in rows:
        by_assignment.setdefault(str(row["assignment_id"]), []).append(row)

    by_store: dict[str, list[dict[str, Any]]] = {}
    for assignment_id, revs in by_assignment.items():
        initial = revs[0]
        latest = revs[-1]
        store_id = str(initial["store_id"])
        by_store.setdefault(store_id, []).append(
            {
                "assignment_id": assignment_id,
                "store_id": store_id,
                "operator_corporation_id": str(initial["operator_corporation_id"]),
                "valid_from": _parse_date(latest["valid_from"]),
                "valid_to": _parse_date(latest["valid_to"])
                if latest["valid_to"] is not None
                else None,
                "initial_recorded_at": _parse_utc(str(initial["recorded_at"])),
                "initial_evidence": initial["evidence"],
                "initial_recorded_by": initial["recorded_by"],
            }
        )

    for assigns in by_store.values():
        assigns.sort(key=lambda a: (a["valid_from"], a["initial_recorded_at"], a["assignment_id"]))
        if not has_revisions:
            # 初期版では終了済みの割当の開始記録を、直前の割当の終了記録で補う。
            for previous, current, successor in reversed(
                list(zip(assigns, assigns[1:], assigns[2:], strict=False))
            ):
                if current["valid_to"] != successor["valid_from"]:
                    continue
                if previous["valid_to"] != current["valid_from"]:
                    continue
                current["initial_recorded_at"] = previous["initial_recorded_at"]
                for field in ("initial_evidence", "initial_recorded_by"):
                    # 空欄は上書きされないため、次の切替が空欄なら元の値を使える。
                    # 値が上書きされた場合、直前の終了記録に古い値が残っている可能性がある。
                    if current[field] is not None and successor[field] is not None:
                        current[field] = previous[field]
    return by_store


def upgrade() -> None:
    """stores.corporation_id と store_events(corporation_change) を追加する。"""
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    has_revisions = "store_operator_assignment_revisions" in tables

    # 0011 の初期版と中間版は、イベントの代わりに店舗スナップショットを保持する。
    event_source = "store_events" if "store_events" in tables else "store_history"
    effective_date = "effective_date" if event_source == "store_events" else "valid_from"

    assignments_by_store = _load_assignments_by_store(bind, has_revisions=has_revisions)
    old_events = (
        bind.execute(
            sa.text(
                f"SELECT sequence, store_id, kind, {effective_date} AS effective_date, name, "
                "business_status, system_input_status, evidence, recorded_at, recorded_by "
                f"FROM {event_source} ORDER BY sequence ASC"
            )
        )
        .mappings()
        .all()
    )
    events_by_store: dict[str, list[dict[str, Any]]] = {}
    for row in old_events:
        events_by_store.setdefault(str(row["store_id"]), []).append(dict(row))

    # 子テーブルを先に削除してから stores を再構築し、SQLite の FK 制約エラーを防ぐ。
    if has_revisions:
        op.drop_table("store_operator_assignment_revisions")
    op.drop_table("store_operator_assignments")
    op.drop_table(event_source)

    op.add_column("stores", sa.Column("corporation_id", sa.Text(), nullable=True))
    for store_id, assigns in assignments_by_store.items():
        active = next((a for a in reversed(assigns) if a["valid_to"] is None), assigns[-1])
        bind.execute(
            sa.text("UPDATE stores SET corporation_id = :corp_id WHERE id = :store_id"),
            {"corp_id": active["operator_corporation_id"], "store_id": store_id},
        )

    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "stores", recreate="always", table_args=_STORES_CHECKS
        ) as batch_op:
            batch_op.alter_column("corporation_id", existing_type=sa.Text(), nullable=False)
            batch_op.create_foreign_key(
                "fk_stores_corporation_id",
                "corporations",
                ["corporation_id"],
                ["id"],
            )
    else:
        op.alter_column("stores", "corporation_id", existing_type=sa.Text(), nullable=False)
        op.create_foreign_key(
            "fk_stores_corporation_id",
            "stores",
            "corporations",
            ["corporation_id"],
            ["id"],
        )
    op.create_index("idx_stores_corporation_id", "stores", ["corporation_id"])

    op.create_table(
        "store_events",
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=True),
        sa.Column("business_status", sa.Text(), nullable=True),
        sa.Column("system_input_status", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "business_status IS NULL OR business_status IN "
            "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
        ),
        sa.CheckConstraint(
            "system_input_status IS NULL OR system_input_status IN ('enabled', 'read_only')"
        ),
        sa.CheckConstraint(
            "kind IN ('registration', 'name_change', 'status_change', "
            "'system_input_status_change', 'corporation_change')"
        ),
        sa.CheckConstraint(
            "(kind = 'registration' AND name IS NOT NULL AND corporation_id IS NOT NULL "
            "AND business_status IS NOT NULL AND system_input_status IS NOT NULL) "
            "OR (kind = 'name_change' AND name IS NOT NULL) "
            "OR (kind = 'status_change' AND business_status IS NOT NULL) "
            "OR (kind = 'system_input_status_change' AND system_input_status IS NOT NULL) "
            "OR (kind = 'corporation_change' AND corporation_id IS NOT NULL)"
        ),
    )
    op.create_index("idx_store_events_store_seq", "store_events", ["store_id", "sequence"])

    store_events_tbl = sa.table(
        "store_events",
        sa.column("store_id", sa.Text()),
        sa.column("kind", sa.Text()),
        sa.column("effective_date", sa.Date()),
        sa.column("name", sa.Text()),
        sa.column("corporation_id", sa.Text()),
        sa.column("business_status", sa.Text()),
        sa.column("system_input_status", sa.Text()),
        sa.column("evidence", sa.Text()),
        sa.column("recorded_at", sa.Text()),
        sa.column("recorded_by", sa.Text()),
    )

    for store_id, store_rows in events_by_store.items():
        assigns = assignments_by_store.get(store_id, [])
        first_corp_id = assigns[0]["operator_corporation_id"] if assigns else None
        reg_items = [
            {
                "store_id": store_id,
                "kind": "registration",
                "effective_date": _parse_date(r["effective_date"]),
                "name": r["name"],
                "corporation_id": first_corp_id,
                "business_status": r["business_status"],
                "system_input_status": r["system_input_status"],
                "evidence": r["evidence"],
                "recorded_at": _parse_utc(str(r["recorded_at"])),
                "recorded_by": r["recorded_by"],
                "_order": (0, int(r["sequence"])),
            }
            for r in store_rows
            if str(r["kind"]) == "registration"
        ]
        other_items = [
            {
                "store_id": store_id,
                "kind": str(r["kind"]),
                "effective_date": _parse_date(r["effective_date"]),
                "name": r["name"],
                "corporation_id": None,
                "business_status": r["business_status"],
                "system_input_status": r["system_input_status"],
                "evidence": r["evidence"],
                "recorded_at": _parse_utc(str(r["recorded_at"])),
                "recorded_by": r["recorded_by"],
                "_order": (1, int(r["sequence"])),
            }
            for r in store_rows
            if str(r["kind"]) != "registration"
        ]
        corp_change_items = [
            {
                "store_id": store_id,
                "kind": "corporation_change",
                "effective_date": a["valid_from"],
                "name": None,
                "corporation_id": a["operator_corporation_id"],
                "business_status": None,
                "system_input_status": None,
                "evidence": a["initial_evidence"],
                "recorded_at": a["initial_recorded_at"],
                "recorded_by": a["initial_recorded_by"],
                "_order": (2, idx),
            }
            for idx, a in enumerate(assigns[1:])
        ]
        merged_tail = sorted(
            [*other_items, *corp_change_items],
            key=lambda item: (item["recorded_at"], item["_order"]),
        )
        prev_dt: datetime | None = None
        registration_date = reg_items[0]["effective_date"] if reg_items else None
        latest_status_date = registration_date
        rows_to_insert: list[dict[str, Any]] = []
        for item in [*reg_items, *merged_tail]:
            ts = _ensure_strictly_increasing(prev_dt, item["recorded_at"])
            prev_dt = ts
            effective_on = item["effective_date"]
            if not has_revisions and registration_date is not None:
                # 初期版で許可された登録前・営業状態の遡及変更を現行の有効期間に収める。
                effective_on = max(effective_on, registration_date)
                if item["kind"] == "status_change" and latest_status_date is not None:
                    effective_on = max(effective_on, latest_status_date)
                    latest_status_date = effective_on
            rows_to_insert.append(
                {
                    "store_id": item["store_id"],
                    "kind": item["kind"],
                    "effective_date": effective_on,
                    "name": item["name"],
                    "corporation_id": item["corporation_id"],
                    "business_status": item["business_status"],
                    "system_input_status": item["system_input_status"],
                    "evidence": item["evidence"],
                    "recorded_at": _format_utc(ts),
                    "recorded_by": item["recorded_by"],
                }
            )
        if rows_to_insert:
            bind.execute(sa.insert(store_events_tbl), rows_to_insert)
        if prev_dt is not None:
            current_updated_raw = bind.execute(
                sa.text("SELECT updated_at FROM stores WHERE id = :store_id"),
                {"store_id": store_id},
            ).scalar_one_or_none()
            if current_updated_raw is None or prev_dt > _parse_utc(str(current_updated_raw)):
                bind.execute(
                    sa.text("UPDATE stores SET updated_at = :updated_at WHERE id = :store_id"),
                    {"updated_at": _format_utc(prev_dt), "store_id": store_id},
                )


def downgrade() -> None:
    """0011_create_stores 相当のテーブル構成へ戻す。"""
    bind = op.get_bind()

    all_events = (
        bind.execute(
            sa.text(
                "SELECT sequence, store_id, kind, effective_date, name, corporation_id, "
                "business_status, system_input_status, evidence, recorded_at, recorded_by "
                "FROM store_events ORDER BY sequence ASC"
            )
        )
        .mappings()
        .all()
    )
    corp_events_by_store: dict[str, list[dict[str, Any]]] = {}
    preserved_events: list[dict[str, Any]] = []
    for row in all_events:
        item = dict(row)
        kind = str(item["kind"])
        if kind in ("registration", "corporation_change"):
            corp_events_by_store.setdefault(str(item["store_id"]), []).append(item)
        if kind != "corporation_change":
            preserved_events.append(item)

    op.drop_index("idx_store_events_store_seq", table_name="store_events")
    op.drop_table("store_events")

    op.drop_index("idx_stores_corporation_id", table_name="stores")
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "stores", recreate="always", table_args=_STORES_CHECKS
        ) as batch_op:
            batch_op.drop_column("corporation_id")
    else:
        op.drop_constraint("fk_stores_corporation_id", "stores", type_="foreignkey")
        op.drop_column("stores", "corporation_id")

    op.create_table(
        "store_events",
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("business_status", sa.Text(), nullable=True),
        sa.Column("system_input_status", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "business_status IS NULL OR business_status IN "
            "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
        ),
        sa.CheckConstraint(
            "system_input_status IS NULL OR system_input_status IN ('enabled', 'read_only')"
        ),
        sa.CheckConstraint(
            "kind IN ('registration', 'name_change', 'status_change', 'system_input_status_change')"
        ),
        sa.CheckConstraint(
            "(kind = 'registration' AND name IS NOT NULL AND business_status IS NOT NULL "
            "AND system_input_status IS NOT NULL) "
            "OR (kind = 'name_change' AND name IS NOT NULL) "
            "OR (kind = 'status_change' AND business_status IS NOT NULL) "
            "OR (kind = 'system_input_status_change' AND system_input_status IS NOT NULL)"
        ),
    )
    op.create_index("idx_store_events_store_seq", "store_events", ["store_id", "sequence"])

    if preserved_events:
        store_events_v1_tbl = sa.table(
            "store_events",
            sa.column("store_id", sa.Text()),
            sa.column("kind", sa.Text()),
            sa.column("effective_date", sa.Date()),
            sa.column("name", sa.Text()),
            sa.column("business_status", sa.Text()),
            sa.column("system_input_status", sa.Text()),
            sa.column("evidence", sa.Text()),
            sa.column("recorded_at", sa.Text()),
            sa.column("recorded_by", sa.Text()),
        )
        bind.execute(
            sa.insert(store_events_v1_tbl),
            [
                {
                    "store_id": str(ev["store_id"]),
                    "kind": str(ev["kind"]),
                    "effective_date": _parse_date(ev["effective_date"]),
                    "name": ev["name"],
                    "business_status": ev["business_status"],
                    "system_input_status": ev["system_input_status"],
                    "evidence": ev["evidence"],
                    "recorded_at": str(ev["recorded_at"]),
                    "recorded_by": ev["recorded_by"],
                }
                for ev in preserved_events
            ],
        )

    op.create_table(
        "store_operator_assignments",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column(
            "operator_corporation_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_store_operator_assignments_store",
        "store_operator_assignments",
        ["store_id"],
    )
    op.create_index(
        "idx_store_operator_assignments_corp",
        "store_operator_assignments",
        ["operator_corporation_id"],
    )

    op.create_table(
        "store_operator_assignment_revisions",
        sa.Column(
            "assignment_id",
            sa.Text(),
            sa.ForeignKey("store_operator_assignments.id"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_store_operator_revisions_period",
        "store_operator_assignment_revisions",
        ["assignment_id", "valid_from"],
    )

    assignments_tbl = sa.table(
        "store_operator_assignments",
        sa.column("id", sa.Text()),
        sa.column("store_id", sa.Text()),
        sa.column("operator_corporation_id", sa.Text()),
    )
    revisions_tbl = sa.table(
        "store_operator_assignment_revisions",
        sa.column("assignment_id", sa.Text()),
        sa.column("recorded_at", sa.Text()),
        sa.column("valid_from", sa.Date()),
        sa.column("valid_to", sa.Date()),
        sa.column("evidence", sa.Text()),
        sa.column("recorded_by", sa.Text()),
    )

    assignments_to_insert: list[dict[str, Any]] = []
    revisions_to_insert: list[dict[str, Any]] = []
    for store_id, evs in corp_events_by_store.items():
        for idx, ev in enumerate(evs):
            assignment_id = f"migrated-{store_id}-{ev['sequence']}"
            valid_from = _parse_date(ev["effective_date"])
            start_dt = _parse_utc(str(ev["recorded_at"]))
            assignments_to_insert.append(
                {
                    "id": assignment_id,
                    "store_id": store_id,
                    "operator_corporation_id": str(ev["corporation_id"]),
                }
            )
            revisions_to_insert.append(
                {
                    "assignment_id": assignment_id,
                    "recorded_at": _format_utc(start_dt),
                    "valid_from": valid_from,
                    "valid_to": None,
                    "evidence": ev["evidence"],
                    "recorded_by": ev["recorded_by"],
                }
            )
            if idx + 1 < len(evs):
                next_ev = evs[idx + 1]
                end_dt = _ensure_strictly_increasing(
                    start_dt, _parse_utc(str(next_ev["recorded_at"]))
                )
                revisions_to_insert.append(
                    {
                        "assignment_id": assignment_id,
                        "recorded_at": _format_utc(end_dt),
                        "valid_from": valid_from,
                        "valid_to": _parse_date(next_ev["effective_date"]),
                        "evidence": next_ev["evidence"],
                        "recorded_by": next_ev["recorded_by"],
                    }
                )
    if assignments_to_insert:
        bind.execute(sa.insert(assignments_tbl), assignments_to_insert)
    if revisions_to_insert:
        bind.execute(sa.insert(revisions_tbl), revisions_to_insert)
