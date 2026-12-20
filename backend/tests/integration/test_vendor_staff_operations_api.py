"""#307 ベンダーによる資格・免許、職種、情報セキュリティ責任者操作 API の統合テスト。"""

import sqlite3
from contextlib import ExitStack, closing
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput, TransferStoreCorporationInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_tenant_corp_viewer_api import _login_tenant
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_VENDOR_ADMIN_ID = "vendor-admin-1"


def _register_store(
    app: object, name: str, corporation_id: str = "corp-a", effective_from: date = date(2025, 1, 1)
) -> str:
    """法人配下の店舗を登録して ID を返すテスト用ヘルパー。"""
    result = app.state.store_commands.register_store(  # type: ignore[attr-defined]
        RegisterStoreInput(name, corporation_id, effective_from=effective_from)
    )
    return cast(str, result.id)


def _register_staff(client: TestClient, login_id: str) -> dict:
    """スタッフを登録して応答 JSON を返すテスト用ヘルパー。"""
    res = client.post(
        "/api/tenant/staff",
        headers=_HEADERS,
        json={
            "family_name": "配属",
            "given_name": "花子",
            "login_id": login_id,
            "password": _PASSWORD,
        },
    )
    assert res.status_code == 201, res.text
    return cast(dict[Any, Any], res.json())


def _vendor_assignments_url(corporation_id: str, staff_id: str) -> str:
    return f"/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments"


