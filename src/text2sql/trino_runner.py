import trino
from typing import List, Dict, Any, Union, Optional
import pandas as pd
import logging
from config import config

logger = logging.getLogger(__name__)

class TrinoRunner:
    _conn = None
    
    def _get_connection(self) -> trino.dbapi.Connection:
        """Get or create a Trino connection."""
        if self._conn is None:
            self._conn = trino.dbapi.connect(
                host=config.trino_host,
                port=config.trino_port,
                user=config.trino_user
            )
        return self._conn
    
    def close(self):
        """Close the Trino connection if it exists."""
        if self._conn:
            self._conn.close()
            self._conn = None
    
    def execute_query(self, query: str) -> List[Dict[str, Any]]:
        """
        Execute a SQL query and return the results as a list of dictionaries.
        
        Args:
            query: SQL query to execute
            
        Returns:
            List of dictionaries, where each dictionary represents a row with column names as keys
        """
        conn = self._get_connection()
        cursor = conn.cursor()
        
        try:
            logger.info(f"Executing query: {query}")
            cursor.execute(query)
            
            # Get column names
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            
            # Fetch all rows and convert to list of dictionaries
            rows = cursor.fetchall()
            results = [dict(zip(columns, row)) for row in rows]
            
            logger.info(f"Query returned {len(results)} rows")
            return results
        except Exception as e:
            logger.error(f"Error executing query: {str(e)}")
            raise
        finally:
            cursor.close()
    
    def execute_query_pandas(self, query: str) -> pd.DataFrame:
        """
        Execute a SQL query and return the results as a pandas DataFrame.
        
        Args:
            query: SQL query to execute
            
        Returns:
            pandas DataFrame containing the query results
        """
        results = self.execute_query(query)
        return pd.DataFrame(results)
    
    def get_single_value(self, query: str) -> Any:
        """
        Execute a query and return a single scalar value.
        
        Args:
            query: SQL query that should return a single value
            
        Returns:
            The scalar value from the query
            
        Raises:
            ValueError: If the query returns no rows or more than one column
        """
        results = self.execute_query(query)
        
        if not results:
            raise ValueError("Query returned no results")
        
        if len(results[0]) != 1:
            raise ValueError(f"Query returned {len(results[0])} columns, expected 1")
        
        # Return the first value from the first row
        return next(iter(results[0].values()))
    
    def get_single_row(self, query: str) -> Dict[str, Any]:
        """
        Execute a query and return a single row.
        
        Args:
            query: SQL query that should return a single row
            
        Returns:
            Dictionary representing the row with column names as keys
            
        Raises:
            ValueError: If the query returns no rows or more than one row
        """
        results = self.execute_query(query)
        
        if not results:
            raise ValueError("Query returned no results")
        
        if len(results) > 1:
            raise ValueError(f"Query returned {len(results)} rows, expected 1")
        
        return results[0]
    
    def get_multiple_rows(self, query: str) -> List[Dict[str, Any]]:
        """
        Execute a query and return multiple rows.
        This is an alias for execute_query for clarity in code.
        
        Args:
            query: SQL query that may return multiple rows
            
        Returns:
            List of dictionaries, where each dictionary represents a row
        """
        return self.execute_query(query)

