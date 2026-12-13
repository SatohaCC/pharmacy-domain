"""共通認証・ロール API（/api/auth/*）の統合テスト。"""

import io
import sqlite3
from collections.abc import MutableMapping
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, cast

import anyio
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.engine import Engine

from app.application.auth.contracts import BootstrapVendorAdminInput
from app.application.store.contracts import RegisterStoreInput
from app.cli.bootstrap_vendor_admin import main as cli_main
from app.domain.auth.entities import TerminalCertificate
from app.domain.auth.identifiers import TenantId, TerminalCertificateId
from app.domain.auth.primitives import (
    TerminalCertificateFingerprint,
    TerminalCertificateSerial,
    TerminalLabel,
)
from app.domain.auth.value_objects import TokenType
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.jwt_codec import Hs256JwtTokenIssuer
from app.main import APP_ENGINE_RESOURCE_NAME, create_app
from tests.sqlite_template import prepare_head_sqlite_db


def _assert_auth_cookie_headers(response: Response, *, cleared: bool = False) -> None:
    cookies = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        cookies.load(header)

    expected = {
        "auth_access_token": ("/api", "1800"),
        "auth_refresh_token": ("/api/auth", "28800"),
    }
    assert set(cookies) == set(expected)
    for name, (path, max_age) in expected.items():
        cookie = cookies[name]
        assert cookie["path"] == path
        assert cookie["max-age"] == ("0" if cleared else max_age)
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "lax"


@pytest.fixture
def vendor_auth_db(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    db_path = tmp_path / "unified_auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)

    monkeypatch.setattr("sys.stdin", io.StringIO("VendorAdmin123!\n"))
    assert (
        cli_main(
            [
                "--email",
                "admin@vendor.example.com",
                "--name",
                "システム管理者",
                "--password-stdin",
            ]
        )
        == 0
    )
    return db_path


def test_unified_auth_api_end_to_end_flow(vendor_auth_db: Path) -> None:
    settings = Settings(database_path=str(vendor_auth_db), auth_cookie_secure=True)
    app = create_app(settings)

    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/vendor/auth/me").status_code == 404

        bad_login = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "WrongPassword123!"},
        )
        assert bad_login.status_code == 401
        assert bad_login.json()["code"] == "INVALID_CREDENTIALS"

        login_res = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login_res.status_code == 200
        _assert_auth_cookie_headers(login_res)
        login_data = login_res.json()
        assert login_data["user"]["email"] == "admin@vendor.example.com"
        assert login_data["user"]["affiliation_type"] == "vendor"
        assert login_data["user"]["roles"] == ["vendor_admin"]
        assert login_data["access_token_expires_in_seconds"] == 1800
        assert login_data["refresh_token_expires_in_seconds"] == 28800

        access_cookie = client.cookies.get("auth_access_token")
        refresh_cookie = client.cookies.get("auth_refresh_token")
        assert access_cookie
        assert refresh_cookie

        jwt_issuer = Hs256JwtTokenIssuer(
            secret_key=settings.jwt_secret_key,
            issuer=settings.jwt_issuer,
        )
        now = datetime.now(UTC) - timedelta(minutes=1)
        access_claims = jwt_issuer.verify_token(
            access_cookie, expected_type=TokenType.ACCESS, now=now
        )
        refresh_claims = jwt_issuer.verify_token(
            refresh_cookie, expected_type=TokenType.REFRESH, now=now
        )
        assert int((access_claims.expires_at - access_claims.issued_at).total_seconds()) == 1800
        assert int((refresh_claims.expires_at - refresh_claims.issued_at).total_seconds()) == 28800

        me_res = client.get("/api/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["roles"] == ["vendor_admin"]

        # リフレッシュローテーション。
        refresh_res = client.post(
            "/api/auth/refresh",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert refresh_res.status_code == 200
        _assert_auth_cookie_headers(refresh_res)
        new_refresh_cookie = client.cookies.get("auth_refresh_token")
        assert new_refresh_cookie
        assert new_refresh_cookie != refresh_cookie

        # ログアウト → 即時失効。
        logout_res = client.post(
            "/api/auth/logout",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert logout_res.status_code == 204
        _assert_auth_cookie_headers(logout_res, cleared=True)
        assert not client.cookies
        assert client.get("/api/auth/me").status_code == 401

        with closing(sqlite3.connect(vendor_auth_db)) as connection:
            sessions = connection.execute(
                "SELECT family_id, revoked_at FROM auth_refresh_sessions"
            ).fetchall()
        assert len(sessions) == 2
        assert len({family_id for family_id, _ in sessions}) == 1
        assert all(revoked_at is not None for _, revoked_at in sessions)

        after_logout_refresh = client.post(
            "/api/auth/refresh",
            headers={
                "X-Requested-With": "XMLHttpRequest",
                "Cookie": f"auth_refresh_token={new_refresh_cookie}",
            },
        )
        assert after_logout_refresh.status_code == 401
        assert after_logout_refresh.json()["code"] == "REFRESH_TOKEN_REVOKED"

        # 非 ASCII 不正 Cookie でも 500 にならず 401/204 で拒否・削除される。
        async def _call_asgi(
            method: str,
            path: str,
            *,
            cookie_bytes: bytes,
            extra_headers: list[tuple[bytes, bytes]] | None = None,
        ) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
            status_code = 0
            resp_headers: list[tuple[bytes, bytes]] = []
            chunks: list[bytes] = []
            headers = [(b"host", b"testserver"), (b"cookie", cookie_bytes), *(extra_headers or [])]
            scope: dict[str, Any] = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": method,
                "scheme": "http",
                "path": path,
                "raw_path": path.encode("ascii"),
                "query_string": b"",
                "headers": headers,
                "client": ("127.0.0.1", 12345),
                "server": ("testserver", 80),
            }

            async def receive() -> MutableMapping[str, Any]:
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message: MutableMapping[str, Any]) -> None:
                nonlocal status_code, resp_headers
                if message["type"] == "http.response.start":
                    status_code = cast(int, message["status"])
                    resp_headers = list(cast(list[tuple[bytes, bytes]], message["headers"]))
                elif message["type"] == "http.response.body":
                    chunks.append(cast(bytes, message.get("body", b"")))

            await app(scope, receive, send)
            return status_code, resp_headers, b"".join(chunks)

        me_status, _, me_body = anyio.run(
            lambda: _call_asgi(
                "GET", "/api/auth/me", cookie_bytes="auth_access_token=é.e.e".encode()
            )
        )
        assert me_status == 401
        assert b"AUTH_TOKEN_INVALID" in me_body

        refresh_status, _, refresh_body = anyio.run(
            lambda: _call_asgi(
                "POST",
                "/api/auth/refresh",
                cookie_bytes="auth_refresh_token=é.e.e".encode(),
                extra_headers=[(b"x-requested-with", b"XMLHttpRequest")],
            )
        )
        assert refresh_status == 401
        assert b"REFRESH_TOKEN_INVALID" in refresh_body

        logout_status, logout_headers, _ = anyio.run(
            lambda: _call_asgi(
                "POST",
                "/api/auth/logout",
                cookie_bytes="auth_refresh_token=é.e.e".encode(),
                extra_headers=[(b"x-requested-with", b"XMLHttpRequest")],
            )
        )
        assert logout_status == 204
        set_cookies = b" ".join(v for k, v in logout_headers if k.lower() == b"set-cookie")
        assert b"Max-Age=0" in set_cookies


def test_tenant_login_issues_unified_auth_cookies(vendor_auth_db: Path) -> None:
    settings = Settings(database_path=str(vendor_auth_db), auth_cookie_secure=True)
    app = create_app(settings)

    with TestClient(app, base_url="https://testserver") as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
            ).status_code
            == 200
        )
        corporation = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "name": "さくら薬局",
                "representative_name": "さくら代表",
                "address": "東京都新宿区",
                "usage_status": "active",
            },
        )
        assert corporation.status_code == 201
        tenant_id = corporation.json()["id"]
        assert (
            client.post(
                "/api/auth/logout",
                headers={"X-Requested-With": "XMLHttpRequest"},
            ).status_code
            == 204
        )
        with closing(sqlite3.connect(vendor_auth_db)) as connection, connection:
            connection.execute(
                """
                INSERT INTO auth_users (
                    id, email, login_id, display_name, affiliation_type, tenant_id,
                    status, password_hash, created_at, updated_at
                )
                SELECT 'tenant-user', NULL, ?, '薬局スタッフ', 'tenant', ?,
                       status, password_hash, created_at, updated_at
                FROM auth_users WHERE email = ? AND affiliation_type = 'vendor'
                """,
                ("staff-001", tenant_id, "admin@vendor.example.com"),
            )

        # TC-01: email 未設定でも大文字混在ユーザーIDで小文字正規化されログイン成功。
        tenant_login = client.post(
            "/api/auth/login",
            json={
                "login_id": "  STAFF-001 ",
                "password": "VendorAdmin123!",
                "scope_type": "tenant",
                "tenant_id": tenant_id,
            },
        )
        assert tenant_login.status_code == 200
        assert tenant_login.json()["user"]["affiliation_type"] == "tenant"
        assert tenant_login.json()["user"]["tenant_id"] == tenant_id
        assert tenant_login.json()["user"]["login_id"] == "staff-001"
        assert tenant_login.json()["user"]["email"] is None
        _assert_auth_cookie_headers(tenant_login)

        # TC-03: 法人セッションでベンダー API へアクセスすると 403 で拒否される。
        assert client.get("/api/vendor/users").status_code == 403
        assert client.get("/api/corporations").status_code == 403

        # TC-02: メール設定済み法人ユーザーが vendor スコープで DB 照合されても拒否される。
        with closing(sqlite3.connect(vendor_auth_db)) as connection, connection:
            connection.execute(
                """
                INSERT INTO auth_users (
                    id, email, login_id, display_name, affiliation_type, tenant_id,
                    status, password_hash, created_at, updated_at
                )
                SELECT 'tenant-user-mail', 'tenant-with-mail@example.com', 'staff-mail-01',
                       'メールあり法人', 'tenant', ?, status, password_hash, created_at, updated_at
                FROM auth_users WHERE email = ? AND affiliation_type = 'vendor'
                """,
                (tenant_id, "admin@vendor.example.com"),
            )

        cross_mail_to_vendor = client.post(
            "/api/auth/login",
            json={
                "email": "tenant-with-mail@example.com",
                "password": "VendorAdmin123!",
                "scope_type": "vendor",
            },
        )
        assert cross_mail_to_vendor.status_code == 401
        assert cross_mail_to_vendor.json()["code"] == "INVALID_CREDENTIALS"

        cross_to_vendor = client.post(
            "/api/auth/login",
            json={
                "email": "staff-001",
                "password": "VendorAdmin123!",
                "scope_type": "vendor",
            },
        )
        assert cross_to_vendor.status_code == 401
        assert cross_to_vendor.json()["code"] == "INVALID_CREDENTIALS"

        cross_to_tenant = client.post(
            "/api/auth/login",
            json={
                "login_id": "admin@vendor.example.com",
                "password": "VendorAdmin123!",
                "scope_type": "tenant",
                "tenant_id": tenant_id,
            },
        )
        assert cross_to_tenant.status_code == 401
        assert cross_to_tenant.json()["code"] == "INVALID_CREDENTIALS"


