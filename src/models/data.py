from typing import List, Optional
from odmantic import Model
from typing import List
from pydantic import BaseModel
from enum import Enum
from uuid import UUID

class DataType(str, Enum):
    binary = "BINARY"
    boolean = "BOOLEAN"
    bytes = "BYTES"
    date = "DATE"
    number = "NUMBER"
    string = "STRING"
    struct = "STRUCT"
    time = "TIME"

    
class System(Model):
    name: str
    type: str

class SchemaField(BaseModel):
    name: str
    data_type: DataType
    classification: Optional[int] = None
    description: Optional[str] = None
    primary: bool
    optional: bool
    meta: str
    sensitivity: Optional[int] = None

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