import logging
import time
from typing import List

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db.database import BaseRepository
from ..models.sql_organisations import Organization
from ..models.sql_users import User, UserUpdate
from ..models.sql_users_organizations import OrganizationRole, UsersOrganizations

logger = logging.getLogger(__name__)


class UserService(BaseRepository):
    """Repository for User-specific database operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def get_by_username(self, username: str) -> User | None:
        """Get a user by their username"""
        users = await self.find_by(User, username=username)
        return users[0] if users else None

    async def get_user_organizations(self, user_id: int) -> List[Organization]:
        """Get all organizations a user belongs to"""
        statement = (
            select(UsersOrganizations)
            .where(UsersOrganizations.user_id == user_id)
            .options(selectinload(UsersOrganizations.organization))
        )
        result = await self.session.execute(statement)
        user_orgs = result.scalars().all()

        return [
            user_org.organization for user_org in user_orgs if user_org.organization
        ]

    async def is_user_in_organization(self, user_id: int, organization_id: int) -> bool:
        """Check if a user belongs to a specific organization (optimized with COUNT)"""
        start_time = time.time()
        try:
            # Use COUNT instead of loading full objects (10-30ms faster)
            statement = select(func.count(UsersOrganizations.user_id)).where(
                UsersOrganizations.user_id == user_id,
                UsersOrganizations.organization_id == organization_id,
            )
            result = await self.session.execute(statement)
            count = result.scalar_one()

            elapsed_ms = (time.time() - start_time) * 1000
            # logger.info(
            #     f"is_user_in_organization(user_id={user_id}, org_id={organization_id}) "
            #     f"took {elapsed_ms:.2f}ms, result={count > 0}"
            # )
            return count > 0
        except Exception as e:
            logger.error(
                f"Failed to check user {user_id} in organization {organization_id}: {e}"
            )
            raise

    async def add_user_to_organization(
        self, user_id: int, organization_id: int, role: OrganizationRole
    ) -> UsersOrganizations:
        """Add a user to an organization"""
        user_org = UsersOrganizations(
            user_id=user_id, organization_id=organization_id, role=role
        )
        return await self.add(user_org)

    #     self, user_id: int, organization_id: int
    # ) -> bool:
    #     """Remove a user from an organization (hard delete)"""
    #     user_orgs = await self.find_by(
    #         UserOrganizationLink, user_id=user_id, organization_id=organization_id
    #     )
    #     if user_orgs:
    #         user_org = user_orgs[0]
    #         await self.delete(user_org)
    #         return True
    #     return False

    # async def get_user_organization_role(
    #     self, user_id: int, organization_id: int
    # ) -> Optional[str]:
    #     """Get the role of a user in a specific organization"""
    #     user_orgs = await self.find_by(
    #         UserOrganizationLink, user_id=user_id, organization_id=organization_id
    #     )
    #     return user_orgs[0].role if user_orgs else None

    # async def update_user_organization_role(
    #     self, user_id: int, organization_id: int, new_role: str
    # ) -> bool:
    #     """Update the role of a user in an organization"""
    #     user_orgs = await self.find_by(
    #         UserOrganizationLink, user_id=user_id, organization_id=organization_id
    #     )
    #     if user_orgs:
    #         user_org = user_orgs[0]
    #         user_org.role = new_role
    #         await self.update(user_org)
    #         return True
    #     return False

    # async def get_user_organizations_with_roles(
    #     self, user_id: int
    # ) -> List["OrganizationRole"]:
    #     """Get all organizations a user belongs to with their roles"""
    #     statement = (
    #         select(UserOrganizationLink)
    #         .where(UserOrganizationLink.user_id == user_id)
    #         .options(selectinload(UserOrganizationLink.organization))
    #     )
    #     result = await self.session.execute(statement)
    #     user_orgs = result.scalars().all()

    #     return [
    #         OrganizationRole(
    #             organization=user_org.organization,
    #             role=user_org.role,
    #         )
    #         for user_org in user_orgs
    #         if user_org.organization
    #     ]

    # async def is_user_in_organization_by_username(
    #     self, username: str, organization_id: int
    # ) -> bool:
    #     """Check if a user belongs to a specific organization by username"""
    #     # First get the user by username to get their ID
    #     user = await self.get_by_username(username)
    #     if not user:
    #         return False

    #     # Then check if they're in the organization using their ID
    #     return await self.is_user_in_organization(user.id, organization_id)

    async def update_user(self, user: User, update_data: UserUpdate) -> User:
        # TODO: add validation for the update data
        """Update user information with the provided data"""
        # Update only the fields that are provided
        if update_data.name is not None:
            user.name = update_data.name
        if update_data.theme is not None:
            user.theme = update_data.theme
        if update_data.language is not None:
            user.language = update_data.language
        if update_data.timezone is not None:
            user.timezone = update_data.timezone
        if update_data.picture is not None:
            user.picture = update_data.picture
        # Use the base repository update method
        return await self.update(user)
