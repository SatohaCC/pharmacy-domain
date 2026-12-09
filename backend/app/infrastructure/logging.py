"""構造化 JSON ログとリクエスト ID コンテキスト管理。"""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime

from opentelemetry import trace
from sqlalchemy.exc import SQLAlchemyError

request_id_context: ContextVar[str] = ContextVar("request_id", default="-")


def contains_database_error(exc: BaseException | None) -> bool:
    """例外またはその原因に SQLAlchemy の例外が含まれるかを返す。"""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, SQLAlchemyError):
            return True
        seen.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return False


class JsonLogFormatter(logging.Formatter):
    """ログレコードを構造化 JSON 文字列へ整形するフォーマッタ。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_context.get(),
            "message": record.getMessage(),
        }
        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            payload["trace_id"] = f"{span_context.trace_id:032x}"
            payload["span_id"] = f"{span_context.span_id:016x}"
        structured_fields = getattr(record, "structured_fields", None)
        if isinstance(structured_fields, dict):
            payload.update(structured_fields)
        if record.exc_info:
            exc_type, exc, tb = record.exc_info
            if exc_type is not None and contains_database_error(exc):
                # DB ドライバーの例外メッセージには列の値が含まれることがある。
                payload["exception"] = "".join(traceback.format_tb(tb)) + exc_type.__name__
            else:
                payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str) -> logging.Logger:
    """アプリケーションロガーを初期化する。"""
    logger = logging.getLogger("app")
    logger.setLevel(log_level)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
    else:
        for existing_handler in logger.handlers:
            existing_handler.setFormatter(JsonLogFormatter())

    return logger
