from enum import Enum
from typing import TYPE_CHECKING

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from src.models.sql_organisations import Organization
    from src.models.sql_users import User


class OrganizationRole(str, Enum):
    """Options for sorting dashboards"""

    MEMBER = "MEMBER"
    ADMIN = "ADMIN"
    OWNER = "OWNER"


class UsersOrganizations(SQLModel, table=True):
    """Junction table for many-to-many relationship between users and organizations"""

    user_id: int = Field(foreign_key="user.id", primary_key=True)
    organization_id: int = Field(foreign_key="organization.id", primary_key=True)
    role: OrganizationRole = Field(default=OrganizationRole.MEMBER)

    organization: "Organization" = Relationship(back_populates="users")
    user: "User" = Relationship(back_populates="organizations")
