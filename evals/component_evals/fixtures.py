"""
Test fixtures for TTYD evaluation tests.

Provides reusable test data: users, organizations, MDL schemas, contexts, etc.
"""
from typing import Any, Dict, List, Optional
from datetime import datetime

from src.models.sql_users import AuthenticatedUser
from src.ttyd.models.mdl import MDL, ModelMDL, ColumnMDL, RelationshipMDL, JoinType


# =============================================================================
# User Fixtures
# =============================================================================

def get_test_user(user_id: int = 1, organization: str = "test_org") -> AuthenticatedUser:
    """Get test user for evaluation."""
    # Use a dummy JWT for test purposes (required for NATS execution validation)
    # This is a valid JWT format but not cryptographically verified
    test_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ0ZXN0LXVzZXItaWQiLCJuYW1lIjoiVGVzdCBVc2VyIiwiaWF0IjoxNTE2MjM5MDIyfQ.test_signature"
    return AuthenticatedUser(
        id=user_id,
        username="test_user",
        email="test@example.com",
        name="Test User",
        theme="system",
        language="en",
        timezone="UTC",
        picture=None,
        access_token=test_token,
    )


# =============================================================================
# Organization Fixtures
# =============================================================================

def get_test_organization() -> str:
    """Get test organization."""
    return "test_org"


# =============================================================================
# MDL Fixtures
# =============================================================================

def get_sample_mdl() -> MDL:
    """Get sample MDL for testing."""
    return MDL(
        catalog="iceberg",
        schema="foundation",
        models=[
            ModelMDL(
                name="cargo_flights",
                base_object="cargo_flights",
                table_reference={
                    "catalog": "foundation",
                    "schema": "public",
                    "table": "cargo_flights",
                },
                columns=[
                    ColumnMDL(name="id", type="BIGINT", is_primary_key=True, not_null=True),
                    ColumnMDL(name="hub", type="VARCHAR", description="Airport hub code"),
                    ColumnMDL(name="volume", type="DOUBLE", description="Cargo volume in kg"),
                    ColumnMDL(name="flight_date", type="DATE", description="Date of flight"),
                    ColumnMDL(name="destination", type="VARCHAR", description="Destination airport"),
                ],
                primary_key="id",
                description="Cargo flight data with hub, volume, and destination",
                display_name="Cargo Flights",
                tags=["aviation", "cargo", "logistics"],
            ),
            ModelMDL(
                name="hubs",
                base_object="hubs",
                table_reference={
                    "catalog": "foundation",
                    "schema": "public",
                    "table": "hubs",
                },
                columns=[
                    ColumnMDL(name="id", type="BIGINT", is_primary_key=True, not_null=True),
                    ColumnMDL(name="hub_code", type="VARCHAR", description="Hub code (e.g., JFK, LAX)"),
                    ColumnMDL(name="hub_name", type="VARCHAR", description="Hub name"),
                    ColumnMDL(name="region", type="VARCHAR", description="Geographic region"),
                    ColumnMDL(name="capacity", type="DOUBLE", description="Hub capacity"),
                ],
                primary_key="id",
                description="Airport hub information",
                display_name="Hubs",
                tags=["aviation", "infrastructure"],
            ),
            ModelMDL(
                name="shipments",
                base_object="shipments",
                table_reference={
                    "catalog": "foundation",
                    "schema": "public",
                    "table": "shipments",
                },
                columns=[
                    ColumnMDL(name="id", type="BIGINT", is_primary_key=True, not_null=True),
                    ColumnMDL(name="hub_id", type="BIGINT", description="Foreign key to hubs"),
                    ColumnMDL(name="weight", type="DOUBLE", description="Shipment weight"),
                    ColumnMDL(name="shipment_date", type="DATE", description="Date of shipment"),
                    ColumnMDL(name="status", type="VARCHAR", description="Shipment status"),
                ],
                primary_key="id",
                description="Shipment records",
                display_name="Shipments",
                tags=["logistics", "shipping"],
            ),
        ],
        relationships=[
            RelationshipMDL(
                name="shipmentsToHubs",
                models=["shipments", "hubs"],
                join_type=JoinType.MANY_TO_ONE,
                condition="shipments.hub_id = hubs.id",
            ),
        ],
        metrics=[],
    )