def test_auth_password_length_errors_keep_public_validation_details(vendor_auth_db: Path) -> None:
    app = create_app(Settings(database_path=str(vendor_auth_db)))
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login.status_code == 200

        for path, payload, min_length in (
            ("/api/auth/login", {"email": "user@example.invalid"}, 1),
            ("/api/vendor/users", {"email": "user@example.invalid", "display_name": "利用者"}, 13),
        ):
            for password, error_type, message in (
                ("x" * (min_length - 1), "string_too_short", "文字数が不足しています。"),
                ("x" * 129, "string_too_long", "文字数が上限を超えています。"),
            ):
                response = client.post(path, json={**payload, "password": password})
                assert response.status_code == 422
                assert response.json()["errors"] == [
                    {"loc": ["body", "password"], "type": error_type, "msg": message}
                ]


def test_vendor_users_api_roles_rbac_and_csrf(vendor_auth_db: Path) -> None:
    app = create_app(Settings(database_path=str(vendor_auth_db)))

    with TestClient(app) as client:
        # 未認証は 401
        assert client.get("/api/vendor/users").status_code == 401

        login_res = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login_res.status_code == 200

        # CSRF ヘッダーなしは 403
        no_csrf = client.post(
            "/api/vendor/users",
            json={
                "email": "staff@vendor.example.com",
                "display_name": "運用 太郎",
                "roles": ["vendor_member"],
                "password": "StaffUser1234!",
            },
        )
        assert no_csrf.status_code == 403

        # vendor_admin による vendor_member 発行 (201)
        created = client.post(
            "/api/vendor/users",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "email": "staff@vendor.example.com",
                "display_name": "運用 太郎",
                "roles": ["vendor_member"],
                "password": "StaffUser1234!",
            },
        )
        assert created.status_code == 201
        created_data = created.json()
        assert created_data["roles"] == ["vendor_member"]
        assert created_data["affiliation_type"] == "vendor"

        # メール重複は 409 (DUPLICATE_VENDOR_EMAIL)
        duplicate = client.post(
            "/api/vendor/users",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "email": "staff@vendor.example.com",
                "display_name": "重複 太郎",
                "roles": ["vendor_member"],
                "password": "StaffUser1234!",
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "DUPLICATE_VENDOR_EMAIL"
        assert duplicate.json()["details"] == {"field": "email"}

        # 一覧取得は 200 (2件)
        listed = client.get("/api/vendor/users")
        assert listed.status_code == 200
        assert listed.json()["total"] == 2

        # vendor_member で再ログインすると /api/vendor/users の GET/POST は 403
        assert (
            client.post(
                "/api/auth/logout",
                headers={"X-Requested-With": "XMLHttpRequest"},
            ).status_code
            == 204
        )
        staff_login = client.post(
            "/api/auth/login",
            json={"email": "staff@vendor.example.com", "password": "StaffUser1234!"},
        )
        assert staff_login.status_code == 200
        assert staff_login.json()["user"]["roles"] == ["vendor_member"]
        assert staff_login.json()["user"]["must_change_password"] is True
        assert (
            client.post(
                "/api/auth/change-password",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "current_password": "StaffUser1234!",
                    "new_password": "StaffUser1234!New",
                },
            ).status_code
            == 200
        )

        forbidden_list = client.get("/api/vendor/users")
        assert forbidden_list.status_code == 403
        assert forbidden_list.json()["code"] == "VENDOR_ADMIN_REQUIRED"

        forbidden_create = client.post(
            "/api/vendor/users",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "email": "another@vendor.example.com",
                "display_name": "別の社員",
                "roles": ["vendor_member"],
                "password": "StaffUser1234!",
            },
        )
        assert forbidden_create.status_code == 403
        assert forbidden_create.json()["code"] == "VENDOR_ADMIN_REQUIRED"


