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
    
    async def process_query(self, query: str) -> Dict[str, Any]:
        """Process a natural language query and return results"""
        try:
            # Generate SQL with the converter
            result = await self.converter.generate_and_execute_with_retry(
                query,
                query_building_steps=self.query_history
            )
            
            # Add SQL generation step with token usage
            tokens_used = result.get('tokens_used', 0)
            self.total_tokens += tokens_used
            
            # Determine if this is an informational response or SQL response
            is_sql_response = result.get('is_sql_response', True)
            
            if is_sql_response:
                # Add SQL generation to history
                self.query_history.append({
                    'type': 'sql_generation',
                    'content': result['sql'],
                    'explanation': result['explanation'],
                    'tokens_used': tokens_used,
                    'timestamp': datetime.now()
                })
                
                # Add execution result
                if result['execution_result']['success']:
                    data = result['execution_result']
                    # Handle all data results as a dataframe for consistent UI display
                    if data['result_type'] == 'multiple_rows':
                        # Check if there are any rows before creating DataFrame
                        if data['rows'] and len(data['rows']) > 0:
                            df = pd.DataFrame(data['rows'])
                            self.query_history.append({
                                'type': 'result',
                                'content': df,
                                'timestamp': datetime.now()
                            })
                        else:
                            # For empty results, add a structured result
                            self.query_history.append({
                                'type': 'result',
                                'content': {
                                    'result_type': 'multiple_rows',
                                    'rows': [],
                                    'row_count': 0
                                },
                                'timestamp': datetime.now()
                            })
                    elif data['result_type'] == 'single_value':
                        # For single values, add as a simple result with result_type
                        self.query_history.append({
                            'type': 'result',
                            'content': {
                                'result_type': 'single_value',
                                'value': data['value']
                            },
                            'timestamp': datetime.now()
                        })
                    else:
                        self.query_history.append({
                            'type': 'result',
                            'content': data,
                            'timestamp': datetime.now()
                        })
                else:
                    self.query_history.append({
                        'type': 'error',
                        'content': result['execution_result']['error'],
                        'timestamp': datetime.now()
                    })
            else:
                # For informational responses, add a different type of result
                self.query_history.append({
                    'type': 'information',
                    'content': result['explanation'],
                    'tokens_used': tokens_used,
                    'timestamp': datetime.now()
                })
                
                # Also add to results for display
                self.query_history.append({
                    'type': 'result',
                    'content': {
                        'result_type': 'information',
                        'value': result['explanation']
                    },
                    'timestamp': datetime.now()
                })
            
            return result
            
        except Exception as e:
            logger.error(f"Error processing query: {str(e)}")
            self.query_history.append({
                'type': 'error',
                'content': str(e),
                'timestamp': datetime.now()
            })
            raise
    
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