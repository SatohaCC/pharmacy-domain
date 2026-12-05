"""法人別屋号の選択と既存店舗の移行を API から検証する。"""

from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import RegisterStoreInput
from app.infrastructure.config import Settings
from app.main import APP_ENGINE_RESOURCE_NAME, create_app
from app.presentation.dependencies import get_current_auth_principal

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def test_legacy_brand_and_new_registration_stay_with_the_original_corporation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = str(tmp_path / "corporation_brands.db")
    monkeypatch.setenv("DATABASE_PATH", database_path)
    config = Config(str(_ALEMBIC_INI))
    command.upgrade(config, "0016_insurance_designations")
    app = create_app(Settings(database_path=database_path))
    app.dependency_overrides[get_current_auth_principal] = lambda: AuthPrincipal(
        "vendor-1", "admin@example.com", "管理者", "vendor", None, ("vendor_admin",)
    )
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        engine = app.state.resources.require(APP_ENGINE_RESOURCE_NAME, sa.Engine)
        with engine.begin() as conn:
            for cid, name in (("corp-first", "さくら薬局の開設者"), ("corp-second", "後継開設者")):
                conn.execute(
                    sa.text(
                        "INSERT INTO corporations "
                        "(id, category, name, representative_name, corporate_number, address, "
                        "status, usage_status, created_at, updated_at) "
                        "VALUES (:id, 'individual', :name, :name, NULL, '', "
                        "'active', 'active', '2025-01-01T00:00:00+00:00', "
                        "'2025-01-01T00:00:00+00:00')"
                    ),
                    {"id": cid, "name": name},
                )
        first, second = "corp-first", "corp-second"
        original = app.state.store_commands.register_store(
            RegisterStoreInput(name="旧店舗", corporation_id=first, effective_from=date(2025, 1, 1))
        )
        old_path = f"/api/stores/{original.id}"
        assignment = client.post(
            f"{old_path}/brands", json={"brand_name": "さくら薬局", "valid_from": "2025-01-01"}
        )
        assert assignment.status_code == 201, assignment.text
        transfer = client.patch(
            f"{old_path}/corporation",
            json={"corporation_id": second, "effective_date": "2025-02-01"},
        )
        assert transfer.status_code == 200, transfer.text

    command.upgrade(config, "head")
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        first_catalog = f"/api/corporations/{first}/store-brands"
        second_catalog = f"/api/corporations/{second}/store-brands"
        seeded = client.get(first_catalog).json()
        assert [brand["name"] for brand in seeded] == ["さくら薬局"]
        assert client.get(second_catalog).json() == []
        assert client.get(f"{old_path}/brands").json() == [
            {**assignment.json(), "catalog_brand_id": seeded[0]["id"]}
        ]
        assert client.post(first_catalog, json={"name": "さくら薬局"}).status_code == 409
        other = client.post(second_catalog, json={"name": "さくら薬局"})
        assert other.status_code == 201, other.text

        body = {"corporation_id": first, "name": "鎌倉店", "effective_from": "2025-03-01"}
        missing_brand = client.post("/api/stores", json=body)
        assert missing_brand.status_code == 422, missing_brand.text
        rejected = client.post("/api/stores", json={**body, "brand_id": other.json()["id"]})
        assert rejected.status_code == 422, rejected.text
        assert client.get("/api/stores", params={"q": "鎌倉店"}).json()["items"] == []
        registered = client.post("/api/stores", json={**body, "brand_id": seeded[0]["id"]})
        assert registered.status_code == 201, registered.text
        assert registered.json()["name"] == "鎌倉店"
        path = f"/api/stores/{registered.json()['id']}"
        first_assignment = client.get(f"{path}/brands").json()[0]
        assert first_assignment["brand_name"] == "さくら薬局"
        assert first_assignment["catalog_brand_id"] == seeded[0]["id"]
        assert (
            client.patch(
                f"{path}/corporation",
                json={"corporation_id": second, "effective_date": "2025-04-01"},
            ).status_code
            == 200
        )
        assert client.get(f"{path}/brands").json()[0] == first_assignment
        rejected_switch = client.post(
            f"{path}/brands/switch",
            json={"brand_id": other.json()["id"], "effective_date": "2025-03-15"},
        )
        assert rejected_switch.status_code == 422, rejected_switch.text
        first_other = client.post(first_catalog, json={"name": "旧法人の別屋号"})
        historical_switch = client.post(
            f"{path}/brands/switch",
            json={"brand_id": first_other.json()["id"], "effective_date": "2025-03-15"},
        )
        assert historical_switch.status_code == 201, historical_switch.text
        assert historical_switch.json()["catalog_brand_id"] == first_other.json()["id"]
        switched = client.post(
            f"{path}/brands/switch",
            json={"brand_id": other.json()["id"], "effective_date": "2025-05-01"},
        )
        assert switched.status_code == 201, switched.text
        assert switched.json()["brand_name"] == "さくら薬局"
        assert switched.json()["catalog_brand_id"] == other.json()["id"]

        same_name_store = client.post(
            "/api/stores", json={**body, "name": "横浜店", "brand_id": seeded[0]["id"]}
        )
        assert same_name_store.status_code == 201, same_name_store.text
        same_name_path = f"/api/stores/{same_name_store.json()['id']}"
        assert (
            client.patch(
                f"{same_name_path}/corporation",
                json={"corporation_id": second, "effective_date": "2025-04-01"},
            ).status_code
            == 200
        )
        same_name = client.post(
            f"{same_name_path}/brands/switch",
            json={"brand_id": other.json()["id"], "effective_date": "2025-05-01"},
        )
        assert same_name.status_code == 201, same_name.text
        assert same_name.json()["catalog_brand_id"] == other.json()["id"]

    command.downgrade(config, "0016_insurance_designations")
    command.upgrade(config, "head")
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        [restored] = client.get(f"{old_path}/brands").json()
        assert restored["brand_name"] == "さくら薬局"
        assert restored["valid_from"] == assignment.json()["valid_from"]