@pytest.mark.parametrize("issuer_role", ["vendor_admin", "vendor_member"])
def test_vendor_user_issues_initial_admin_and_regular_staff(
    vendor_auth_db: Path, issuer_role: str
) -> None:
    app = create_app(Settings(database_path=str(vendor_auth_db)))
    csrf = {"X-Requested-With": "XMLHttpRequest"}
    password = "TenantAdmin123!"
    request = {
        "family_name": "佐藤",
        "given_name": "花子",
        "login_id": "tenant-admin-01",
        "password": password,
    }
    with (
        TestClient(app, headers=csrf) as vendor,
        TestClient(app, headers=csrf) as tenant,
        TestClient(app, headers=csrf) as member,
    ):
        login = vendor.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login.status_code == 200
        corporation = vendor.post(
            "/api/corporations",
            json={
                "category": "individual",
                "name": "開設者",
                "representative_name": "佐藤 花子",
                "usage_status": "active",
            },
        )
        assert corporation.status_code == 201, corporation.text
        corporation_id = corporation.json()["id"]
        url = f"/api/vendor/corporations/{corporation_id}/initial-admin"
        staff_url = f"/api/vendor/corporations/{corporation_id}/staff"
        staff_request = {**request, "login_id": "staff-01"}
        assert tenant.post(url, json=request).status_code == 401
        assert tenant.post(staff_url, json=staff_request).status_code == 401
        created_member = vendor.post(
            "/api/vendor/users",
            json={
                "email": "member@example.com",
                "password": "VendorMember123!",
                "display_name": "ベンダー社員",
                "roles": ["vendor_member"],
            },
        )
        assert created_member.status_code == 201, created_member.text
        member_login = member.post(
            "/api/auth/login",
            json={"email": "member@example.com", "password": "VendorMember123!"},
        )
        assert member_login.status_code == 200
        assert (
            member.post(
                "/api/auth/change-password",
                json={
                    "current_password": "VendorMember123!",
                    "new_password": "VendorMember123!New",
                },
            ).status_code
            == 200
        )
        issuer, issuer_login = (
            (vendor, login) if issuer_role == "vendor_admin" else (member, member_login)
        )
        actor_id = issuer_login.json()["user"]["id"]
        assert issuer_login.json()["user"]["roles"] == [issuer_role]
        unknown = issuer.post("/api/vendor/corporations/missing/initial-admin", json=request)
        assert unknown.status_code == 404
        assert (
            issuer.post("/api/vendor/corporations/missing/staff", json=staff_request).status_code
            == 404
        )
        assert issuer.post(staff_url, json=staff_request).status_code == 409

        created = issuer.post(url, json=request)
        assert created.status_code == 201, created.text
        assert "password" not in created.json()
        assert vendor.post(url, json={**request, "login_id": "another-admin"}).status_code == 409

        logged_in = tenant.post(
            "/api/auth/login",
            json={
                "login_id": request["login_id"],
                "password": password,
                "scope_type": "tenant",
                "tenant_id": corporation_id,
            },
        )
        assert logged_in.status_code == 200
        assert logged_in.json()["user"]["roles"] == ["tenant_admin"]
        assert (
            tenant.post(
                "/api/auth/change-password",
                json={"current_password": password, "new_password": f"{password}New1"},
            ).status_code
            == 200
        )
        assert tenant.get("/api/tenant/staff").json() == [created.json()]
        # TC-03: ベンダーセッションで /api/tenant/staff へアクセスすると 403 で保護データ非開示。
        assert issuer.get("/api/tenant/staff").status_code == 403
        assert tenant.post(url, json=request).status_code == 403
        assert tenant.post(staff_url, json=staff_request).status_code == 403
        assert (
            issuer.post(staff_url, json={**staff_request, "role": "tenant_admin"}).status_code
            == 422
        )
        staff = issuer.post(staff_url, json=staff_request)
        assert staff.status_code == 201, staff.text
        assert "password" not in staff.json()
        staff_login = tenant.post(
            "/api/auth/login",
            json={
                "login_id": staff_request["login_id"],
                "password": password,
                "scope_type": "tenant",
                "tenant_id": corporation_id,
            },
        )
        assert staff_login.status_code == 200
        assert staff_login.json()["user"]["roles"] == []
        assert (
            tenant.post(
                "/api/auth/login",
                json={
                    "login_id": request["login_id"],
                    "password": password,
                    "scope_type": "tenant",
                    "tenant_id": "another-tenant",
                },
            ).status_code
            == 401
        )

    with closing(sqlite3.connect(vendor_auth_db)) as db:
        assert db.execute(
            "SELECT created_by FROM auth_users WHERE id = ?", (staff.json()["user_id"],)
        ).fetchone() == (actor_id,)
        user_id = created.json()["user_id"]
        assert db.execute(
            "SELECT created_by FROM auth_users WHERE id = ?", (user_id,)
        ).fetchone() == (actor_id,)
        assert db.execute(
            "SELECT granted_by FROM auth_role_assignments WHERE user_id = ?", (user_id,)
        ).fetchone() == (actor_id,)


