from sqlalchemy.ext.asyncio import AsyncSession

from ..db.database import BaseRepository
from ..models.sql_organisations import Organization, OrganizationCreate


class OrganizationService(BaseRepository):
    """Repository for User-specific database operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def create(self, organization: OrganizationCreate) -> Organization:
        """Create a new organization"""
        return await super().create(organization)
