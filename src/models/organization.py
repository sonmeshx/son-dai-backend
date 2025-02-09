from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum
from bson import ObjectId
from uuid import uuid4, UUID
from odmantic import Model, Field, Index

class OrgUnit(Model):
    name: str
    parent_unit_id: Optional[str] = None
    default_domain_id: str

class Organization(Model):
    name: str
    org_units: List[OrgUnit]
    default_domain_id: str

class Domain(Model):
    name: str
    organization_id: str
    org_unit_id: Optional[str] = None

class OrganizationCreate(BaseModel):
    name: str
    org_units: List[OrgUnit] = []