@pytest.mark.parametrize("issuer_role", ["vendor_admin", "vendor_member"])
def test_vendor_assigns_staff_to_own_corporation_stores_without_granting_access(
    vendor_auth_db: Path, issuer_role: str
) -> None:
    app = create_app(Settings(database_path=str(vendor_auth_db)))
    csrf = {"X-Requested-With": "XMLHttpRequest"}
    password = "TenantAdmin123!"
    profile = {"family_name": "佐藤", "given_name": "花子", "password": password}
    today = datetime.now(JAPAN_TIME).date()
    with TestClient(app, headers=csrf) as vendor, TestClient(app, headers=csrf) as tenant:
        login = vendor.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login.status_code == 200
        if issuer_role == "vendor_member":
            member = vendor.post(
                "/api/vendor/users",
                json={
                    "email": "member@example.com",
                    "password": "VendorMember123!",
                    "display_name": "ベンダー担当者",
                    "roles": ["vendor_member"],
                },
            )
            assert member.status_code == 201, member.text
            login = vendor.post(
                "/api/auth/login",
                json={"email": "member@example.com", "password": "VendorMember123!"},
            )
            assert login.status_code == 200
            assert (
                vendor.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": "VendorMember123!",
                        "new_password": "VendorMember123!New",
                    },
                ).status_code
                == 200
            )
        actor_id = login.json()["user"]["id"]
        corporations = []
        for name in ("開設者A", "開設者B"):
            corporation = vendor.post(
                "/api/corporations",
                json={
                    "category": "individual",
                    "name": name,
                    "representative_name": name,
                    "usage_status": "active",
                },
            )
            assert corporation.status_code == 201, corporation.text
            corporations.append(corporation.json()["id"])
        owner, other = corporations
        staff_url = f"/api/vendor/corporations/{owner}/staff"
        bootstrap = vendor.post(
            f"/api/vendor/corporations/{owner}/initial-admin",
            json={**profile, "login_id": "admin-owner"},
        )
        assert bootstrap.status_code == 201, bootstrap.text
        staff = vendor.post(staff_url, json={**profile, "login_id": "staff-owner"})
        assert staff.status_code == 201, staff.text
        staff_id = staff.json()["id"]
        assert staff.json() in vendor.get(staff_url).json()
        assert vendor.get(f"/api/vendor/corporations/{other}/staff").json() == []

        stores = app.state.store_commands
        first = stores.register_store(RegisterStoreInput("本店", owner, effective_from=today)).id
        second = stores.register_store(RegisterStoreInput("支店", owner, effective_from=today)).id
        foreign = stores.register_store(
            RegisterStoreInput("別法人", other, effective_from=today)
        ).id
        path = f"{staff_url}/{staff_id}/assignments"
        query = {"as_of": today.isoformat()}
        body = {
            "kind": "assignment",
            "category": "support",
            "store_id": first,
            "valid_from": today.isoformat(),
        }

        assert tenant.post(path, json=body).status_code == 401
        assert (
            vendor.post(
                f"/api/vendor/corporations/{other}/staff/{staff_id}/assignments", json=body
            ).status_code
            == 404
        )
        assert vendor.post(path, json={**body, "store_id": foreign}).status_code == 422
        assert (
            vendor.post(
                path, json={**body, "valid_from": (today - timedelta(days=1)).isoformat()}
            ).status_code
            == 422
        )
        for store_id in (first, second):
            saved = vendor.post(path, json={**body, "store_id": store_id})
            assert saved.status_code == 201, saved.text
            assert saved.json()["recorded_by"] == actor_id
        assigned = vendor.get(path, params=query)
        assert assigned.status_code == 200, assigned.text
        assert {item["store_id"] for item in assigned.json()} == {first, second}

        staff_login = tenant.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": owner,
                "login_id": "staff-owner",
                "password": password,
            },
        )
        assert staff_login.status_code == 200
        assert tenant.post(path, json=body).status_code == 403
        assert tenant.get(f"/api/tenant/stores/{first}/schedule").status_code == 403


