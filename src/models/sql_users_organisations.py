from typing import TYPE_CHECKING

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from models.sql_organisations import Organization
    from models.sql_users import User


class UserOrganizationLink(SQLModel, table=True):
    """Junction table for many-to-many relationship between users and organizations"""

    user_id: int = Field(foreign_key="user.id", primary_key=True)
    organization_id: int = Field(foreign_key="organization.id", primary_key=True)
    role: str = Field(default="member")  # member, admin, owner

    organization: "Organization" = Relationship(back_populates="user_links")
    user: "User" = Relationship(back_populates="organization_links")
