from typing import List, Optional
from odmantic import Model, Field
from typing import List
from pydantic import BaseModel, Field as PydanticField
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

    
class SchemaField(BaseModel):
    name: str
    data_type: DataType
    classification: Optional[int] = None
    description: Optional[str] = None
    primary: bool
    optional: bool
    meta: str
    sensitivity: Optional[int] = None
    
    model_config = {"populate_by_name": True}


class Product(Model):
    name: str
    type: str
    domain_id: str  
    data_schema: List[SchemaField]
    derived_from: List[str] = Field(default_factory=list)
    version: int
    owner_id: str
    metadata: dict
    tags: List[str] = Field(default_factory=list)
    
    model_config = {"parse_doc_with_default_factories": True}

