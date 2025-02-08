from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

# Organization
class OrgUnit(BaseModel):
    _id: str
    name: str
    parent_unit_id: Optional[str] = None

class Zone(BaseModel):
    _id: str
    name: str

class Organization(BaseModel):
    _id: str
    name: str
    org_units: List[OrgUnit]
    zones: List[Zone]

# User
class User(BaseModel):
    _id: str
    keycloak_id: str
    email: str
    name: str
    organization_id: str
    roles: List[str]
    org_units: List[str]  # List of organizational unit IDs the user belongs to
    # Add more attributes as needed

# System
class Connector(BaseModel):
    _id: str
    name: str
    interface: str
    version: str

class System(BaseModel):
    _id: str
    name: str
    type: str
    connectors: List[Connector]

class DataSource(BaseModel):
    _id: str
    name: str
    system_id: str
    connector_id: str

class SchemaField(BaseModel):
    field_name: str
    field_type: str

class DataSchema(BaseModel):
    fields: List[SchemaField]

class DataObject(BaseModel):
    _id: str
    name: str
    data_source_id: str
    data_schema: DataSchema

class Transformation(BaseModel):
    type: str
    condition: Optional[str] = None

class Product(BaseModel):
    _id: str
    name: str
    type: str
    zone_id: str
    source_id: str
    data_schema: List[SchemaField]
    transformations: List[Transformation] = []
    derived_from: List[str] = []

# Application
class Application(BaseModel):
    _id: str
    name: str
    products: List[str] 