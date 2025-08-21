from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from auth import UserToken, VerifyToken
from db.database import get_async_session
from models.sql_models import User, UserRepository

router = APIRouter(prefix="/api/v1/users", tags=["users"])

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]


@router.get("/me")
async def get_current_user_info(
    userToken: UserToken = Depends(VerifyToken().verify),
    session: AsyncSession = Depends(get_async_session),
    token: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
) -> User:
    """
    Get current user information or create if doesn't exist.
    Uses the JWT token subject (sub) to identify the user.
    """
    # Extract user ID from token
    user_id = userToken.sub
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token subject (sub) is required",
        )

    user_repo = UserRepository(session)
    user = await user_repo.get_by_username(user_id)
    print(f"Looking for user with username: {user_id}")
    print(f"Found existing user: {user}")
    if user:
        return user
    else:
        print(f"No existing user found, creating new user with username: {user_id}")
        # Get user info from Auth0
        user_info = await VerifyToken().get_user_info(userToken.sub, token.credentials)

        username = user_info.sub
        email = user_info.email
        print(f"User info from Auth0 - username: {username}, email: {email}")
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email is required in token to create new user",
            )

        # Check if user already exists with this email
        existing_user_by_email = await user_repo.find_by(User, email=email)
        print(
            f"Checking for existing user with email: {email}, found: {existing_user_by_email}"
        )
        if existing_user_by_email:
            # User exists with this email, return the existing user
            return existing_user_by_email[0]

        # Extract name from token if available
        full_name = user_info.name or user_info.given_name + " " + user_info.family_name
        if not full_name.strip():
            full_name = email.split("@")[0]  # Use email prefix as fallback

        # Create new user using repository
        new_user = User(
            email=email,
            full_name=full_name,
            role="user",
            username=username,
        )

        try:
            # Add the user to the database and return it
            created_user = await user_repo.add(new_user)
            print(f"Created user: {created_user}")
            return created_user
        except Exception as add_error:
            print(f"Error adding user: {add_error}")
            # Check if the error is due to a constraint violation
            if (
                "duplicate key" in str(add_error).lower()
                or "unique constraint" in str(add_error).lower()
            ):
                # User might have been created by another request, try to fetch it
                existing_user = await user_repo.get_by_username(username)
                if existing_user:
                    return existing_user
            raise add_error
