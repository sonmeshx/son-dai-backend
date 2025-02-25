from fastapi.testclient import TestClient
from src.main import app  # Import your FastAPI app object
from src.models.data import Application
from odmantic import ObjectId
import pytest

client = TestClient(app)

def test_create_application():
    response = client.post("/applications/", json={"name": "Test App", "domain_id": "test_domain", "data_schema": {}, "derived_from": "base_app", "version": "1.0"})
    assert response.status_code == 200
    assert response.json()["name"] == "Test App"

def test_list_applications():
    response = client.get("/applications/")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

def test_get_application():
    # You need to create an application first or mock the database response
    application_id = "some_application_id"  # Replace with a real id after creating an application
    response = client.get(f"/applications/{application_id}")
    assert response.status_code == 200
    assert response.json()["id"] == application_id

def test_update_application():
    # You need to create an application first or mock the database response
    application_id = "some_application_id"  # Replace with a real id after creating an application
    response = client.put(f"/applications/{application_id}", json={"name": "Updated App", "domain_id": "updated_domain", "data_schema": {}, "derived_from": "base_app", "version": "1.1"})
    assert response.status_code == 200
    assert response.json()["name"] == "Updated App"

def test_delete_application():
    # You need to create an application first or mock the database response
    application_id = "some_application_id"  # Replace with a real id after creating an application
    response = client.delete(f"/applications/{application_id}")
    assert response.status_code == 200
    # Additional checks can be performed to ensure the application is deleted 