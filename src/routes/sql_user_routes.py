from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from db.database import get_async_db
from services.sql_user_service import SQLUserService
from models.sql_models import (
    UserCreate, UserUpdate, UserResponse,
    ConversationCreate, ConversationResponse,
    MessageCreate, MessageResponse,
    UserPreferenceCreate, UserPreferenceResponse,
    UserFeedbackCreate, UserFeedbackResponse,
    PaginatedResponse, APIResponse
)
from .auth_routes import get_current_user  # Assuming you have this

router = APIRouter(prefix="/api/v1/sql", tags=["sql-users"])

# Dependency to get user service
async def get_user_service(session: AsyncSession = Depends(get_async_db)) -> SQLUserService:
    return SQLUserService(session)

# User CRUD endpoints
@router.post("/users", response_model=APIResponse[UserResponse], status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    user_service: SQLUserService = Depends(get_user_service)
):
    """Create a new user"""
    try:
        user = await user_service.create_user(user_data)
        return APIResponse(
            success=True,
            data=user,
            message="User created successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create user: {str(e)}"
        )

@router.get("/users/{user_id}", response_model=APIResponse[UserResponse])
async def get_user(
    user_id: int,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get a user by ID"""
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return APIResponse(
        success=True,
        data=user,
        message="User retrieved successfully"
    )

@router.get("/users", response_model=APIResponse[PaginatedResponse[UserResponse]])
async def get_users(
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Page size"),
    search: Optional[str] = Query(None, description="Search term for email or name"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get paginated list of users with optional filtering"""
    try:
        users = await user_service.get_users_paginated(
            page=page,
            size=size,
            search=search,
            is_active=is_active
        )
        
        return APIResponse(
            success=True,
            data=users,
            message="Users retrieved successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve users: {str(e)}"
        )

@router.put("/users/{user_id}", response_model=APIResponse[UserResponse])
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Update a user"""
    try:
        user = await user_service.update_user(user_id, user_data)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return APIResponse(
            success=True,
            data=user,
            message="User updated successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update user: {str(e)}"
        )

@router.delete("/users/{user_id}", response_model=APIResponse[dict])
async def delete_user(
    user_id: int,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Delete a user"""
    try:
        success = await user_service.delete_user(user_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return APIResponse(
            success=True,
            data={"deleted_user_id": user_id},
            message="User deleted successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete user: {str(e)}"
        )

# Conversation endpoints
@router.post("/conversations", response_model=APIResponse[ConversationResponse], status_code=status.HTTP_201_CREATED)
async def create_conversation(
    conversation_data: ConversationCreate,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Create a new conversation"""
    try:
        # Ensure the conversation belongs to the current user
        if conversation_data.user_id != current_user.get("sub"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Can only create conversations for yourself"
            )
        
        conversation = await user_service.create_conversation(conversation_data)
        
        return APIResponse(
            success=True,
            data=conversation,
            message="Conversation created successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create conversation: {str(e)}"
        )

@router.get("/conversations", response_model=APIResponse[List[ConversationResponse]])
async def get_user_conversations(
    limit: int = Query(50, ge=1, le=100, description="Maximum number of conversations"),
    only_active: bool = Query(True, description="Only return active conversations"),
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get conversations for the current user"""
    try:
        user_id = int(current_user.get("sub"))
        conversations = await user_service.get_user_conversations(
            user_id=user_id,
            limit=limit,
            only_active=only_active
        )
        
        return APIResponse(
            success=True,
            data=conversations,
            message="Conversations retrieved successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve conversations: {str(e)}"
        )

# Message endpoints
@router.post("/messages", response_model=APIResponse[MessageResponse], status_code=status.HTTP_201_CREATED)
async def add_message(
    message_data: MessageCreate,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Add a new message to a conversation"""
    try:
        # Verify the conversation belongs to the current user
        # This would require additional logic to check conversation ownership
        message = await user_service.add_message(message_data)
        
        return APIResponse(
            success=True,
            data=message,
            message="Message added successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to add message: {str(e)}"
        )

@router.get("/conversations/{conversation_id}/messages", response_model=APIResponse[List[MessageResponse]])
async def get_conversation_messages(
    conversation_id: int,
    limit: int = Query(100, ge=1, le=500, description="Maximum number of messages"),
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get messages for a specific conversation"""
    try:
        # Verify the conversation belongs to the current user
        # This would require additional logic to check conversation ownership
        messages = await user_service.get_conversation_messages(
            conversation_id=conversation_id,
            limit=limit
        )
        
        return APIResponse(
            success=True,
            data=messages,
            message="Messages retrieved successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve messages: {str(e)}"
        )

# User preference endpoints
@router.post("/users/{user_id}/preferences", response_model=APIResponse[UserPreferenceResponse])
async def set_user_preference(
    user_id: int,
    key: str = Query(..., description="Preference key"),
    value: str = Query(..., description="Preference value"),
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Set a user preference"""
    try:
        # Ensure the user can only set their own preferences
        if user_id != int(current_user.get("sub")):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Can only set preferences for yourself"
            )
        
        preference = await user_service.set_user_preference(user_id, key, value)
        
        return APIResponse(
            success=True,
            data=preference,
            message="Preference set successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to set preference: {str(e)}"
        )

@router.get("/users/{user_id}/preferences", response_model=APIResponse[List[UserPreferenceResponse]])
async def get_user_preferences(
    user_id: int,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get all preferences for a user"""
    try:
        # Ensure the user can only view their own preferences
        if user_id != int(current_user.get("sub")):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Can only view your own preferences"
            )
        
        preferences = await user_service.get_user_preferences(user_id)
        
        return APIResponse(
            success=True,
            data=preferences,
            message="Preferences retrieved successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve preferences: {str(e)}"
        )

# User feedback endpoints
@router.post("/feedback", response_model=APIResponse[UserFeedbackResponse], status_code=status.HTTP_201_CREATED)
async def add_user_feedback(
    feedback_data: UserFeedbackCreate,
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Add user feedback for a message"""
    try:
        # Ensure the user can only provide feedback for their own conversations
        # This would require additional logic to check conversation ownership
        feedback = await user_service.add_user_feedback(feedback_data)
        
        return APIResponse(
            success=True,
            data=feedback,
            message="Feedback added successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to add feedback: {str(e)}"
        )

# Analytics endpoints
@router.get("/users/{user_id}/stats", response_model=APIResponse[dict])
async def get_user_stats(
    user_id: int,
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    user_service: SQLUserService = Depends(get_user_service),
    current_user: dict = Depends(get_current_user)
):
    """Get user activity statistics"""
    try:
        # Ensure the user can only view their own stats
        if user_id != int(current_user.get("sub")):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Can only view your own statistics"
            )
        
        stats = await user_service.get_user_stats(user_id, days)
        
        return APIResponse(
            success=True,
            data=stats,
            message="User statistics retrieved successfully"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve user statistics: {str(e)}"
        )

# Authentication endpoint (example)
@router.post("/auth/login", response_model=APIResponse[UserResponse])
async def login(
    email: str = Query(..., description="User email"),
    password: str = Query(..., description="User password"),
    user_service: SQLUserService = Depends(get_user_service)
):
    """Authenticate a user with email and password"""
    try:
        user = await user_service.authenticate_user(email, password)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        return APIResponse(
            success=True,
            data=user,
            message="Login successful"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Authentication failed: {str(e)}"
        )