def get_minimal_mdl() -> MDL:
    """Get minimal MDL for simple tests."""
    return MDL(
        catalog="iceberg",
        schema="foundation",
        models=[
            ModelMDL(
                name="test_table",
                columns=[
                    ColumnMDL(name="id", type="BIGINT", is_primary_key=True),
                    ColumnMDL(name="name", type="VARCHAR"),
                ],
                primary_key="id",
            ),
        ],
        relationships=[],
        metrics=[],
    )


# =============================================================================
# Context Fixtures
# =============================================================================

def get_tile_context(
    tile_id: int = 1,
    tile_name: str = "Cargo Volume",
    product_id: str = "product_123",
    product_name: str = "Cargo Flights",
) -> Dict[str, str]:
    """Get tile context for testing."""
    return {
        "tile_id": str(tile_id),
        "tile_name": tile_name,
        "product_id": product_id,
        "product_name": product_name,
        "metrics": ["total_volume"],
    }


def get_dashboard_context(
    dashboard_id: int = 1,
    dashboard_name: str = "Aviation Cargo",
) -> Dict[str, Any]:
    """Get dashboard context for testing."""
    return {
        "dashboard_id": str(dashboard_id),
        "dashboard_name": dashboard_name,
        "tiles": [
            {"tile_id": 1, "tile_name": "Cargo Volume"},
            {"tile_id": 2, "tile_name": "Flight Count"},
        ],
    }


def get_conversation_history() -> List[Dict[str, str]]:
    """Get sample conversation history."""
    return [
        {
            "question": "What's the total cargo volume?",
            "sql": "SELECT SUM(volume) FROM iceberg.foundation.cargo_flights",
            "result_summary": "Total volume is 1,000,000 kg",
        },
        {
            "question": "Which hub has the most?",
            "sql": "SELECT hub, SUM(volume) FROM iceberg.foundation.cargo_flights GROUP BY hub ORDER BY SUM(volume) DESC LIMIT 1",
            "result_summary": "JFK has the most volume with 500,000 kg",
        },
    ]


# =============================================================================
# Qdrant Mock Data Fixtures
# =============================================================================

def get_mock_table_points(organization: str = "test_org") -> List[Dict[str, Any]]:
    """Get mock Qdrant points for table descriptions."""
    return [
        {
            "vector": [0.1] * 3072,  # Mock embedding
            "payload": {
                "content": "Cargo Flights\nCargo flight data with hub, volume, and destination\nColumns: id, hub, volume, flight_date, destination",
                "type": "TABLE_DESCRIPTION",
                "organization": organization,
                "model_name": "cargo_flights",
                "display_name": "Cargo Flights",
                "catalog": "iceberg",
                "schema": "foundation",
                "description": "Cargo flight data with hub, volume, and destination",
                "data_quality_score": 0.95,
            },
            "score": 0.95,
        },
        {
            "vector": [0.2] * 3072,
            "payload": {
                "content": "Hubs\nAirport hub information\nColumns: id, hub_code, hub_name, region, capacity",
                "type": "TABLE_DESCRIPTION",
                "organization": organization,
                "model_name": "hubs",
                "display_name": "Hubs",
                "catalog": "iceberg",
                "schema": "foundation",
                "description": "Airport hub information",
                "data_quality_score": 0.90,
            },
            "score": 0.90,
        },
        {
            "vector": [0.3] * 3072,
            "payload": {
                "content": "Shipments\nShipment records\nColumns: id, hub_id, weight, shipment_date, status",
                "type": "TABLE_DESCRIPTION",
                "organization": organization,
                "model_name": "shipments",
                "display_name": "Shipments",
                "catalog": "iceberg",
                "schema": "foundation",
                "description": "Shipment records",
                "data_quality_score": 0.85,
            },
            "score": 0.85,
        },
    ]


