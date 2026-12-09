import sqlite3

from alembic import context
from sqlalchemy.engine import Connection

from app.infrastructure.config import load_settings
from app.infrastructure.persistence.database import (
    create_app_engine,
    database_url,
    metadata,
    migration_connection,
)


def run_with_connection(connection: Connection) -> None:
    """既存接続を使ってマイグレーションを実行する。"""
    # マイグレーション中のバックフィルやダウングレードでは追記専用テーブルの更新・削除を許可する。
    connection = connection.execution_options(allow_append_only_mutation=True)
    if connection.dialect.name == "sqlite" and not connection.in_transaction():
        raw = connection.connection.dbapi_connection
        if isinstance(raw, sqlite3.Connection):
            raw.execute("PRAGMA foreign_keys=OFF")
            try:
                context.configure(connection=connection, target_metadata=metadata)
                with context.begin_transaction():
                    context.run_migrations()
                    violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                    if violations:
                        raise RuntimeError(
                            f"マイグレーション後に外部キー整合性違反があります: {violations}"
                        )
            finally:
                raw.execute("PRAGMA foreign_keys=ON")
            return

    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations() -> None:
    """オンライン／オフラインモードに応じてマイグレーションを実行する。"""
    connection = context.config.attributes.get("connection")
    if connection is not None:
        run_with_connection(connection)
        return

    database_target = load_settings().effective_database_target
    if context.is_offline_mode():
        context.configure(url=database_url(database_target), target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_app_engine(database_target)
    try:
        with migration_connection(engine) as connection:
            run_with_connection(connection)
    finally:
        engine.dispose()


run_migrations()