def test_vendor_qualifications_job_titles_and_security_officer(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ベンダーが対象法人の資格・免許、職種、情報セキュリティ責任者を操作できることを検証する。"""
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        tenant_admin_a = stack.enter_context(TestClient(app))
        tenant_admin_b = stack.enter_context(TestClient(app))
        unauth = stack.enter_context(TestClient(app))

        assert _login_vendor(vendor) == 200
        _login_tenant(tenant_admin_a, "corp-a", "admin")
        _login_tenant(tenant_admin_b, "corp-b", "admin")

        today = datetime.now(JAPAN_TIME).date()
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("さくら本店", "corp-a", effective_from=today, business_status="open")
        ).id

        staff_a = tenant_admin_a.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "資格",
                "given_name": "太郎",
                "login_id": "vendor-op-a",
                "password": _PASSWORD,
                "managed_store_ids": [store_a],
            },
        ).json()
        staff_b = tenant_admin_b.post(
            "/api/tenant/staff",
            headers=_HEADERS,
            json={
                "family_name": "他法人",
                "given_name": "花子",
                "login_id": "vendor-op-b",
                "password": _PASSWORD,
            },
        ).json()

        # 1. 資格・免許（登録・一覧・訂正）
        q_create = vendor.post(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
            headers=_HEADERS,
            json={
                "kind": "pharmacist",
                "identifier": "PH-1001",
                "experience_years": "3.5",
                "valid_from": "2026-01-01",
            },
        )
        assert q_create.status_code == 201, q_create.text
        qual_id = q_create.json()["id"]

        q_list = vendor.get(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
            params={"as_of": "2026-06-01"},
        )
        assert q_list.status_code == 200
        assert len(q_list.json()) == 1
        assert q_list.json()[0]["identifier"] == "PH-1001"

        q_correct = vendor.put(
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications/{qual_id}",
            headers=_HEADERS,
            json={
                "kind": "pharmacist",
                "identifier": "PH-1002",
                "experience_years": "4.0",
                "valid_from": "2026-01-01",
            },
        )
        assert q_correct.status_code == 200, q_correct.text
        assert q_correct.json()["identifier"] == "PH-1002"

        # 2. 職種（一覧・作成・更新・既定権限反映・アカウント紐付け）
        jt_list = vendor.get("/api/vendor/corporations/corp-a/access/job-titles")
        assert jt_list.status_code == 200
        assert any(item["system_key"] == "pharmacist" for item in jt_list.json())

        jt_create = vendor.post(
            "/api/vendor/corporations/corp-a/access/job-titles",
            headers=_HEADERS,
            json={
                "name": "登録販売者",
                "default_operations": ["medication_history_read"],
            },
        )
        assert jt_create.status_code == 201, jt_create.text
        jt_id = jt_create.json()["id"]

        jt_patch = vendor.patch(
            f"/api/vendor/corporations/corp-a/access/job-titles/{jt_id}",
            headers=_HEADERS,
            json={
                "name": "登録販売者（主任）",
                "default_operations": ["medication_history_read", "personal_settings_manage"],
            },
        )
        assert jt_patch.status_code == 200, jt_patch.text
        assert jt_patch.json()["name"] == "登録販売者（主任）"

        acc_set = vendor.put(
            f"/api/vendor/corporations/corp-a/access/accounts/{staff_a['user_id']}/job-title",
            headers=_HEADERS,
            json={"job_title_id": jt_id},
        )
        assert acc_set.status_code == 200, acc_set.text
        assert acc_set.json()["job_title_id"] == jt_id
        assert acc_set.json()["job_title_name"] == "登録販売者（主任）"

        acc_get = vendor.get(
            f"/api/vendor/corporations/corp-a/access/accounts/{staff_a['user_id']}",
        )
        assert acc_get.status_code == 200
        assert acc_get.json()["job_title_id"] == jt_id

        jt_apply = vendor.post(
            f"/api/vendor/corporations/corp-a/access/job-titles/{jt_id}/apply-defaults",
            headers=_HEADERS,
            json={"target_user_ids": [staff_a["user_id"]], "store_ids": [store_a]},
        )
        assert jt_apply.status_code == 200, jt_apply.text
        assert jt_apply.json()["updated_user_ids"] == [staff_a["user_id"]]

        # 3. 情報セキュリティ責任者（照会・任命・一覧・解除）
        so_init = vendor.get("/api/vendor/corporations/corp-a/statutory-posts/security-officer")
        assert so_init.status_code == 200
        assert so_init.json() is None

        so_assign = vendor.put(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
            json={"staff_id": staff_a["id"], "valid_from": date(2026, 4, 1).isoformat()},
        )
        assert so_assign.status_code == 200, so_assign.text
        assert so_assign.json()["staff_id"] == staff_a["id"]
        assert so_assign.json()["active"] is True

        so_list = vendor.get("/api/vendor/corporations/corp-a/statutory-posts")
        assert so_list.status_code == 200
        assert len(so_list.json()) == 1

        so_clear = vendor.delete(
            "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
            headers=_HEADERS,
        )
        assert so_clear.status_code == 204
        assert (
            vendor.get("/api/vendor/corporations/corp-a/statutory-posts/security-officer").json()
            is None
        )

        # 4. 境界条件（他法人 404・不存在法人 404・法人ユーザー 403・未認証 401）
        assert (
            vendor.get(
                f"/api/vendor/corporations/corp-a/staff/{staff_b['id']}/qualifications",
                params={"as_of": "2026-06-01"},
            ).status_code
            == 404
        )
        assert (
            vendor.get(
                f"/api/vendor/corporations/corp-a/access/accounts/{staff_b['user_id']}"
            ).status_code
            == 404
        )
        assert (
            vendor.put(
                "/api/vendor/corporations/corp-a/statutory-posts/security_officer",
                headers=_HEADERS,
                json={"staff_id": staff_b["id"]},
            ).status_code
            == 404
        )
        assert (
            vendor.get("/api/vendor/corporations/missing-corp/access/job-titles").status_code == 404
        )

        assert (
            tenant_admin_a.get("/api/vendor/corporations/corp-a/access/job-titles").status_code
            == 403
        )
        assert (
            tenant_admin_a.get(
                f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/qualifications",
                params={"as_of": "2026-06-01"},
            ).status_code
            == 403
        )
        assert (
            tenant_admin_a.get(
                "/api/vendor/corporations/corp-a/statutory-posts/security-officer"
            ).status_code
            == 403
        )

        assert unauth.get("/api/vendor/corporations/corp-a/access/job-titles").status_code == 401


def test_vendor_assignment_history_operations_and_transfer_boundary(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-05（AC-01・AC-03・AC-04・AC-05・AC-06・AC-08・AC-10）。

    ベンダーが指定法人の配属を閲覧・変更できることを検証する。
    """
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        tenant_admin = stack.enter_context(TestClient(app, headers=_HEADERS))
        assert _login_vendor(vendor) == 200
        _login_tenant(tenant_admin, "corp-a", "admin")

        # Arrange: 過去・現在・予定の配属と雇用契約、就任を用意する
        main_store = _register_store(app, "本店")
        branch_store = _register_store(app, "支店")
        foreign_store = _register_store(app, "他法人店", corporation_id="corp-b")
        person = _register_staff(tenant_admin, "vendor-hist-a")
        tenant_url = f"/api/tenant/staff/{person['id']}/relations"
        past = tenant_admin.post(
            tenant_url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": main_store,
                "valid_from": "2025-02-01",
                "valid_to": "2025-05-01",
            },
        )
        assert past.status_code == 201, past.text
        current = tenant_admin.post(
            tenant_url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": branch_store,
                "valid_from": "2025-06-01",
            },
        )
        assert current.status_code == 201, current.text
        future = tenant_admin.post(
            tenant_url,
            json={
                "kind": "assignment",
                "category": "support",
                "store_id": main_store,
                "valid_from": "2026-01-01",
            },
        )
        assert future.status_code == 201, future.text
        contract = tenant_admin.post(
            tenant_url, json={"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}
        )
        assert contract.status_code == 201, contract.text
        qual = tenant_admin.post(
            f"/api/tenant/staff/{person['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-415-1",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": "2030-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        appointments_url = f"/api/tenant/staff/{person['id']}/appointments"
        appointment = tenant_admin.post(
            appointments_url,
            json={
                "store_id": main_store,
                "valid_from": "2025-02-01",
                "valid_to": "2025-06-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert appointment.status_code == 201, appointment.text
        account_before = tenant_admin.get(f"/api/tenant/access/accounts/{person['user_id']}").json()
        appointments_before = tenant_admin.get(
            appointments_url, params={"as_of": "2025-02-15"}
        ).json()

        vendor_url = _vendor_assignments_url("corp-a", person["id"])

        # Act / Assert: 法人向けと同じ契約で全期間・改訂・記録時点を参照できる
        history = vendor.get(f"{vendor_url}/history", params={"kind": "assignment"})
        assert history.status_code == 200, history.text
        items = history.json()
        assert [item["id"] for item in items] == [
            past.json()["id"],
            current.json()["id"],
            future.json()["id"],
        ]
        assert [item["store_name"] for item in items] == ["本店", "支店", "本店"]
        assert [item["revision_count"] for item in items] == [1, 1, 1]
        assert all(item["cancelled"] is False for item in items)
        assert contract.json()["id"] not in {item["id"] for item in items}

        at_first = vendor.get(
            f"{vendor_url}/history",
            params={"kind": "assignment", "recorded_as_of": current.json()["recorded_at"]},
        )
        assert at_first.status_code == 200, at_first.text
        current_at_first = next(
            item for item in at_first.json() if item["id"] == current.json()["id"]
        )
        assert current_at_first["category"] == "regular"
        assert current_at_first["revision_count"] == 1

        # Act / Assert: 訂正の記録者はベンダーとなり、改訂に残る
        corrected = vendor.put(
            f"{vendor_url}/{current.json()['id']}",
            json={
                "kind": "assignment",
                "category": "support",
                "store_id": branch_store,
                "valid_from": "2025-06-01",
            },
        )
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["recorded_by"] == _VENDOR_ADMIN_ID
        revisions = vendor.get(f"{vendor_url}/{current.json()['id']}/revisions")
        assert revisions.status_code == 200, revisions.text
        assert [item["category"] for item in revisions.json()] == ["regular", "support"]
        assert revisions.json()[-1]["recorded_by"] == _VENDOR_ADMIN_ID

        # Act / Assert: 終了できる
        ended = vendor.post(
            f"{vendor_url}/{future.json()['id']}/end", json={"end_date": "2026-06-01"}
        )
        assert ended.status_code == 200, ended.text
        assert ended.json()["valid_to"] == "2026-06-01"
        assert ended.json()["recorded_by"] == _VENDOR_ADMIN_ID

        # Act / Assert: 異動で旧配属が切替前日で閉じ、異動先が無効なら旧配属は変わらない
        moved = vendor.post(
            f"{vendor_url}/{past.json()['id']}/change",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": branch_store,
                "valid_from": "2025-05-01",
            },
        )
        assert moved.status_code == 201, moved.text
        assert moved.json()["store_id"] == branch_store
        assert moved.json()["recorded_by"] == _VENDOR_ADMIN_ID
        invalid_move = vendor.post(
            f"{vendor_url}/{current.json()['id']}/change",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": foreign_store,
                "valid_from": "2025-06-15",
            },
        )
        assert invalid_move.status_code == 422, invalid_move.text
        assert len(vendor.get(f"{vendor_url}/{current.json()['id']}/revisions").json()) == 2

        # Act / Assert: 取消はベンダーを記録し、通常の履歴から消えて取消済みへの変更は409になる
        cancelled = vendor.post(f"{vendor_url}/{future.json()['id']}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["cancelled"] is True
        assert cancelled.json()["recorded_by"] == _VENDOR_ADMIN_ID
        visible = vendor.get(f"{vendor_url}/history", params={"kind": "assignment"}).json()
        assert future.json()["id"] not in {item["id"] for item in visible}
        with_cancelled = vendor.get(
            f"{vendor_url}/history",
            params={"kind": "assignment", "include_cancelled": True},
        ).json()
        cancelled_item = next(item for item in with_cancelled if item["id"] == future.json()["id"])
        assert cancelled_item["cancelled"] is True
        assert cancelled_item["revision_count"] == 3
        past_item = next(item for item in with_cancelled if item["id"] == past.json()["id"])
        assert past_item["valid_to"] == "2025-05-01"
        assignment = {
            "kind": "assignment",
            "category": "support",
            "store_id": main_store,
            "valid_from": "2026-01-01",
        }
        assert vendor.put(f"{vendor_url}/{future.json()['id']}", json=assignment).status_code == 409
        assert (
            vendor.post(
                f"{vendor_url}/{future.json()['id']}/end", json={"end_date": "2026-07-01"}
            ).status_code
            == 409
        )
        assert (
            vendor.post(f"{vendor_url}/{future.json()['id']}/change", json=assignment).status_code
            == 409
        )
        assert vendor.post(f"{vendor_url}/{future.json()['id']}/cancel").status_code == 409
        future_revisions = vendor.get(f"{vendor_url}/{future.json()['id']}/revisions").json()
        assert [item["cancelled"] for item in future_revisions] == [False, False, True]

        # Act / Assert: 店舗譲渡で実効終了日が譲渡日に切り詰められ、既存の基準日照会は維持される
        app.state.store_commands.transfer_corporation(
            main_store,
            TransferStoreCorporationInput("corp-b", effective_date=date(2025, 3, 1)),
        )
        after_transfer = vendor.get(
            f"{vendor_url}/history", params={"kind": "assignment", "include_cancelled": True}
        ).json()
        transferred_item = next(item for item in after_transfer if item["id"] == past.json()["id"])
        assert transferred_item["effective_valid_to"] == "2025-03-01"
        assert transferred_item["store_name"] == "本店"
        as_of_items = vendor.get(vendor_url, params={"as_of": "2025-07-01"}).json()
        assert {item["id"] for item in as_of_items} == {current.json()["id"], moved.json()["id"]}

        # Assert: 配属の操作で権限・就任は変わらない
        account_after = tenant_admin.get(f"/api/tenant/access/accounts/{person['user_id']}").json()
        assert account_after["permissions"] == account_before["permissions"]
        assert account_after["managed_store_ids"] == account_before["managed_store_ids"]
        assert tenant_admin.get(appointments_url, params={"as_of": "2025-02-15"}).json() == (
            appointments_before
        )


def test_vendor_boundary_contract_rejection_and_appointment_history_read_only(
    store_access_db: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-06（AC-08・AC-09）。

    境界外・雇用契約・失効ベンダーは対象を開示せず、就任歴は読み取り専用であることを検証する。
    """
    monkeypatch.setenv("DATABASE_PATH", str(store_access_db))
    app = create_app(Settings(database_path=str(store_access_db)))

    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app, headers=_HEADERS))
        tenant_admin_a = stack.enter_context(TestClient(app, headers=_HEADERS))
        tenant_admin_b = stack.enter_context(TestClient(app, headers=_HEADERS))
        assert _login_vendor(vendor) == 200
        _login_tenant(tenant_admin_a, "corp-a", "admin")
        _login_tenant(tenant_admin_b, "corp-b", "admin")

        # Arrange: 法人Aの2スタッフと法人Bのスタッフ、配属・雇用契約・就任歴を用意する
        main_store = _register_store(app, "本店")
        branch_store = _register_store(app, "支店")
        foreign_store = _register_store(app, "他法人店", corporation_id="corp-b")
        staff_a = _register_staff(tenant_admin_a, "vendor-bound-a")
        staff_a2 = _register_staff(tenant_admin_a, "vendor-bound-a2")
        staff_b = _register_staff(tenant_admin_b, "vendor-bound-b")
        url_a = f"/api/tenant/staff/{staff_a['id']}/relations"
        assign_a = tenant_admin_a.post(
            url_a,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": main_store,
                "valid_from": "2025-02-01",
            },
        )
        assert assign_a.status_code == 201, assign_a.text
        contract_a = tenant_admin_a.post(
            url_a, json={"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}
        )
        assert contract_a.status_code == 201, contract_a.text
        assign_a2 = tenant_admin_a.post(
            f"/api/tenant/staff/{staff_a2['id']}/relations",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": main_store,
                "valid_from": "2025-02-01",
            },
        )
        assert assign_a2.status_code == 201, assign_a2.text
        assign_b = tenant_admin_b.post(
            f"/api/tenant/staff/{staff_b['id']}/relations",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": foreign_store,
                "valid_from": "2025-02-01",
            },
        )
        assert assign_b.status_code == 201, assign_b.text
        qual = tenant_admin_a.post(
            f"/api/tenant/staff/{staff_a['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-415-2",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": "2030-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        appointments_url = f"/api/tenant/staff/{staff_a['id']}/appointments"
        for store_id, valid_from, valid_to in (
            (main_store, "2025-02-01", "2025-06-01"),
            (main_store, "2025-06-01", "2025-09-01"),
            (branch_store, "2026-01-01", None),
        ):
            appointment = tenant_admin_a.post(
                appointments_url,
                json={
                    "store_id": store_id,
                    "valid_from": valid_from,
                    "valid_to": valid_to,
                    "tenure_from": "2025-01-01",
                    "weekly_hours": "40",
                },
            )
            assert appointment.status_code == 201, appointment.text

        vendor_url = _vendor_assignments_url("corp-a", staff_a["id"])
        vendor_appointments_url = (
            f"/api/vendor/corporations/corp-a/staff/{staff_a['id']}/appointments"
        )
        assignment_body = {
            "kind": "assignment",
            "category": "support",
            "store_id": main_store,
            "valid_from": "2025-02-01",
        }

        # Act / Assert: 対象法人の就任期間だけを取得でき、変更 API は OpenAPI にない
        history = vendor.get(f"{vendor_appointments_url}/history")
        assert history.status_code == 200, history.text
        assert [
            (item["store_name"], item["valid_from"], item["valid_to"]) for item in history.json()
        ] == [
            ("本店", "2025-02-01", "2025-06-01"),
            ("本店", "2025-06-01", "2025-09-01"),
            ("支店", "2026-01-01", None),
        ]
        openapi_paths = app.openapi()["paths"]
        vendor_appointment_history_path = (
            "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/appointments/history"
        )
        assert set(openapi_paths[vendor_appointment_history_path]) == {"get"}
        vendor_appointment_paths = {
            path: set(operations)
            for path, operations in openapi_paths.items()
            if "/vendor/corporations/" in path and "/appointments" in path
        }
        assert vendor_appointment_paths == {vendor_appointment_history_path: {"get"}}

        # Act / Assert: 別法人のスタッフ・不存在法人は対象を開示しない
        vendor_url_b = _vendor_assignments_url("corp-a", staff_b["id"])
        assert vendor.get(f"{vendor_url_b}/history").status_code == 404
        assert vendor.get(f"{vendor_url_b}/{assign_b.json()['id']}/revisions").status_code == 404
        assert vendor.post(f"{vendor_url_b}/{assign_b.json()['id']}/cancel").status_code == 404
        assert (
            vendor.get(
                f"/api/vendor/corporations/corp-a/staff/{staff_b['id']}/appointments/history"
            ).status_code
            == 404
        )
        assert (
            vendor.get(
                _vendor_assignments_url("missing-corp", staff_a["id"]) + "/history"
            ).status_code
            == 404
        )

        # Act / Assert: 別スタッフの配属 ID・他法人店舗は開示せず変更もしない
        assert vendor.get(f"{vendor_url}/{assign_a2.json()['id']}/revisions").status_code == 404
        assert vendor.post(f"{vendor_url}/{assign_a2.json()['id']}/cancel").status_code == 404
        assert (
            vendor.put(
                f"{vendor_url}/{assign_a.json()['id']}",
                json={**assignment_body, "store_id": foreign_store},
            ).status_code
            == 422
        )

        # Act / Assert: 雇用契約の照会・操作は拒否され、履歴にも含まれない
        assert vendor.get(f"{vendor_url}/{contract_a.json()['id']}/revisions").status_code == 404
        assert (
            vendor.put(f"{vendor_url}/{contract_a.json()['id']}", json=assignment_body).status_code
            == 404
        )
        assert (
            vendor.post(
                f"{vendor_url}/{contract_a.json()['id']}/end", json={"end_date": "2025-12-01"}
            ).status_code
            == 404
        )
        assert (
            vendor.post(
                f"{vendor_url}/{contract_a.json()['id']}/change", json=assignment_body
            ).status_code
            == 404
        )
        assert vendor.post(f"{vendor_url}/{contract_a.json()['id']}/cancel").status_code == 404
        assert vendor.get(f"{vendor_url}/history", params={"kind": "contract"}).json() == []
        assert [item["id"] for item in vendor.get(f"{vendor_url}/history").json()] == [
            assign_a.json()["id"]
        ]

        # Act / Assert: 取消済み雇用契約でも409で存在を開示せず、すべて404で拒否される
        tenant_cancelled = tenant_admin_a.post(f"{url_a}/{contract_a.json()['id']}/cancel")
        assert tenant_cancelled.status_code == 200, tenant_cancelled.text
        assert vendor.get(f"{vendor_url}/{contract_a.json()['id']}/revisions").status_code == 404
        assert (
            vendor.put(f"{vendor_url}/{contract_a.json()['id']}", json=assignment_body).status_code
            == 404
        )
        assert (
            vendor.post(
                f"{vendor_url}/{contract_a.json()['id']}/end", json={"end_date": "2025-12-01"}
            ).status_code
            == 404
        )
        assert (
            vendor.post(
                f"{vendor_url}/{contract_a.json()['id']}/change", json=assignment_body
            ).status_code
            == 404
        )
        assert vendor.post(f"{vendor_url}/{contract_a.json()['id']}/cancel").status_code == 404

        # Assert: 法人ユーザーはベンダー API を利用できない
        assert tenant_admin_a.get(f"{vendor_url}/history").status_code == 403

        # Assert: 保存状態は変わらない
        assert len(tenant_admin_a.get(f"{url_a}/{assign_a.json()['id']}/revisions").json()) == 1
        assert len(tenant_admin_a.get(f"{url_a}/{contract_a.json()['id']}/revisions").json()) == 2
        assert (
            len(
                tenant_admin_a.get(
                    f"/api/tenant/staff/{staff_a2['id']}/relations/{assign_a2.json()['id']}/revisions"
                ).json()
            )
            == 1
        )

        # Act / Assert: 失効したベンダーは対象を開示せず業務データを書き換えない
        expiring = vendor.post(
            "/api/vendor/users",
            json={
                "email": "expiring-415@vendor.example.com",
                "display_name": "期間限定ベンダー",
                "roles": ["vendor_member"],
                "password": "ExpiringVendor123!",
            },
        )
        assert expiring.status_code == 201, expiring.text
        expiring_id = expiring.json()["id"]
        expiring_client = stack.enter_context(TestClient(app, headers=_HEADERS))
        expiring_login = expiring_client.post(
            "/api/auth/login",
            json={
                "scope_type": "vendor",
                "email": "expiring-415@vendor.example.com",
                "password": "ExpiringVendor123!",
            },
        )
        assert expiring_login.status_code == 200, expiring_login.text
        assert (
            expiring_client.post(
                "/api/auth/change-password",
                json={
                    "current_password": "ExpiringVendor123!",
                    "new_password": "ExpiringVendorChanged123!",
                },
            ).status_code
            == 200
        )
        assert expiring_client.get(f"{vendor_url}/history").status_code == 200
        with closing(sqlite3.connect(store_access_db)) as conn:
            conn.execute(
                "UPDATE auth_users SET valid_until = '2020-01-01' WHERE id = ?",
                (expiring_id,),
            )
            conn.commit()
        expired_history = expiring_client.get(f"{vendor_url}/history")
        assert expired_history.status_code == 401, expired_history.text
        assert staff_a["id"] not in expired_history.text
        assert (
            expiring_client.post(f"{vendor_url}/{assign_a.json()['id']}/cancel").status_code == 401
        )
        assert (
            expiring_client.put(
                f"{vendor_url}/{assign_a.json()['id']}", json=assignment_body
            ).status_code
            == 401
        )
        assert (
            expiring_client.post(
                f"{vendor_url}/{assign_a.json()['id']}/end", json={"end_date": "2025-12-01"}
            ).status_code
            == 401
        )
        assert (
            expiring_client.post(
                f"{vendor_url}/{assign_a.json()['id']}/change", json=assignment_body
            ).status_code
            == 401
        )
        assert expiring_client.get(f"{vendor_appointments_url}/history").status_code == 401
        assert len(tenant_admin_a.get(f"{url_a}/{assign_a.json()['id']}/revisions").json()) == 1
