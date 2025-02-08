import pytest
from fastapi.testclient import TestClient
from src.main import app 
from src.mongo_client import db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_and_teardown():
    # Setup: Clear the database collections before each test
    db["zones"].delete_many({})
    db["products"].delete_many({})
    db["data_sources"].delete_many({})
    db["systems"].delete_many({})
    db["connectors"].delete_many({})
    db["applications"].delete_many({})
    db["data_objects"].delete_many({})
    yield
    # Teardown: Clear the database collections after each test
    db["zones"].delete_many({})
    db["products"].delete_many({})
    db["data_sources"].delete_many({})
    db["systems"].delete_many({})
    db["connectors"].delete_many({})
    db["applications"].delete_many({})
    db["data_objects"].delete_many({})

def test_create_populated_zone():
    # Create a zone
    zone_data = {"name": "Test Zone"}
    response = client.post("/v2/zones/", json=zone_data)
    assert response.status_code == 200
    zone = response.json()
    zone_id = zone["_id"]

    # Create related entities
    product_data = {"name": "Test Product", "type": "Type A", "zone_id": zone_id, "source_id": "source1", "data_schema": [], "transformations": [], "derived_from": []}
    product_response = client.post("/v2/products/", json=product_data)
    product_id = product_response.json()["_id"]

    data_source_data = {"name": "Test DataSource", "system_id": "system1", "connector_id": "connector1"}
    data_source_response = client.post("/v2/data_sources/", json=data_source_data)
    data_source_id = data_source_response.json()["_id"]

    system_data = {"name": "Test System", "type": "Type B", "connectors": []}
    client.post("/v2/systems/", json=system_data)

    connector_data = {"name": "Test Connector", "interface": "Interface A", "version": "1.0"}
    client.post("/v2/connectors/", json=connector_data)

    application_data = {"name": "Test Application", "products": [product_id]}
    client.post("/v2/applications/", json=application_data)

    # Create data objects associated with the data source
    data_object_data = {"name": "Test DataObject", "data_source_id": data_source_id, "data_schema": {"fields": []}}
    client.post("/v2/data_objects/", json=data_object_data)

    # Retrieve the zone landscape
    response = client.get(f"/v2/zones/{zone_id}/landscape")
    assert response.status_code == 200
    landscape = response.json()

    # Validate the landscape response
    assert landscape["zone_id"] == zone_id
    assert len(landscape["products"]) == 1
    assert len(landscape["data_sources"]) == 1
    assert len(landscape["systems"]) == 1
    assert len(landscape["connectors"]) == 1
    assert len(landscape["applications"]) == 1
    assert len(landscape["data_objects"]) == 1  # Validate data objects 