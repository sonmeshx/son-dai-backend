import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, date, UTC, timedelta
from odmantic import AIOEngine, query
from bson import ObjectId

from models.user_conversations import (
    Conversation, 
    Message, 
    UserFeedback, 
    UserActivityStat,
    MessageRole,
    FeedbackType
)
from async_mongo_client import engine

logger = logging.getLogger(__name__)

class ConversationService:
    """Service for managing user conversations, feedback, and activity stats"""
    
    def __init__(self, engine: AIOEngine = engine):
        self.engine = engine
    
    async def create_conversation(self, user_id: str, dashboard_id: Optional[str] = None) -> Conversation:
        """
        Create a new conversation for a user
        
        Args:
            user_id: ID of the user
            dashboard_id: Optional ID of a dashboard this conversation relates to
            
        Returns:
            The created conversation
        """
        conversation = Conversation(
            user_id=user_id,
            dashboard_id=dashboard_id,
            title="New conversation",  # Default title
            is_active=True
        )
        return await self.engine.save(conversation)
    
    async def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        """Get a conversation by ID"""
        try:
            return await self.engine.find_one(Conversation, Conversation.id == ObjectId(conversation_id))
        except Exception as e:
            logger.error(f"Error getting conversation {conversation_id}: {e}")
            return None
    
    async def get_user_conversations(self, user_id: str, active_only: bool = False) -> List[Conversation]:
        """Get all conversations for a user"""
        query_filter = Conversation.user_id == user_id
        if active_only:
            query_filter = query_filter & (Conversation.is_active == True)
        return await self.engine.find(Conversation, query_filter, sort=Conversation.updated_at.desc())
    
    async def update_conversation_title(self, conversation_id: str, title: str) -> bool:
        """Update the title of a conversation"""
        conversation = await self.get_conversation(conversation_id)
        if not conversation:
            return False
        
        conversation.title = title
        conversation.updated_at = datetime.now(UTC)
        await self.engine.save(conversation)
        return True
    
    async def mark_conversation_inactive(self, conversation_id: str) -> bool:
        """Mark a conversation as inactive"""
        conversation = await self.get_conversation(conversation_id)
        if not conversation:
            return False
        
        conversation.is_active = False
        conversation.updated_at = datetime.now(UTC)
        await self.engine.save(conversation)
        return True
    
    async def add_message(
        self, 
        conversation_id: str, 
        user_id: str, 
        role: MessageRole, 
        content: str,
        tokens_used: Optional[int] = None,
        sql_generated: Optional[str] = None,
        execution_success: Optional[bool] = None,
        processing_time: Optional[float] = None,
        retries: Optional[int] = None,
        execution_result: Optional[Dict[str, Any]] = None,
        tool_name: Optional[str] = None,
        tool_input: Optional[Dict[str, Any]] = None,
        tool_output: Optional[Dict[str, Any]] = None,
        schema_id: Optional[str] = None,
        schema_description: Optional[str] = None
    ) -> Message:
        """
        Add a message to a conversation
        
        Args:
            conversation_id: ID of the conversation
            user_id: ID of the user
            role: Role of the message (user, assistant, system, tool)
            content: Message content
            tokens_used: Number of tokens used (for assistant messages)
            sql_generated: SQL query generated (if applicable)
            execution_success: Whether SQL execution was successful
            processing_time: Time taken to process the query in seconds
            retries: Number of retries needed to fix the query
            execution_result: Complete execution result from Trino
            tool_name: Name of the tool used (for tool messages)
            tool_input: Input parameters for the tool
            tool_output: Output from the tool
            schema_id: Schema ID (for system messages)
            schema_description: Schema description (for system messages)
            
        Returns:
            The created message
        """
        # Update conversation's updated_at time
        conversation = await self.get_conversation(conversation_id)
        if conversation:
            conversation.updated_at = datetime.now(UTC)
            await self.engine.save(conversation)
        
        # Create and save the message
        message = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            content=content,
            tokens_used=tokens_used,
            sql_generated=sql_generated,
            execution_success=execution_success,
            processing_time=processing_time,
            retries=retries,
            execution_result=execution_result,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            schema_id=schema_id,
            schema_description=schema_description
        )
        await self.engine.save(message)
        
        # Update user activity stats if needed
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        await self._update_user_activity_stats(
            user_id=user_id,
            activity_date=today,
            message_role=role,
            tokens_used=tokens_used,
            sql_generated=bool(sql_generated),
            execution_success=execution_success,
            processing_time=processing_time,
            retries=retries
        )
        
        return message
    
    async def get_conversation_messages(
        self, 
        conversation_id: str, 
        limit: int = 100, 
        offset: int = 0,
        include_system_messages: bool = False
    ) -> List[Message]:
        """
        Get messages for a conversation
        
        Args:
            conversation_id: ID of the conversation
            limit: Maximum number of messages to return
            offset: Number of messages to skip
            include_system_messages: Whether to include system messages in the results
            
        Returns:
            List of messages
        """
        # Create a query filter for the conversation ID
        query_filter = Message.conversation_id == conversation_id
        
        # Exclude system messages if not explicitly requested
        if not include_system_messages:
            query_filter = query_filter & (Message.role != MessageRole.SYSTEM)
            
        return await self.engine.find(
            Message,
            query_filter,
            sort=Message.timestamp.asc(),
            skip=offset,
            limit=limit
        )
    
    async def add_feedback(
        self,
        conversation_id: str,
        message_id: str,
        user_id: str,
        feedback_type: FeedbackType,
        comment: Optional[str] = None
    ) -> UserFeedback:
        """
        Add user feedback for a message
        
        Args:
            conversation_id: ID of the conversation
            message_id: ID of the message being rated
            user_id: ID of the user giving feedback
            feedback_type: Type of feedback (positive/negative)
            comment: Optional comment explaining the feedback
            
        Returns:
            The created feedback
        """
        # Create and save the feedback
        feedback = UserFeedback(
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=user_id,
            feedback_type=feedback_type,
            comment=comment
        )
        await self.engine.save(feedback)
        
        # Update user activity stats
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        await self._update_feedback_stats(
            user_id=user_id,
            activity_date=today,
            feedback_type=feedback_type
        )
        
        return feedback
    
    async def get_message_feedback(self, message_id: str) -> List[UserFeedback]:
        """Get all feedback for a specific message"""
        return await self.engine.find(UserFeedback, UserFeedback.message_id == message_id)
    
    async def _get_or_create_activity_stats(self, user_id: str, input_date: datetime) -> UserActivityStat:
        """Get or create activity stats for a user on a specific date"""
        # Normalize date to start of day in UTC
        if isinstance(input_date, date):
            normalized_date = datetime.combine(input_date, datetime.min.time()).replace(tzinfo=UTC)
        else:
            normalized_date = input_date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC)
        
        # Try to find existing stats
        stats = await self.engine.find_one(
            UserActivityStat,
            (UserActivityStat.user_id == user_id) & 
            (UserActivityStat.date == normalized_date)
        )
        
        if not stats:
            # Create new stats for this day
            stats = UserActivityStat(
                user_id=user_id,
                date=normalized_date
            )
        
        return stats
    
    async def _update_user_activity_stats(
        self,
        user_id: str,
        activity_date: datetime,
        message_role: MessageRole,
        tokens_used: Optional[int] = None,
        sql_generated: bool = False,
        execution_success: Optional[bool] = None,
        processing_time: Optional[float] = None,
        retries: Optional[int] = None
    ) -> None:
        """
        Update user activity statistics
        
        Args:
            user_id: ID of the user
            activity_date: Date for the statistics
            message_role: Role of the message
            tokens_used: Number of tokens used
            sql_generated: Whether SQL was generated
            execution_success: Whether SQL execution was successful
            processing_time: Time taken to process the query in seconds
            retries: Number of retries needed to fix the query
        """
        # Normalize date to start of day in UTC
        if isinstance(activity_date, date):
            normalized_date = datetime.combine(activity_date, datetime.min.time()).replace(tzinfo=UTC)
        else:
            normalized_date = activity_date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC)
            
        stats = await self._get_or_create_activity_stats(user_id, normalized_date)
        
        # Update counters based on the message
        stats.total_messages += 1
        
        if tokens_used:
            stats.total_tokens += tokens_used
        
        if sql_generated:
            stats.total_sql_queries += 1
            
            if execution_success is not None:
                if execution_success:
                    stats.successful_queries += 1
                else:
                    stats.failed_queries += 1
                    
            if processing_time is not None:
                stats.total_processing_time += processing_time
                
                # Update average processing time
                if stats.total_sql_queries > 0:
                    stats.avg_processing_time = stats.total_processing_time / stats.total_sql_queries
                    
            if retries is not None:
                stats.total_retries += retries
        
        await self.engine.save(stats)
    
    async def _update_feedback_stats(
        self,
        user_id: str,
        activity_date: datetime,
        feedback_type: FeedbackType
    ) -> None:
        """
        Update feedback statistics
        
        Args:
            user_id: ID of the user
            activity_date: Date for the statistics
            feedback_type: Type of feedback given
        """
        # Normalize date to start of day in UTC
        if isinstance(activity_date, date):
            normalized_date = datetime.combine(activity_date, datetime.min.time()).replace(tzinfo=UTC)
        else:
            normalized_date = activity_date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC)
            
        stats = await self._get_or_create_activity_stats(user_id, normalized_date)
        
        # Update feedback counters
        stats.total_feedback += 1
        
        if feedback_type == FeedbackType.POSITIVE:
            stats.positive_feedback += 1
        elif feedback_type == FeedbackType.NEGATIVE:
            stats.negative_feedback += 1
        
        await self.engine.save(stats)
    
    async def increment_conversation_count(self, user_id: str, input_date: datetime) -> None:
        """Increment the conversation count for a user"""
        # Ensure we have a datetime object with UTC timezone
        if isinstance(input_date, date):
            input_date = datetime.combine(input_date, datetime.min.time()).replace(tzinfo=UTC)
        elif input_date.tzinfo is None:
            input_date = input_date.replace(tzinfo=UTC)
            
        stats = await self._get_or_create_activity_stats(user_id, input_date)
        stats.total_conversations += 1
        await self.engine.save(stats)
    
    async def get_user_stats(self, user_id: str, days: int = 30) -> List[UserActivityStat]:
        """Get user activity stats for the last N days"""
        end_date = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        start_date = end_date - timedelta(days=days)
        
        return await self.engine.find(
            UserActivityStat,
            (UserActivityStat.user_id == user_id) & 
            (UserActivityStat.date >= start_date) &
            (UserActivityStat.date <= end_date),
            sort=UserActivityStat.date.asc()
        )
    
    async def get_feedback_summary(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get a summary of feedback statistics
        
        Args:
            user_id: Optional user ID to filter by
            
        Returns:
            Dictionary with feedback summary statistics
        """
        pipeline = []
        
        # Match stage if user_id is provided
        if user_id:
            pipeline.append({"$match": {"user_id": user_id}})
        
        # Group and calculate statistics
        pipeline.append({
            "$group": {
                "_id": None,
                "total_feedback": {"$sum": 1},
                "positive_feedback": {
                    "$sum": {"$cond": [{"$eq": ["$feedback_type", "positive"]}, 1, 0]}
                },
                "negative_feedback": {
                    "$sum": {"$cond": [{"$eq": ["$feedback_type", "negative"]}, 1, 0]}
                }
            }
        })
        
        # Execute the aggregation
        collection = self.engine.get_collection(UserFeedback)
        result = await collection.aggregate(pipeline).to_list(1)
        
        if not result:
            return {
                "total_feedback": 0,
                "positive_feedback": 0,
                "negative_feedback": 0,
                "positive_percentage": 0
            }
        
        stats = result[0]
        positive_percentage = 0
        if stats["total_feedback"] > 0:
            positive_percentage = (stats["positive_feedback"] / stats["total_feedback"]) * 100
        
        return {
            "total_feedback": stats["total_feedback"],
            "positive_feedback": stats["positive_feedback"],
            "negative_feedback": stats["negative_feedback"],
            "positive_percentage": round(positive_percentage, 2)
        }

# Singleton instance for global use
conversation_service = ConversationService() 