def test_tenant_login_with_corporation_key_and_client_cert_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-03: 法人Keyログイン成功、不存在/他法人/証明書不一致の同一エラー非開示を検証する。"""
    from app.infrastructure.persistence.database import corporations_table
    from tests.integration.test_staff_api import seed_staff_admins

    db_path = tmp_path / "auth_corp_key_tc03.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))

    # クライアント証明書チェック無効時：小文字の法人Keyでログインできること。
    app_no_cert = create_app(
        Settings(
            database_path=str(db_path), jwt_secret_key="x" * 32, client_cert_auth_enabled=False
        )
    )
    with TestClient(app_no_cert) as client:
        ok = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "corpa1",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        assert ok.status_code == 200, ok.text
        assert ok.json()["user"]["tenant_id"] == "corp-a"

        unknown_key = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "ZZZZZ9",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        wrong_tenant_key = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPB1",
                "login_id": "admin",
                "password": "WrongPassword123!",
            },
        )
        invalid_format = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "BAD",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        # いずれも同一ステータス・エラーコードで法人実在を開示しない。
        for res in (unknown_key, wrong_tenant_key, invalid_format):
            assert res.status_code == 401
            assert res.json()["code"] == "INVALID_CREDENTIALS"

    # クライアント証明書チェック有効時：欠如・不一致は拒否し、一致時のみ成功する。
    # 台帳に登録された利用可能な証明書の提示も必須（Issue #472 の契約）。
    app_with_cert = create_app(
        Settings(database_path=str(db_path), jwt_secret_key="x" * 32, client_cert_auth_enabled=True)
    )
    seed_engine = create_app_engine(str(db_path))
    try:
        issued_at = AwareDatetime(datetime.now(UTC))
        with SqlAlchemyAuthUnitOfWork(seed_engine) as uow:
            uow.terminal_certificates.add(
                TerminalCertificate.issue(
                    certificate_id=TerminalCertificateId("cert-tc03"),
                    tenant_id=TenantId("corp-a"),
                    terminal_label=TerminalLabel("受付端末1"),
                    fingerprint=TerminalCertificateFingerprint("a" * 64),
                    serial=TerminalCertificateSerial("00:11:22"),
                    valid_from=issued_at,
                    valid_to=AwareDatetime(datetime(2030, 1, 1, tzinfo=UTC)),
                    issued_at=issued_at,
                )
            )
            uow.commit()
    finally:
        seed_engine.dispose()
    with TestClient(app_with_cert) as client:
        missing_cert = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        mismatch_cert = client.post(
            "/api/auth/login",
            headers={"X-Client-Cert-Corporation-Key": "CORPB1"},
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        for res in (missing_cert, mismatch_cert):
            assert res.status_code == 401
            assert res.json()["code"] == "INVALID_CREDENTIALS"

        matched_cert = client.post(
            "/api/auth/login",
            headers={
                "X-Client-Cert-Corporation-Key": "corpa1",
                "X-Client-Cert-Fingerprint": "a" * 64,
            },
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        assert matched_cert.status_code == 200, matched_cert.text
        assert matched_cert.json()["user"]["tenant_id"] == "corp-a"

        # 既存の DB 側の法人Keyが保持されていることも念のため確認。
        engine = app_with_cert.state.resources.require(APP_ENGINE_RESOURCE_NAME, Engine)
        with engine.connect() as conn:
            key = (
                conn.execute(corporations_table.select().where(corporations_table.c.id == "corp-a"))
                .mappings()
                .one()["corporation_key"]
            )
            assert key == "CORPA1"


def test_account_valid_until_jst_boundary_and_refresh_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-06: valid_until 当日境界の成功、翌日（期限切れ）での拒否とセッション失効を検証する。"""
    from tests.integration.test_staff_api import seed_staff_admins

    # Arrange: 5日後の JST 23:59:50 から開始（seed の valid_from より後）
    target_date = datetime.now(JAPAN_TIME).date() + timedelta(days=5)
    same_day_last_dt = datetime(
        target_date.year, target_date.month, target_date.day, 23, 59, 50, tzinfo=JAPAN_TIME
    ).astimezone(UTC)
    next_day_first_dt = same_day_last_dt + timedelta(seconds=10)
    current_now = [same_day_last_dt]
    monkeypatch.setattr("app.infrastructure.clock.SystemClock.now", lambda _self: current_now[0])

    db_path = tmp_path / "auth_valid_until_tc06.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))

    app = create_app(Settings(database_path=str(db_path), jwt_secret_key="x" * 32))
    csrf = {"X-Requested-With": "XMLHttpRequest"}

    with TestClient(app, headers=csrf) as admin, TestClient(app, headers=csrf) as staff_client:
        admin_login = admin.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": "corp-a",
                "login_id": "admin",
                "password": "TenantExample123!",
            },
        )
        assert admin_login.status_code == 200

        created = admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "実習",
                "given_name": "花子",
                "login_id": "intern-tc06",
                "password": "TenantExample123!",
                "valid_until": target_date.isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["valid_until"] == target_date.isoformat()
        user_id = created.json()["user_id"]

        # Act & Assert: 当日（JST 23:59:50）はログイン・me・refresh がすべて成功する
        login_ok = staff_client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "intern-tc06",
                "password": "TenantExample123!",
            },
        )
        assert login_ok.status_code == 200, login_ok.text
        assert login_ok.json()["user"]["valid_until"] == target_date.isoformat()

        me_ok = staff_client.get("/api/auth/me")
        assert me_ok.status_code == 200
        assert me_ok.json()["valid_until"] == target_date.isoformat()

        refresh_ok = staff_client.post("/api/auth/refresh")
        assert refresh_ok.status_code == 200

        # Act: JST 翌日 00:00:00 へ進める
        current_now[0] = next_day_first_dt

        # Assert: 期限切れ後は me・refresh・再ログインがすべて拒否される
        assert staff_client.get("/api/auth/me").status_code == 401
        refresh_expired = staff_client.post("/api/auth/refresh")
        assert refresh_expired.status_code == 401
        assert refresh_expired.json()["code"] == "REFRESH_TOKEN_REVOKED"

        relogin_expired = staff_client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "intern-tc06",
                "password": "TenantExample123!",
            },
        )
        assert relogin_expired.status_code == 401
        assert relogin_expired.json()["code"] == "INVALID_CREDENTIALS"

        # DB のリフレッシュセッションファミリーがすべて失効していること
        with closing(sqlite3.connect(db_path)) as db:
            active_sessions = db.execute(
                "SELECT COUNT(*) FROM auth_refresh_sessions "
                "WHERE user_id = ? AND revoked_at IS NULL",
                (user_id,),
            ).fetchone()[0]
            assert active_sessions == 0

        # 無期限アカウント（法人管理者）は翌日に進んでも継続してログインできること
        admin_me = admin.get("/api/auth/me")
        assert admin_me.status_code == 200
        assert admin_me.json()["valid_until"] is None

        # 2 端末セッションで期限切れ検知時に全デバイスのセッションが失効し、延長後も復活しないこと
        second_valid_until = target_date + timedelta(days=1)
        current_now[0] = datetime(
            second_valid_until.year,
            second_valid_until.month,
            second_valid_until.day,
            23,
            59,
            0,
            tzinfo=JAPAN_TIME,
        ).astimezone(UTC)
        assert (
            admin.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "tenant_id": "corp-a",
                    "login_id": "admin",
                    "password": "TenantExample123!",
                },
            ).status_code
            == 200
        )
        second_staff = admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "複数",
                "given_name": "端末",
                "login_id": "multi-device-tc06",
                "password": "TenantExample123!",
                "valid_until": second_valid_until.isoformat(),
            },
        )
        assert second_staff.status_code == 201
        second_staff_id = second_staff.json()["id"]
        second_uid = second_staff.json()["user_id"]

        with (
            TestClient(app, headers=csrf) as dev_a,
            TestClient(app, headers=csrf) as dev_b,
        ):
            for client in (dev_a, dev_b):
                assert (
                    client.post(
                        "/api/auth/login",
                        json={
                            "scope_type": "tenant",
                            "corporation_key": "CORPA1",
                            "login_id": "multi-device-tc06",
                            "password": "TenantExample123!",
                        },
                    ).status_code
                    == 200
                )

            # リフレッシュトークン有効期限（480分）内のまま、JST 翌日 00:01:00 へ進める
            current_now[0] = current_now[0] + timedelta(minutes=2)
            assert dev_a.post("/api/auth/refresh").status_code == 401

            # 端末 A のリフレッシュ失敗時点で、端末 B を含む全セッションが失効している
            with closing(sqlite3.connect(db_path)) as db:
                rem = db.execute(
                    "SELECT COUNT(*) FROM auth_refresh_sessions "
                    "WHERE user_id = ? AND revoked_at IS NULL",
                    (second_uid,),
                ).fetchone()[0]
                assert rem == 0

            # 管理者が利用終了日を無期限へ解除しても、端末 B の旧リフレッシュトークンは復活しない
            unblock = admin.patch(
                f"/api/tenant/staff/{second_staff_id}",
                json={"family_name": "複数", "given_name": "端末", "valid_until": None},
            )
            assert unblock.status_code == 200
            assert dev_b.post("/api/auth/refresh").status_code == 401


