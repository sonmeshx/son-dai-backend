from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from pydantic import field_serializer
from sqlmodel import Field, Relationship, SQLModel

from utils.utils import serialize_datetime

if TYPE_CHECKING:
    from models.sql_dashboards import Dashboard
    from models.sql_tiles import Tile
    from models.sql_users_organizations import UsersOrganizations


def get_current_datetime() -> datetime:
    """Get current datetime for default values"""
    return datetime.now()


class OrganizationBase(SQLModel):
    name: str
    logo_url: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: Optional[datetime] = Field(
        default_factory=get_current_datetime,
        sa_column_kwargs={"onupdate": get_current_datetime},
    )

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return serialize_datetime(value)

    @field_serializer("updated_at")
    def serialize_updated_at(self, value: datetime) -> str:
        return serialize_datetime(value)


class OrganizationCreate(OrganizationBase):
    pass


class Organization(OrganizationBase, table=True):
    """Organization model for database operations"""

    id: int = Field(primary_key=True)

    # Relationships
    users: List["UsersOrganizations"] = Relationship(back_populates="organization")
    dashboards: List["Dashboard"] = Relationship(back_populates="organization")
    tiles: List["Tile"] = Relationship(back_populates="organization")
