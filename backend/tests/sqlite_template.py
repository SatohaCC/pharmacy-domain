"""テスト用の Alembic head 適用済み SQLite テンプレート DB を管理する。"""

import atexit
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.infrastructure.persistence.database import create_app_engine, migration_connection

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_ALEMBIC_INI = _BACKEND_DIR / "alembic.ini"


@lru_cache(maxsize=1)
def _build_head_template_db() -> Path:
    """プロセス内で 1 回だけ Alembic head 適用済み SQLite テンプレートを生成する。"""
    template_dir = Path(tempfile.mkdtemp(prefix="pharmacy-sqlite-template-"))
    atexit.register(shutil.rmtree, template_dir, ignore_errors=True)
    template_path = template_dir / "head_template.db"

    config = Config(str(_ALEMBIC_INI))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))

    engine = create_app_engine(str(template_path))
    try:
        with migration_connection(engine) as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()

    return template_path


def prepare_head_sqlite_db(target_path: str | Path) -> Path:
    """head 適用済み SQLite テンプレートをコピーしてテスト用 DB を用意する。"""
    destination = Path(target_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_build_head_template_db(), destination)
    return destination
