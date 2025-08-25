from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from models.sql_dashboards import Dashboard
    from models.sql_tiles import Tile
    from models.sql_users_organizations import UserOrganizationLink


class OrganizationBase(SQLModel):
    name: str
    logo_url: Optional[str] = None


class OrganizationCreate(OrganizationBase):
    pass


class Organization(OrganizationBase, table=True):
    """Organization model for database operations"""

    id: int = Field(primary_key=True)

    # Relationships
    user_links: List["UserOrganizationLink"] = Relationship(
        back_populates="organization"
    )
    dashboards: List["Dashboard"] = Relationship(back_populates="organization")
    tiles: List["Tile"] = Relationship(back_populates="organization")