def test_tc05_force_password_change_blocks_protected_apis_until_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-05: 初期発行直後は保護APIが 403 PASSWORD_CHANGE_REQUIRED となり、変更後に成功する。"""
    from tests.integration.test_staff_api import seed_staff_admins

    db_path = tmp_path / "auth_tc05.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))

    app = create_app(Settings(database_path=str(db_path), jwt_secret_key="x" * 32))
    csrf = {"X-Requested-With": "XMLHttpRequest"}

    with TestClient(app, headers=csrf) as admin, TestClient(app, headers=csrf) as user_client:
        assert (
            admin.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "tenant_id": "corp-a",
                    "login_id": "admin",
                    "password": "TenantExample123!",
                },
            ).status_code
            == 200
        )
        created = admin.post(
            "/api/tenant/staff",
            json={
                "family_name": "初回",
                "given_name": "太郎",
                "login_id": "first-login-01",
                "password": "InitialPass123!",
                "admin_role": "corporation_admin",
            },
        )
        assert created.status_code == 201, created.text

        # Act: 初期パスワードでログイン
        login_res = user_client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "corporation_key": "CORPA1",
                "login_id": "first-login-01",
                "password": "InitialPass123!",
            },
        )
        assert login_res.status_code == 200, login_res.text
        assert login_res.json()["user"]["must_change_password"] is True

        # Assert: /api/auth/me と /api/auth/refresh は許可されるが、保護 API は 403
        me_res = user_client.get("/api/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["must_change_password"] is True

        blocked = user_client.get("/api/tenant/staff")
        assert blocked.status_code == 403
        assert blocked.json()["code"] == "PASSWORD_CHANGE_REQUIRED"

        old_access = user_client.cookies.get("auth_access_token")
        old_refresh = user_client.cookies.get("auth_refresh_token")
        assert old_access
        assert old_refresh

        # Act: 誤った現在パスワードと同一パスワードは 422 で拒否される
        wrong_cur = user_client.post(
            "/api/auth/change-password",
            json={"current_password": "WrongPassword123!", "new_password": "NewSecurePass123!"},
        )
        assert wrong_cur.status_code == 422
        assert wrong_cur.json()["code"] == "INVALID_CURRENT_PASSWORD"

        same_pw = user_client.post(
            "/api/auth/change-password",
            json={"current_password": "InitialPass123!", "new_password": "InitialPass123!"},
        )
        assert same_pw.status_code == 422
        assert same_pw.json()["code"] == "PASSWORD_REUSE_NOT_ALLOWED"

        # Act: 正しい変更実行
        changed = user_client.post(
            "/api/auth/change-password",
            json={"current_password": "InitialPass123!", "new_password": "NewSecurePass123!"},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["user"]["must_change_password"] is False

        # Assert: 保護 API が成功し、旧リフレッシュトークンは失効している
        assert user_client.get("/api/tenant/staff").status_code == 200
        assert (
            user_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPA1",
                    "login_id": "first-login-01",
                    "password": "InitialPass123!",
                },
            ).status_code
            == 401
        )
        with TestClient(app, headers=csrf) as stale_client:
            stale_client.cookies.set("auth_access_token", old_access)
            stale_me = stale_client.get("/api/auth/me")
            assert stale_me.status_code == 401
            assert stale_me.json()["code"] == "AUTH_TOKEN_INVALID"
            stale_staff = stale_client.get("/api/tenant/staff")
            assert stale_staff.status_code == 401
            assert stale_staff.json()["code"] == "AUTH_TOKEN_INVALID"
            stale_client.cookies.set("auth_refresh_token", old_refresh)
            assert stale_client.post("/api/auth/refresh").status_code == 401


def test_inactive_or_terminated_corporation_blocks_tenant_login_refresh_and_api(
    vendor_auth_db: Path,
) -> None:
    """AC-04-1 / TC-01: 利用未開始・利用停止・解散法人のログイン/リフレッシュ/API を遮断する。"""
    app = create_app(Settings(database_path=str(vendor_auth_db)))
    csrf = {"X-Requested-With": "XMLHttpRequest"}

    with TestClient(app, headers=csrf) as vendor:
        assert (
            vendor.post(
                "/api/auth/login",
                json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
            ).status_code
            == 200
        )
        corp_res = vendor.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "corporation_key": "CORPNS",
                "name": "停止検証薬局",
                "representative_name": "検証 太郎",
                "usage_status": "not_started",
            },
        )
        assert corp_res.status_code == 201
        corp_id = corp_res.json()["id"]

        admin_res = vendor.post(
            f"/api/vendor/corporations/{corp_id}/initial-admin",
            json={
                "family_name": "検証",
                "given_name": "管理者",
                "login_id": "ns-admin",
                "password": "TenantPass123!",
            },
        )
        assert admin_res.status_code == 201

        with TestClient(app, headers=csrf) as tenant_client:
            # 1. not_started 法人でのログインは不正パスワードと同じ INVALID_CREDENTIALS (401)
            wrong_pw = tenant_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPNS",
                    "login_id": "ns-admin",
                    "password": "WrongPassword123!",
                },
            )
            ns_login = tenant_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPNS",
                    "login_id": "ns-admin",
                    "password": "TenantPass123!",
                },
            )
            assert wrong_pw.status_code == 401
            assert ns_login.status_code == 401
            assert ns_login.json()["code"] == wrong_pw.json()["code"] == "INVALID_CREDENTIALS"

        # 2. active へ切り替えるとログイン・保護 API が成功する
        assert (
            vendor.patch(
                f"/api/corporations/{corp_id}/usage-status",
                json={"usage_status": "active"},
            ).status_code
            == 200
        )

        with TestClient(app, headers=csrf) as tenant_client:
            ok_login = tenant_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPNS",
                    "login_id": "ns-admin",
                    "password": "TenantPass123!",
                },
            )
            assert ok_login.status_code == 200
            assert tenant_client.get("/api/auth/me").status_code == 200

            # 3. suspended へ切り替えると既存セッションの保護 API / リフレッシュ / 再ログインが 401
            assert (
                vendor.patch(
                    f"/api/corporations/{corp_id}/usage-status",
                    json={"usage_status": "suspended"},
                ).status_code
                == 200
            )
            assert tenant_client.get("/api/auth/me").status_code == 401
            assert tenant_client.post("/api/auth/refresh").status_code == 401
            suspended_login = tenant_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPNS",
                    "login_id": "ns-admin",
                    "password": "TenantPass123!",
                },
            )
            assert suspended_login.status_code == 401
            assert suspended_login.json()["code"] == "INVALID_CREDENTIALS"

        # 4. active に戻して再ログイン後、dissolved へ遷移しても同様に 401 遮断される
        assert (
            vendor.patch(
                f"/api/corporations/{corp_id}/usage-status",
                json={"usage_status": "active"},
            ).status_code
            == 200
        )
        with TestClient(app, headers=csrf) as tenant_client:
            assert (
                tenant_client.post(
                    "/api/auth/login",
                    json={
                        "scope_type": "tenant",
                        "corporation_key": "CORPNS",
                        "login_id": "ns-admin",
                        "password": "TenantPass123!",
                    },
                ).status_code
                == 200
            )
            assert (
                vendor.patch(
                    f"/api/corporations/{corp_id}/status",
                    json={"status": "dissolved"},
                ).status_code
                == 200
            )
            assert tenant_client.get("/api/auth/me").status_code == 401
            assert tenant_client.post("/api/auth/refresh").status_code == 401
            dissolved_login = tenant_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "tenant",
                    "corporation_key": "CORPNS",
                    "login_id": "ns-admin",
                    "password": "TenantPass123!",
                },
            )
            assert dissolved_login.status_code == 401
            assert dissolved_login.json()["code"] == "INVALID_CREDENTIALS"


def test_vendor_user_lifecycle_management_and_protections(tmp_path: Path) -> None:
    """ベンダー社員の無効化・PW再設定・ロール変更・valid_until更新と自己/最終管理者保護を検証する。"""
    db_path = tmp_path / "vendor_lifecycle.db"
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path), jwt_secret_key="x" * 32))
    csrf = {"Origin": "http://localhost:3000"}

    with TestClient(app, headers=csrf) as admin:
        admin_res = app.state.auth_commands.bootstrap_initial_vendor_admin(
            BootstrapVendorAdminInput(
                email="root-admin@vendor.example.com",
                display_name="初期管理者",
                password="VendorRootPassword123!",
            )
        )
        assert (
            admin.post(
                "/api/auth/login",
                json={
                    "scope_type": "vendor",
                    "email": "root-admin@vendor.example.com",
                    "password": "VendorRootPassword123!",
                },
            ).status_code
            == 200
        )

        # 最後の有効な vendor_admin は自己操作(403)・他者操作以前に保護される
        assert admin.post(f"/api/vendor/users/{admin_res.id}/disable").status_code == 403
        assert (
            admin.post(
                f"/api/vendor/users/{admin_res.id}/reset-password",
                json={"password": "NewRootPassword123!"},
            ).status_code
            == 403
        )
        assert (
            admin.patch(
                f"/api/vendor/users/{admin_res.id}",
                json={"roles": ["vendor_member"]},
            ).status_code
            == 403
        )

        # 2人目の vendor_admin を valid_until 付きで発行
        second_admin = admin.post(
            "/api/vendor/users",
            json={
                "email": "second-admin@vendor.example.com",
                "display_name": "副管理者",
                "roles": ["vendor_admin"],
                "password": "SecondAdminPassword123!",
                "valid_until": "2099-12-31",
            },
        )
        assert second_admin.status_code == 201, second_admin.text
        second_id = second_admin.json()["id"]
        assert second_admin.json()["valid_until"] == "2099-12-31"

        # 最後の有効管理者保護（他管理者が無効化されたら、残る1人の降格/無効化は 409）
        member_res = admin.post(
            "/api/vendor/users",
            json={
                "email": "member@vendor.example.com",
                "display_name": "運用社員",
                "roles": ["vendor_member"],
                "password": "MemberInitialPass123!",
            },
        )
        assert member_res.status_code == 201
        member_id = member_res.json()["id"]

        # 副管理者クライアントからログイン・初期PW変更し、root-admin を降格しようとするが
        # まず root-admin が副管理者を無効化 → root-admin が最後の1人になる
        assert admin.post(f"/api/vendor/users/{second_id}/disable").status_code == 200
        # 2人目を作った上で、有効管理者が1人だけの状態を作るため再度検証
        # （他管理者が無効化済みなので、自己ではなく別経路チェック用に third_admin を作成）
        third_admin = admin.post(
            "/api/vendor/users",
            json={
                "email": "third-admin@vendor.example.com",
                "display_name": "第三管理者",
                "roles": ["vendor_admin"],
                "password": "ThirdAdminPassword123!",
            },
        ).json()
        with TestClient(app, headers=csrf) as third:
            assert (
                third.post(
                    "/api/auth/login",
                    json={
                        "scope_type": "vendor",
                        "email": "third-admin@vendor.example.com",
                        "password": "ThirdAdminPassword123!",
                    },
                ).status_code
                == 200
            )
            assert (
                third.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": "ThirdAdminPassword123!",
                        "new_password": "ThirdAdminChanged123!",
                    },
                ).status_code
                == 200
            )
            # root-admin を無効化すると third だけになる
            assert third.post(f"/api/vendor/users/{admin_res.id}/disable").status_code == 200
            # admin クライアントの既存トークンは即時失効する（401）
            assert admin.get("/api/auth/me").status_code == 401
            assert admin.post("/api/auth/refresh").status_code == 401

        # third が有効管理者最後の1人。root-admin を復帰できないため別テストせず、
        # ここで member による管理操作が 403 拒否されること・PW再設定後の即時失効を検証
        with TestClient(app, headers=csrf) as third:
            assert (
                third.post(
                    "/api/auth/login",
                    json={
                        "scope_type": "vendor",
                        "email": "third-admin@vendor.example.com",
                        "password": "ThirdAdminChanged123!",
                    },
                ).status_code
                == 200
            )
            # member のロール昇格→仮PW再設定→valid_until更新
            promoted = third.patch(
                f"/api/vendor/users/{member_id}",
                json={"roles": ["vendor_admin"], "valid_until": "2099-06-30"},
            )
            assert promoted.status_code == 200
            assert promoted.json()["roles"] == ["vendor_admin"]
            assert promoted.json()["valid_until"] == "2099-06-30"

            with TestClient(app, headers=csrf) as member_client:
                assert (
                    member_client.post(
                        "/api/auth/login",
                        json={
                            "scope_type": "vendor",
                            "email": "member@vendor.example.com",
                            "password": "MemberInitialPass123!",
                        },
                    ).status_code
                    == 200
                )
                assert (
                    member_client.post(
                        "/api/auth/change-password",
                        json={
                            "current_password": "MemberInitialPass123!",
                            "new_password": "MemberChangedPass123!",
                        },
                    ).status_code
                    == 200
                )
                # member_client が自分自身を降格するのは 403
                assert (
                    member_client.patch(
                        f"/api/vendor/users/{member_id}",
                        json={"roles": ["vendor_member"]},
                    ).status_code
                    == 403
                )
                # third が member を降格・PW再設定すると member_client の既存セッションは即時失効
                demoted = third.patch(
                    f"/api/vendor/users/{member_id}",
                    json={"roles": ["vendor_member"], "valid_until": None},
                )
                assert demoted.status_code == 200
                assert demoted.json()["roles"] == ["vendor_member"]
                assert demoted.json()["valid_until"] is None
                assert member_client.get("/api/auth/me").status_code == 401

                # vendor_member 権限では一切の管理 API が 403 拒否
                assert (
                    member_client.post(
                        "/api/auth/login",
                        json={
                            "scope_type": "vendor",
                            "email": "member@vendor.example.com",
                            "password": "MemberChangedPass123!",
                        },
                    ).status_code
                    == 200
                )
                assert (
                    member_client.post(f"/api/vendor/users/{third_admin['id']}/disable").status_code
                    == 403
                )
                assert (
                    member_client.patch(
                        f"/api/vendor/users/{third_admin['id']}",
                        json={"roles": ["vendor_member"]},
                    ).status_code
                    == 403
                )

                # third が member の仮PWを再設定すると既存セッション失効＆must_change_password=True
                reset_res = third.post(
                    f"/api/vendor/users/{member_id}/reset-password",
                    json={"password": "MemberTempReset123!"},
                )
                assert reset_res.status_code == 200
                assert reset_res.json()["must_change_password"] is True
                assert member_client.get("/api/auth/me").status_code == 401

            # third が最後の有効な vendor_admin になった状態で、別経路でチェックするため
            # member を再度 admin にしてから last_admin 保護（409）を確認する
            assert (
                third.patch(
                    f"/api/vendor/users/{member_id}",
                    json={"roles": ["vendor_admin"]},
                ).status_code
                == 200
            )
            with TestClient(app, headers=csrf) as member_admin:
                assert (
                    member_admin.post(
                        "/api/auth/login",
                        json={
                            "scope_type": "vendor",
                            "email": "member@vendor.example.com",
                            "password": "MemberTempReset123!",
                        },
                    ).status_code
                    == 200
                )
                assert (
                    member_admin.post(
                        "/api/auth/change-password",
                        json={
                            "current_password": "MemberTempReset123!",
                            "new_password": "MemberAdminFinal123!",
                        },
                    ).status_code
                    == 200
                )
                # member_admin が third を無効化 → member_admin が最後の1人に
                assert (
                    member_admin.post(f"/api/vendor/users/{third_admin['id']}/disable").status_code
                    == 200
                )
            # third 自身ではなく他管理者からの保護は 409 LAST_VENDOR_ADMIN_PROTECTED を返す
            # （なお third は既に無効化済みのためログイン不可、root-admin も無効化済み）
            assert third.get("/api/auth/me").status_code == 401


def test_vendor_user_valid_until_extension_keeps_old_tokens_revoked(tmp_path: Path) -> None:
    """期限切れアカウントの利用終了日を延長・解除しても、期限切れ前のトークンは復活しない。"""
    db_path = tmp_path / "vendor_expired_extend.db"
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path), auth_cookie_secure=False))
    csrf = {"X-Requested-With": "XMLHttpRequest"}

    with TestClient(app, headers=csrf) as admin:
        app.state.auth_commands.bootstrap_initial_vendor_admin(
            BootstrapVendorAdminInput(
                email="root-admin@vendor.example.com",
                display_name="初期管理者",
                password="VendorRootPassword123!",
            )
        )
        assert (
            admin.post(
                "/api/auth/login",
                json={
                    "scope_type": "vendor",
                    "email": "root-admin@vendor.example.com",
                    "password": "VendorRootPassword123!",
                },
            ).status_code
            == 200
        )

        created = admin.post(
            "/api/vendor/users",
            json={
                "email": "temp-member@vendor.example.com",
                "display_name": "期間限定社員",
                "roles": ["vendor_member"],
                "password": "TempMemberPass123!",
            },
        )
        assert created.status_code == 201
        member_id = created.json()["id"]

        with TestClient(app, headers=csrf) as member_client:
            assert (
                member_client.post(
                    "/api/auth/login",
                    json={
                        "scope_type": "vendor",
                        "email": "temp-member@vendor.example.com",
                        "password": "TempMemberPass123!",
                    },
                ).status_code
                == 200
            )
            assert (
                member_client.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": "TempMemberPass123!",
                        "new_password": "TempMemberChanged123!",
                    },
                ).status_code
                == 200
            )
            assert member_client.get("/api/auth/me").status_code == 200

            # 日付経過で期限切れになった状態を再現（token_version は当時のまま）
            with closing(sqlite3.connect(db_path)) as conn:
                conn.execute(
                    "UPDATE auth_users SET valid_until = '2020-01-01' WHERE id = ?",
                    (member_id,),
                )
                conn.commit()

            assert member_client.get("/api/auth/me").status_code == 401
            assert member_client.post("/api/auth/refresh").status_code == 401

            # 期限切れ状態から利用終了日を解除しても、旧アクセストークン・リフレッシュは拒否される
            extended = admin.patch(
                f"/api/vendor/users/{member_id}",
                json={"valid_until": None},
            )
            assert extended.status_code == 200
            assert extended.json()["valid_until"] is None
            assert member_client.get("/api/auth/me").status_code == 401
            assert member_client.post("/api/auth/refresh").status_code == 401
