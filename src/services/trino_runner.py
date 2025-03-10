from aiotrino.dbapi import connect
from typing import List, Dict, Any, Union, Optional, Tuple
import pandas as pd
import logging
import traceback
from config import config

logger = logging.getLogger(__name__)

class TrinoRunner:
    def __init__(self):
        self._conn = None
    
    def _get_connection(self) -> Any:
        """Get or create a Trino connection."""
        # if self._conn is None:
        self._conn = connect(
            host=config.trino_host,
            port=config.trino_port,
            user=config.trino_user,
            catalog='iceberg',
            schema='default'
        )
        return self._conn
    
    async def close(self):
        """Close the Trino connection if it exists."""
        if self._conn:
            await self._conn.close()
            self._conn = None
    
    async def execute_query(self, query: str) -> Tuple[bool, Union[List[Dict[str, Any]], str]]:
        """
        Execute a SQL query and return the results as a list of dictionaries.
        
        Args:
            query: SQL query to execute
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: List of dictionaries, where each dictionary represents a row with column names as keys
            - If failure: Error message as a string
        """
        conn = None
        cursor = None
        
        try:
            logger.info(f"Executing query: {query}")
            
            # Get connection
            try:
                conn = self._get_connection()
            except Exception as e:
                error_msg = f"Failed to connect to Trino: {str(e)}"
                logger.error(error_msg)
                logger.error(traceback.format_exc())
                return False, error_msg
            
            # Get cursor
            try:
                cursor = await conn.cursor()
            except Exception as e:
                error_msg = f"Failed to create cursor: {str(e)}"
                logger.error(error_msg)
                logger.error(traceback.format_exc())
                return False, error_msg
            
            # Execute query
            try:
                await cursor.execute(query)
            except Exception as e:
                error_msg = f"Query execution failed: {str(e)}"
                logger.error(error_msg)
                logger.error(traceback.format_exc())
                return False, error_msg
                        
            # Fetch all rows
            try:
                rows = await cursor.fetchall()
            except Exception as e:
                error_msg = f"Failed to fetch query results: {str(e)}"
                logger.error(error_msg)
                logger.error(traceback.format_exc())
                return False, error_msg
            
                        # Get column names
            try:
                if cursor.description:
                    columns = [desc[0] for desc in cursor.description]
                else:
                    columns = []
            except Exception as e:
                error_msg = f"Failed to get column metadata: {str(e)}"
                logger.error(error_msg)
                logger.error(traceback.format_exc())
                return False, error_msg

            
            # Convert to list of dictionaries
            results = [dict(zip(columns, row)) for row in rows]
            
            logger.info(f"Query returned {len(results)} rows")
            return True, results
            
        except Exception as e:
            error_msg = f"Error in execute_query: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
        finally:
            if cursor:
                try:
                    await cursor.close()
                except Exception as close_error:
                    logger.error(f"Error closing cursor: {str(close_error)}")
    
    async def execute_query_pandas(self, query: str) -> Tuple[bool, Union[pd.DataFrame, str]]:
        """
        Execute a SQL query and return the results as a pandas DataFrame.
        
        Args:
            query: SQL query to execute
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: pandas DataFrame containing the query results
            - If failure: Error message as a string
        """
        success, result = await self.execute_query(query)
        if success:
            try:
                return True, pd.DataFrame(result)
            except Exception as e:
                error_msg = f"Failed to convert query results to DataFrame: {str(e)}"
                logger.error(error_msg)
                return False, error_msg
        else:
            return False, result
    
    async def get_single_value(self, query: str) -> Tuple[bool, Union[Any, str]]:
        """
        Execute a query and return a single scalar value.
        
        Args:
            query: SQL query that should return a single value
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: The scalar value from the query
            - If failure: Error message as a string
        """
        success, result = await self.execute_query(query)
        if not success:
            return False, result
        
        try:
            if not result:
                return False, "Query returned no results"
            
            if len(result[0]) != 1:
                return False, f"Query returned {len(result[0])} columns, expected 1"
            
            # Return the first value from the first row
            return True, next(iter(result[0].values()))
        except Exception as e:
            error_msg = f"Failed to process single value result: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    async def get_single_row(self, query: str) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """
        Execute a query and return a single row.
        
        Args:
            query: SQL query that should return a single row
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: Dictionary representing the row with column names as keys
            - If failure: Error message as a string
        """
        success, result = await self.execute_query(query)
        if not success:
            return False, result
        
        try:
            if not result:
                return False, "Query returned no results"
            
            if len(result) > 1:
                return False, f"Query returned {len(result)} rows, expected 1"
            
            return True, result[0]
        except Exception as e:
            error_msg = f"Failed to process single row result: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    async def get_multiple_rows(self, query: str) -> Tuple[bool, Union[List[Dict[str, Any]], str]]:
        """
        Execute a query and return multiple rows.
        This is an alias for execute_query for clarity in code.
        
        Args:
            query: SQL query that may return multiple rows
            
        Returns:
            Tuple containing:
            - Boolean indicating success (True) or failure (False)
            - If success: List of dictionaries, where each dictionary represents a row
            - If failure: Error message as a string
        """
        return await self.execute_query(query)

