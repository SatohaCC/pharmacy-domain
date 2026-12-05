"""法人テーブルに英数字 6 文字の corporation_key を追加し既存行へ初期値を採番する。"""

import hashlib

import sqlalchemy as sa
from alembic import op

revision = "0028_corporation_key"
down_revision = "0027_care_settings_and_events"
branch_labels = None
depends_on = None

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _derive_key(seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    number = int.from_bytes(digest[:8], "big")
    chars: list[str] = []
    base = len(_ALPHABET)
    for _ in range(6):
        chars.append(_ALPHABET[number % base])
        number //= base
    return "".join(chars)


def upgrade() -> None:
    """corporation_key カラム追加・既存法人への一意 Key 付与・NOT NULL と一意制約設定。"""
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # 親テーブル corporations を DROP/recreate すると既存トランザクション内の FK と競合するため
        # SQLite では server_default 付き ADD COLUMN で直接 NOT NULL カラムを追加する。
        op.add_column(
            "corporations",
            sa.Column("corporation_key", sa.Text(), nullable=False, server_default=""),
        )
    else:
        op.add_column("corporations", sa.Column("corporation_key", sa.Text(), nullable=True))

    rows = bind.execute(sa.text("SELECT id FROM corporations ORDER BY created_at, id")).fetchall()
    used_keys: set[str] = set()
    for row in rows:
        corp_id = str(row[0])
        attempt = 0
        while True:
            seed = corp_id if attempt == 0 else f"{corp_id}:{attempt}"
            candidate = _derive_key(seed)
            if candidate not in used_keys:
                used_keys.add(candidate)
                break
            attempt += 1
        bind.execute(
            sa.text("UPDATE corporations SET corporation_key = :key WHERE id = :id"),
            {"key": candidate, "id": corp_id},
        )

    if bind.dialect.name != "sqlite":
        op.alter_column("corporations", "corporation_key", existing_type=sa.Text(), nullable=False)

    op.create_index(
        "uq_corporations_corporation_key",
        "corporations",
        ["corporation_key"],
        unique=True,
    )


def downgrade() -> None:
    """corporation_key の一意制約とカラムを削除する。"""
    op.drop_index("uq_corporations_corporation_key", table_name="corporations")
    op.drop_column("corporations", "corporation_key")
