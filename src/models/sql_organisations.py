from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

from src.models.common import TimestampMixin

if TYPE_CHECKING:
    from src.models.sql_dashboards import Dashboard
    from src.models.sql_tiles import Tile
    from src.models.sql_users_organizations import UsersOrganizations


class OrganizationBase(SQLModel, TimestampMixin):
    name: str = Field(unique=True)
    logo_url: Optional[str] = None


class OrganizationCreate(OrganizationBase):
    pass


class Organization(OrganizationBase, table=True):
    """Organization model for database operations"""

    id: int = Field(primary_key=True)

    # Relationships
    users: List["UsersOrganizations"] = Relationship(back_populates="organization")
    dashboards: List["Dashboard"] = Relationship(back_populates="organization")
    tiles: List["Tile"] = Relationship(back_populates="organization")
