"""環境変数とアプリケーション設定の読み込み。"""

import os
from dataclasses import dataclass, field

_DEFAULT_CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
_DEFAULT_DEV_JWT_SECRET = "dev-only-pharmacy-domain-vendor-auth-secret-key-min-32"
_MIN_JWT_SECRET_LENGTH = 32
_VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})


@dataclass(frozen=True, slots=True)
class Settings:
    """アプリケーションの実行時設定。"""

    app_name: str = "Template API"
    service_name: str = "template-backend"
    cors_origins: list[str] = field(default_factory=lambda: list(_DEFAULT_CORS_ORIGINS))
    docs_enabled: bool = True
    log_level: str = "INFO"
    database_path: str = "data/app.db"
    database_url: str | None = None
    jwt_secret_key: str = _DEFAULT_DEV_JWT_SECRET
    jwt_issuer: str = "pharmacy-domain"
    auth_cookie_secure: bool = False
    client_cert_auth_enabled: bool = False
    client_cert_tenant_header: str = "X-Client-Cert-Corporation-Key"
    client_cert_fingerprint_header: str = "X-Client-Cert-Fingerprint"
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str | None = None

    @property
    def effective_database_target(self) -> str:
        """接続先 URL が指定されていれば優先し、未指定時は SQLite パスを返す。"""
        if self.database_url is not None and self.database_url.strip():
            return self.database_url.strip()
        return self.database_path

    @property
    def effective_otel_service_name(self) -> str:
        """OTel サービス名が未指定なら application の service_name を返す。"""
        if self.otel_service_name is not None and self.otel_service_name.strip():
            return self.otel_service_name.strip()
        return self.service_name


def _parse_bool(raw: str) -> bool:
    normalized = raw.strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    raise ValueError(f"不正な真偽値設定です: {raw}")


def _parse_log_level(raw: str) -> str:
    normalized = raw.strip().upper()
    if normalized not in _VALID_LOG_LEVELS:
        raise ValueError(f"不正なログレベル設定です: {raw}")
    return normalized


def _parse_cors_origins(raw: str) -> list[str]:
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    return origins or list(_DEFAULT_CORS_ORIGINS)


def _parse_jwt_secret_key(raw: str | None) -> str:
    if raw is None:
        return _DEFAULT_DEV_JWT_SECRET
    secret = raw.strip()
    if len(secret) < _MIN_JWT_SECRET_LENGTH:
        raise ValueError(f"JWT_SECRET_KEY は {_MIN_JWT_SECRET_LENGTH} 文字以上で設定してください。")
    return secret


def load_settings() -> Settings:
    """環境変数からサポート対象の設定を読み込む。"""
    raw_cors = os.environ.get("CORS_ORIGINS", "")
    raw_docs = os.environ.get("DOCS_ENABLED", "")
    raw_log = os.environ.get("LOG_LEVEL", "")
    raw_db = os.environ.get("DATABASE_PATH", "")
    raw_db_url = os.environ.get("DATABASE_URL", "")
    raw_jwt_secret = os.environ.get("JWT_SECRET_KEY")
    raw_jwt_issuer = os.environ.get("JWT_ISSUER", "")
    raw_cookie_secure = os.environ.get("AUTH_COOKIE_SECURE", "")
    raw_client_cert_enabled = os.environ.get("CLIENT_CERT_AUTH_ENABLED", "")
    raw_client_cert_header = os.environ.get("CLIENT_CERT_TENANT_HEADER", "")
    raw_client_cert_fingerprint_header = os.environ.get("CLIENT_CERT_FINGERPRINT_HEADER", "")
    raw_otel_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    raw_otel_service_name = os.environ.get("OTEL_SERVICE_NAME", "")
    raw_otel_enabled = os.environ.get("OTEL_ENABLED", "")

    cors_origins = (
        _parse_cors_origins(raw_cors) if raw_cors.strip() else list(_DEFAULT_CORS_ORIGINS)
    )
    docs_enabled = _parse_bool(raw_docs) if raw_docs.strip() else True
    log_level = _parse_log_level(raw_log) if raw_log.strip() else "INFO"
    database_path = raw_db.strip() if raw_db.strip() else "data/app.db"
    database_url = raw_db_url.strip() or None
    jwt_secret_key = _parse_jwt_secret_key(raw_jwt_secret)
    jwt_issuer = raw_jwt_issuer.strip() if raw_jwt_issuer.strip() else "pharmacy-domain"
    auth_cookie_secure = _parse_bool(raw_cookie_secure) if raw_cookie_secure.strip() else False
    client_cert_auth_enabled = (
        _parse_bool(raw_client_cert_enabled) if raw_client_cert_enabled.strip() else False
    )
    client_cert_tenant_header = (
        raw_client_cert_header.strip()
        if raw_client_cert_header.strip()
        else "X-Client-Cert-Corporation-Key"
    )
    client_cert_fingerprint_header = (
        raw_client_cert_fingerprint_header.strip()
        if raw_client_cert_fingerprint_header.strip()
        else "X-Client-Cert-Fingerprint"
    )
    otel_exporter_otlp_endpoint = raw_otel_endpoint.strip() or None
    otel_service_name = raw_otel_service_name.strip() or None
    otel_enabled = (
        _parse_bool(raw_otel_enabled)
        if raw_otel_enabled.strip()
        else otel_exporter_otlp_endpoint is not None
    )

    return Settings(
        cors_origins=cors_origins,
        docs_enabled=docs_enabled,
        log_level=log_level,
        database_path=database_path,
        database_url=database_url,
        jwt_secret_key=jwt_secret_key,
        jwt_issuer=jwt_issuer,
        auth_cookie_secure=auth_cookie_secure,
        client_cert_auth_enabled=client_cert_auth_enabled,
        client_cert_tenant_header=client_cert_tenant_header,
        client_cert_fingerprint_header=client_cert_fingerprint_header,
        otel_enabled=otel_enabled,
        otel_exporter_otlp_endpoint=otel_exporter_otlp_endpoint,
        otel_service_name=otel_service_name,
    )
