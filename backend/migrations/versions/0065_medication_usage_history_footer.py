"""既存フッター設定へ使用薬剤履歴（表示ON）を補完する（#828）。

本マイグレーション適用時点の既存設定は medication_usage_history が存在しなかった時期の保存であり、
キーの欠落は意図的な非表示ではない。そのため既存設定へは表示ONで補完する。以後の保存では
キーの欠落がそのまま非表示を意味し、解決処理で無条件に補完することはない。
"""

import json
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0065_medication_usage_history_footer"
down_revision = "0064_prescription_matrix_footer"
branch_labels = None
depends_on = None

_NEW_KEY = "medication_usage_history"


def _as_footer_list(raw: object) -> list[dict[str, object]] | None:
    """JSON 列の値をフッター項目の辞書リストへ正規化する（不正な形式は None）。"""
    if raw is None:
        return None
    if isinstance(raw, str):
        try:
            parsed: object = json.loads(raw)
        except json.JSONDecodeError:
            return None
        raw = parsed
    if not isinstance(raw, list):
        return None
    return [item for item in raw if isinstance(item, dict)]


def _lacks_new_key(items: list[dict[str, object]]) -> bool:
    return all(item.get("key") != _NEW_KEY for item in items)


def _remove_new_key(items: list[dict[str, object]]) -> list[dict[str, object]] | None:
    """旧版で有効な項目が残らない場合は設定継承へ戻す。"""
    updated = [item for item in items if item.get("key") != _NEW_KEY]
    return updated if any(item.get("visible") is True for item in updated) else None


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _update_personal(connection: sa.Connection, table: sa.Table, *, remove_new_key: bool) -> None:
    """個人設定のフッター JSON から新キーを補完（または除去）する。"""
    rows = connection.execute(
        sa.select(table.c.tenant_id, table.c.user_id, table.c.footer_display)
    ).all()
    for row in rows:
        items = _as_footer_list(row.footer_display)
        if items is None:
            continue
        if remove_new_key:
            if _lacks_new_key(items):
                continue
            updated = _remove_new_key(items)
        else:
            if not _lacks_new_key(items):
                continue
            updated = [*items, {"key": _NEW_KEY, "visible": True}]
        connection.execute(
            sa.update(table)
            .where(table.c.tenant_id == row.tenant_id, table.c.user_id == row.user_id)
            .values(footer_display=updated)
        )


def _revise_latest_revisions(
    connection: sa.Connection, table: sa.Table, *, remove_new_key: bool
) -> None:
    """スコープごとの最新設定改訂へ新キーを補完（または除去）した新規改訂を追加する。

    設定改訂は追記専用のため既存行は書き換えず、最新行の複製を新規改訂として追加する。
    """
    rows = connection.execute(sa.select(table).order_by(table.c.sequence)).all()
    latest: dict[tuple[object, object], dict[str, object]] = {}
    for row in rows:
        mapping = dict(row._mapping)
        latest[(mapping["tenant_id"], mapping["store_id"])] = mapping
    for mapping in latest.values():
        items = _as_footer_list(mapping.get("footer_display"))
        if items is None:
            continue
        if remove_new_key:
            if _lacks_new_key(items):
                continue
            updated = _remove_new_key(items)
        else:
            if not _lacks_new_key(items):
                continue
            updated = [*items, {"key": _NEW_KEY, "visible": True}]
        new_row = {key: value for key, value in mapping.items() if key != "sequence"}
        new_row["version"] = uuid.uuid4().hex
        new_row["footer_display"] = updated
        new_row["recorded_at"] = _now_iso()
        connection.execute(sa.insert(table).values(new_row))


def upgrade() -> None:
    """既存の店舗・法人設定の最新改訂と個人設定へ使用薬剤履歴（表示ON）を補完する。"""
    connection = op.get_bind()
    metadata = sa.MetaData()
    revisions = sa.Table("care_settings_revisions", metadata, autoload_with=connection)
    personal = sa.Table("care_personal_settings", metadata, autoload_with=connection)
    _update_personal(connection, personal, remove_new_key=False)
    _revise_latest_revisions(connection, revisions, remove_new_key=False)


def downgrade() -> None:
    """補完した使用薬剤履歴を個人設定と最新改訂から除く。"""
    connection = op.get_bind()
    metadata = sa.MetaData()
    revisions = sa.Table("care_settings_revisions", metadata, autoload_with=connection)
    personal = sa.Table("care_personal_settings", metadata, autoload_with=connection)
    _update_personal(connection, personal, remove_new_key=True)
    _revise_latest_revisions(connection, revisions, remove_new_key=True)
