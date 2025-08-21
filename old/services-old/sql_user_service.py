from typing import List, Optional, Dict, Any
from sqlmodel import SQLModel, select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from db.database import AsyncBaseRepository
from models.sql_models import (
    User, UserCreate, UserUpdate, UserResponse,
    Conversation, ConversationCreate, ConversationResponse,
    Message, MessageCreate, MessageResponse,
    UserPreference, UserPreferenceCreate, UserPreferenceResponse,
    UserFeedback, UserFeedbackCreate, UserFeedbackResponse,
    PaginatedResponse
)
from datetime import datetime, timedelta
import hashlib
import secrets

class SQLUserService(AsyncBaseRepository):
    """User service using SQLModel and async repository pattern"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
    
    # User operations
    async def create_user(self, user_data: UserCreate) -> UserResponse:
        """Create a new user"""
        # Hash the password
        hashed_password = self._hash_password(user_data.password)
        
        # Create user model
        user = User(
            email=user_data.email,
            full_name=user_data.full_name,
            is_active=user_data.is_active,
            hashed_password=hashed_password,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        # Save to database
        created_user = await self.add(user)
        
        # Return response model (excludes password)
        return UserResponse(
            id=created_user.id,
            email=created_user.email,
            full_name=created_user.full_name,
            is_active=created_user.is_active,
            role=created_user.role,
            created_at=created_user.created_at,
            updated_at=created_user.updated_at
        )
    
    async def get_user_by_id(self, user_id: int) -> Optional[UserResponse]:
        """Get user by ID"""
        user = await self.get(User, user_id)
        if not user:
            return None
        
        return UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role=user.role,
            created_at=user.created_at,
            updated_at=user.updated_at
        )
    
    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email (returns full user model for authentication)"""
        statement = select(User).where(User.email == email)
        result = await self.session.exec(statement)
        return result.first()
    
    async def update_user(self, user_id: int, user_data: UserUpdate) -> Optional[UserResponse]:
        """Update user information"""
        user = await self.get(User, user_id)
        if not user:
            return None
        
        # Update fields if provided
        if user_data.email is not None:
            user.email = user_data.email
        if user_data.full_name is not None:
            user.full_name = user_data.full_name
        if user_data.is_active is not None:
            user.is_active = user_data.is_active
        
        user.updated_at = datetime.utcnow()
        
        # Save changes
        updated_user = await self.update(user)
        
        return UserResponse(
            id=updated_user.id,
            email=updated_user.email,
            full_name=updated_user.full_name,
            is_active=updated_user.is_active,
            role=updated_user.role,
            created_at=updated_user.created_at,
            updated_at=updated_user.updated_at
        )
    
    async def delete_user(self, user_id: int) -> bool:
        """Delete a user"""
        user = await self.get(User, user_id)
        if not user:
            return False
        
        await self.delete(user)
        return True
    
    async def get_users_paginated(
        self, 
        page: int = 1, 
        size: int = 20, 
        search: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> PaginatedResponse[UserResponse]:
        """Get paginated list of users with optional filtering"""
        # Build query
        statement = select(User)
        
        # Apply filters
        if search:
            search_filter = or_(
                User.email.contains(search),
                User.full_name.contains(search)
            )
            statement = statement.where(search_filter)
        
        if is_active is not None:
            statement = statement.where(User.is_active == is_active)
        
        # Get total count
        count_statement = select(User).where(statement.whereclause)
        total_result = await self.session.exec(count_statement)
        total = len(total_result.all())
        
        # Apply pagination
        offset = (page - 1) * size
        statement = statement.offset(offset).limit(size)
        
        # Execute query
        result = await self.session.exec(statement)
        users = result.all()
        
        # Convert to response models
        user_responses = [
            UserResponse(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                is_active=user.is_active,
                role=user.role,
                created_at=user.created_at,
                updated_at=user.updated_at
            )
            for user in users
        ]
        
        # Calculate pagination info
        pages = (total + size - 1) // size
        
        return PaginatedResponse(
            items=user_responses,
            total=total,
            page=page,
            size=size,
            pages=pages
        )
    
    # Conversation operations
    async def create_conversation(self, conversation_data: ConversationCreate) -> ConversationResponse:
        """Create a new conversation"""
        conversation = Conversation(
            user_id=conversation_data.user_id,
            title=conversation_data.title,
            dashboard_id=conversation_data.dashboard_id,
            is_active=conversation_data.is_active,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        created_conversation = await self.add(conversation)
        
        return ConversationResponse(
            id=created_conversation.id,
            user_id=created_conversation.user_id,
            title=created_conversation.title,
            dashboard_id=created_conversation.dashboard_id,
            is_active=created_conversation.is_active,
            created_at=created_conversation.created_at,
            updated_at=created_conversation.updated_at
        )
    
    async def get_user_conversations(
        self, 
        user_id: int, 
        limit: int = 50,
        only_active: bool = True
    ) -> List[ConversationResponse]:
        """Get conversations for a specific user"""
        statement = select(Conversation).where(Conversation.user_id == user_id)
        
        if only_active:
            statement = statement.where(Conversation.is_active == True)
        
        statement = statement.order_by(Conversation.updated_at.desc()).limit(limit)
        
        result = await self.session.exec(statement)
        conversations = result.all()
        
        return [
            ConversationResponse(
                id=conv.id,
                user_id=conv.user_id,
                title=conv.title,
                dashboard_id=conv.dashboard_id,
                is_active=conv.is_active,
                created_at=conv.created_at,
                updated_at=conv.updated_at
            )
            for conv in conversations
        ]
    
    # Message operations
    async def add_message(self, message_data: MessageCreate) -> MessageResponse:
        """Add a new message to a conversation"""
        message = Message(
            conversation_id=message_data.conversation_id,
            role=message_data.role,
            content=message_data.content,
            timestamp=message_data.timestamp or datetime.utcnow(),
            tokens_used=message_data.tokens_used,
            sql_generated=message_data.sql_generated,
            execution_success=message_data.execution_success,
            processing_time=message_data.processing_time,
            retries=message_data.retries,
            execution_result=message_data.execution_result,
            tool_name=message_data.tool_name,
            tool_input=message_data.tool_input,
            tool_output=message_data.tool_output,
            schema_id=message_data.schema_id,
            schema_description=message_data.schema_description
        )
        
        created_message = await self.add(message)
        
        # Update conversation timestamp
        conversation = await self.get(Conversation, message_data.conversation_id)
        if conversation:
            conversation.updated_at = datetime.utcnow()
            await self.update(conversation)
        
        return MessageResponse(
            id=created_message.id,
            conversation_id=created_message.conversation_id,
            role=created_message.role,
            content=created_message.content,
            timestamp=created_message.timestamp,
            tokens_used=created_message.tokens_used,
            sql_generated=created_message.sql_generated,
            execution_success=created_message.execution_success,
            processing_time=created_message.processing_time,
            retries=created_message.retries,
            execution_result=created_message.execution_result,
            tool_name=created_message.tool_name,
            tool_input=created_message.tool_input,
            tool_output=created_message.tool_output,
            schema_id=created_message.schema_id,
            schema_description=created_message.schema_description
        )
    
    async def get_conversation_messages(
        self, 
        conversation_id: int, 
        limit: int = 100
    ) -> List[MessageResponse]:
        """Get messages for a specific conversation"""
        statement = select(Message).where(
            Message.conversation_id == conversation_id
        ).order_by(Message.timestamp.asc()).limit(limit)
        
        result = await self.session.exec(statement)
        messages = result.all()
        
        return [
            MessageResponse(
                id=msg.id,
                conversation_id=msg.conversation_id,
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp,
                tokens_used=msg.tokens_used,
                sql_generated=msg.sql_generated,
                execution_success=msg.execution_success,
                processing_time=msg.processing_time,
                retries=msg.retries,
                execution_result=msg.execution_result,
                tool_name=msg.tool_name,
                tool_input=msg.tool_input,
                tool_output=msg.tool_output,
                schema_id=msg.schema_id,
                schema_description=msg.schema_description
            )
            for msg in messages
        ]
    
    # User preference operations
    async def set_user_preference(
        self, 
        user_id: int, 
        key: str, 
        value: str
    ) -> UserPreferenceResponse:
        """Set a user preference (creates or updates)"""
        # Check if preference already exists
        statement = select(UserPreference).where(
            and_(UserPreference.user_id == user_id, UserPreference.preference_key == key)
        )
        result = await self.session.exec(statement)
        existing_pref = result.first()
        
        if existing_pref:
            # Update existing preference
            existing_pref.preference_value = value
            existing_pref.updated_at = datetime.utcnow()
            updated_pref = await self.update(existing_pref)
            
            return UserPreferenceResponse(
                id=updated_pref.id,
                user_id=updated_pref.user_id,
                preference_key=updated_pref.preference_key,
                preference_value=updated_pref.preference_value,
                created_at=updated_pref.created_at,
                updated_at=updated_pref.updated_at
            )
        else:
            # Create new preference
            new_pref = UserPreference(
                user_id=user_id,
                preference_key=key,
                preference_value=value,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            created_pref = await self.add(new_pref)
            
            return UserPreferenceResponse(
                id=created_pref.id,
                user_id=created_pref.user_id,
                preference_key=created_pref.preference_key,
                preference_value=created_pref.preference_value,
                created_at=created_pref.created_at,
                updated_at=created_pref.updated_at
            )
    
    async def get_user_preferences(self, user_id: int) -> List[UserPreferenceResponse]:
        """Get all preferences for a user"""
        statement = select(UserPreference).where(UserPreference.user_id == user_id)
        result = await self.session.exec(statement)
        preferences = result.all()
        
        return [
            UserPreferenceResponse(
                id=pref.id,
                user_id=pref.user_id,
                preference_key=pref.preference_key,
                preference_value=pref.preference_value,
                created_at=pref.created_at,
                updated_at=pref.updated_at
            )
            for pref in preferences
        ]
    
    # User feedback operations
    async def add_user_feedback(self, feedback_data: UserFeedbackCreate) -> UserFeedbackResponse:
        """Add user feedback for a message"""
        feedback = UserFeedback(
            conversation_id=feedback_data.conversation_id,
            message_id=feedback_data.message_id,
            user_id=feedback_data.user_id,
            feedback_type=feedback_data.feedback_type,
            comment=feedback_data.comment,
            timestamp=feedback_data.timestamp or datetime.utcnow()
        )
        
        created_feedback = await self.add(feedback)
        
        return UserFeedbackResponse(
            id=created_feedback.id,
            conversation_id=created_feedback.conversation_id,
            message_id=created_feedback.message_id,
            user_id=created_feedback.user_id,
            feedback_type=created_feedback.feedback_type,
            comment=created_feedback.comment,
            timestamp=created_feedback.timestamp
        )
    
    # Analytics and statistics
    async def get_user_stats(self, user_id: int, days: int = 30) -> Dict[str, Any]:
        """Get user activity statistics for the last N days"""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # Count conversations
        conv_statement = select(Conversation).where(
            and_(Conversation.user_id == user_id, Conversation.created_at >= cutoff_date)
        )
        conv_result = await self.session.exec(conv_statement)
        total_conversations = len(conv_result.all())
        
        # Count messages
        msg_statement = select(Message).join(Conversation).where(
            and_(Conversation.user_id == user_id, Message.timestamp >= cutoff_date)
        )
        msg_result = await self.session.exec(msg_statement)
        total_messages = len(msg_result.all())
        
        # Count feedback
        feedback_statement = select(UserFeedback).where(
            and_(UserFeedback.user_id == user_id, UserFeedback.timestamp >= cutoff_date)
        )
        feedback_result = await self.session.exec(feedback_statement)
        total_feedback = len(feedback_result.all())
        
        # Count positive feedback
        positive_feedback_statement = select(UserFeedback).where(
            and_(
                UserFeedback.user_id == user_id,
                UserFeedback.feedback_type == "positive",
                UserFeedback.timestamp >= cutoff_date
            )
        )
        positive_result = await self.session.exec(positive_feedback_statement)
        positive_feedback = len(positive_result.all())
        
        return {
            "user_id": user_id,
            "period_days": days,
            "total_conversations": total_conversations,
            "total_messages": total_messages,
            "total_feedback": total_feedback,
            "positive_feedback": positive_feedback,
            "negative_feedback": total_feedback - positive_feedback,
            "feedback_ratio": positive_feedback / total_feedback if total_feedback > 0 else 0
        }
    
    # Utility methods
    def _hash_password(self, password: str) -> str:
        """Hash a password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def _verify_password(self, password: str, hashed: str) -> bool:
        """Verify a password against its hash"""
        return self._hash_password(password) == hashed
    
    async def authenticate_user(self, email: str, password: str) -> Optional[UserResponse]:
        """Authenticate a user with email and password"""
        user = await self.get_user_by_email(email)
        if not user or not user.is_active:
            return None
        
        if not self._verify_password(password, user.hashed_password):
            return None
        
        return UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            role=user.role,
            created_at=user.created_at,
            updated_at=user.updated_at
        )
