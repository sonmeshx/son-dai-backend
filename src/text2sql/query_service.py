import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import pandas as pd
from text2sql.text2sql import TextToSQL

logger = logging.getLogger(__name__)

class QueryService:
    """Service layer for handling text-to-SQL queries"""
    
    def __init__(self, converter: TextToSQL):
        self.converter = converter
        self.query_history: List[Dict[str, Any]] = []
        self.total_tokens = 0
        # Store the dashboard_id for reference
        self.dashboard_id = getattr(converter, '_current_dashboard_id', None)
    
    def add_error_to_history(self, error_message: str):
        """Add an error to the query history"""
        self.query_history.append({
            "type": "error",
            "content": error_message,
            "timestamp": datetime.now()
        })
        logger.error(f"Added error to query history: {error_message}")
    
    async def process_query(self, query: str) -> Dict[str, Any]:
        """
        Process a natural language query and return results
        
        Args:
            query: The natural language query to process
            
        Returns:
            Dictionary with the query results
            
        Raises:
            Exception: Any errors encountered during query processing are propagated
        """
        # Add dashboard context to the query if dashboard_id is present
        enhanced_query = query
        if self.dashboard_id:
            # If dashboard_id is provided, we'll add a hint to the query
            # This will help the LLM understand the context
            enhanced_query = f"For the current dashboard, {query}"
            logger.info(f"Enhanced query with dashboard context for dashboard_id {self.dashboard_id}")
        
        # Generate SQL with the converter
        result = await self.converter.generate_and_execute_with_retry(
            enhanced_query,
            query_building_steps=self.query_history
        )
        
        # Add SQL generation step with token usage
        tokens_used = result.get('tokens_used', 0)
        self.total_tokens += tokens_used
        
        # Add the result to the query history
        self.query_history.append({
            'type': 'result',
            'content': result.get('execution_result', {}),
            'timestamp': datetime.now(),
            'query': query,
            'sql': result.get('sql', ''),
            'explanation': result.get('explanation', '')
        })
        
        return result
    
    def clear_history(self):
        """Clear query history and reset token count"""
        self.query_history = []
        self.total_tokens = 0
    
    def get_query_history(self) -> List[Dict[str, Any]]:
        """Get the query history"""
        return self.query_history
    
    def get_total_tokens(self) -> int:
        """Get total tokens used"""
        return self.total_tokens
    
    def get_dashboard_id(self) -> Optional[str]:
        """Get the current dashboard ID"""
        return self.dashboard_id
    
    def format_result(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """Format a result for display"""
        # Check if this is an informational response
        if not result.get('is_sql_response', True):
            return {
                'type': 'information',
                'value': result['explanation'],
                'success': True
            }
            
        # Handle SQL responses
        if result['execution_result']['success']:
            data = result['execution_result']
            if data['result_type'] == 'single_value':
                return {
                    'type': 'single_value', 
                    'value': data['value'],
                    'success': True
                }
            elif data['result_type'] == 'information':  # New type for informational responses
                return {
                    'type': 'information',
                    'value': data['value'],
                    'success': True
                }
            else:  # multiple_rows
                return {
                    'type': 'multiple_rows',
                    'row_count': data['row_count'],
                    'rows': data['rows'],
                    'success': True
                }
        else:
            return {
                'type': 'error',
                'error': result['execution_result']['error'],
                'success': False
            } 