def get_mock_column_points(organization: str = "test_org") -> List[Dict[str, Any]]:
    """Get mock Qdrant points for column chunks."""
    import json
    
    return [
        # cargo_flights columns
        {
            "vector": [0.1] * 3072,
            "payload": {
                "content": json.dumps({
                    "type": "TABLE_COLUMNS",
                    "table_name": "cargo_flights",
                    "display_name": "Cargo Flights",
                    "columns": [
                        {
                            "type": "COLUMN",
                            "name": "id",
                            "data_type": "BIGINT",
                            "is_primary_key": True,
                            "comment": {"alias": "id", "description": "", "not_null": True},
                        },
                        {
                            "type": "COLUMN",
                            "name": "hub",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "hub", "description": "Airport hub code", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "volume",
                            "data_type": "DOUBLE",
                            "is_primary_key": False,
                            "comment": {"alias": "volume", "description": "Cargo volume in kg", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "flight_date",
                            "data_type": "DATE",
                            "is_primary_key": False,
                            "comment": {"alias": "flight_date", "description": "Flight date", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "destination",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "destination", "description": "Destination hub", "not_null": False},
                        },
                    ],
                }),
                "type": "TABLE_COLUMNS",
                "organization": organization,
                "model_name": "cargo_flights",
                "catalog": "iceberg",
                "schema": "foundation",
                "column_start": 0,
                "column_end": 5,
            },
            "score": 1.0,
        },
        # hubs columns
        {
            "vector": [0.2] * 3072,
            "payload": {
                "content": json.dumps({
                    "type": "TABLE_COLUMNS",
                    "table_name": "hubs",
                    "display_name": "Hubs",
                    "columns": [
                        {
                            "type": "COLUMN",
                            "name": "id",
                            "data_type": "BIGINT",
                            "is_primary_key": True,
                            "comment": {"alias": "id", "description": "", "not_null": True},
                        },
                        {
                            "type": "COLUMN",
                            "name": "hub_code",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "hub_code", "description": "Hub code identifier", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "hub_name",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "hub_name", "description": "Hub display name", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "region",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "region", "description": "Geographic region", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "capacity",
                            "data_type": "DOUBLE",
                            "is_primary_key": False,
                            "comment": {"alias": "capacity", "description": "Hub capacity", "not_null": False},
                        },
                    ],
                }),
                "type": "TABLE_COLUMNS",
                "organization": organization,
                "model_name": "hubs",
                "catalog": "iceberg",
                "schema": "foundation",
                "column_start": 0,
                "column_end": 5,
            },
            "score": 1.0,
        },
        # shipments columns
        {
            "vector": [0.3] * 3072,
            "payload": {
                "content": json.dumps({
                    "type": "TABLE_COLUMNS",
                    "table_name": "shipments",
                    "display_name": "Shipments",
                    "columns": [
                        {
                            "type": "COLUMN",
                            "name": "id",
                            "data_type": "BIGINT",
                            "is_primary_key": True,
                            "comment": {"alias": "id", "description": "", "not_null": True},
                        },
                        {
                            "type": "COLUMN",
                            "name": "hub_id",
                            "data_type": "BIGINT",
                            "is_primary_key": False,
                            "comment": {"alias": "hub_id", "description": "Foreign key to hubs", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "weight",
                            "data_type": "DOUBLE",
                            "is_primary_key": False,
                            "comment": {"alias": "weight", "description": "Shipment weight in kg", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "shipment_date",
                            "data_type": "DATE",
                            "is_primary_key": False,
                            "comment": {"alias": "shipment_date", "description": "Date of shipment", "not_null": False},
                        },
                        {
                            "type": "COLUMN",
                            "name": "status",
                            "data_type": "VARCHAR",
                            "is_primary_key": False,
                            "comment": {"alias": "status", "description": "Shipment status", "not_null": False},
                        },
                    ],
                }),
                "type": "TABLE_COLUMNS",
                "organization": organization,
                "model_name": "shipments",
                "catalog": "iceberg",
                "schema": "foundation",
                "column_start": 0,
                "column_end": 5,
            },
            "score": 1.0,
        },
    ]


# =============================================================================
# Schema Context Fixtures
# =============================================================================

def get_schema_context() -> Dict[str, Any]:
    """Get sample schema context (what SchemaRetriever returns)."""
    return {
        "tables": ["cargo_flights", "hubs"],
        "ddls": [
            """CREATE TABLE iceberg.foundation.cargo_flights (
  id BIGINT NOT NULL,
  hub VARCHAR,
  volume DOUBLE,
  flight_date DATE,
  destination VARCHAR
);""",
            """CREATE TABLE iceberg.foundation.hubs (
  id BIGINT NOT NULL,
  hub_code VARCHAR,
  hub_name VARCHAR,
  region VARCHAR,
  capacity DOUBLE
);""",
        ],
        "relationships": [
            "shipments.hub_id = hubs.id",
        ],
        "metadata": {
            "quality_scores": {
                "cargo_flights": 0.95,
                "hubs": 0.90,
            },
            "owners": {
                "cargo_flights": "data_team",
                "hubs": "infrastructure_team",
            },
            "display_names": {
                "cargo_flights": "Cargo Flights",
                "hubs": "Hubs",
            },
        },
    }
