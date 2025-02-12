from typing import List, Optional
from odmantic import Model
from typing import List
from pydantic import BaseModel
from enum import Enum

class DataType(str, Enum):
    INTEGER = "integer"
    STRING = "string"
    FLOAT = "float"
    DATE = "date"
    BOOLEAN = "boolean"
    
class System(Model):
    name: str
    type: str

class SchemaField(BaseModel):
    name: str
    data_type: DataType
    classification: str 

class DataSource(Model):
    name: str
    system_id: str
    connector_id: str
    table_name: str
    data_schema: List[SchemaField]

class Transformation(Model):
    type: str
    condition: Optional[str] = None

class Product(Model):
    name: str
    type: str
    domain_id: str  
    data_schema: List[SchemaField]
    transformations: List[Transformation]
    derived_from: List[str]
    version: int
    owner_id: str
    metadata: dict
    tags: List[str]
    contract: dict
    access_policies: List[dict] 

class Application(Model):
    name: str
    derived_from: List[str]
    version: int
    visualization: List[str]
