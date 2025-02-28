import asyncio
import asyncpg
import sys
import os
from typing import Dict, Any
import logging
from config import config
from postgres.product import get_all_products_by_mesh_id
from text2sql.text2sql import TextToSQL
from text2sql.llm_provider import LLMRequestError

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def cli_demo():
    """Command-line demo for testing the text-to-SQL converter"""
    logger.info("Starting CLI demo")
    
    # Connect to PostgreSQL
    logger.info(f"Connecting to PostgreSQL: {config.postgres_dsn}")
    conn = await asyncpg.connect(config.postgres_dsn)
    
    # Get products
    logger.info("Fetching products from database")
    products = await get_all_products_by_mesh_id(conn, 1)
    logger.info(f"Found {len(products)} products")
    
    # Create converter
    logger.info("Creating TextToSQL converter")
    converter = TextToSQL(products=products)
    
    print(f"\nUsing LLM provider: {type(converter.llm_provider).__name__}")
    print("Type 'exit' to quit")
    print("Type 'execute' after generating SQL to execute it")
    print("Type 'reset' to reset the chat history")
    print("Type 'fix' to fix a failed SQL query")
    print("Type 'retry' to retry the last query")
    
    last_sql = None
    last_error = None
    last_query = None
    
    while True:
        query = input("\nEnter natural language query (or 'execute', 'fix', 'reset', 'retry', 'exit'): ")
        
        if query.lower() in ['exit', 'quit', 'q']:
            break
            
        if query.lower() == 'reset':
            converter.reset_chat()
            last_sql = None
            last_error = None
            last_query = None
            print("Chat history has been reset.")
            continue
            
        if query.lower() == 'retry' and last_query:
            print(f"\nRetrying query: '{last_query}'\n")
            query = last_query
            # Continue to processing the query below
            
        if query.lower() == 'fix' and last_sql and last_error:
            print("\nFixing SQL...\n")
            result = converter.fix_sql_error(last_sql, last_error)
            
            # Check if there was a connection error
            if result.get("connection_error", False):
                print(f"Error: {result.get('explanation', 'Failed to connect to the language model.')}")
                print("\nType 'retry' to try again.")
                continue
                
            last_sql = result["sql"]
            last_error = None
            
            print("Fixed SQL:")
            print("---")
            print(result["sql"])
            print("\nExplanation:")
            print("---")
            print(result["explanation"])
            print("\nType 'execute' to run this SQL query")
            print("\n" + "-" * 50)
            continue
            
        if query.lower() == 'execute' and last_sql:
            print("\nExecuting SQL...\n")
            execution_result = converter.execute_sql(last_sql)
            
            if execution_result["success"]:
                print(f"Result type: {execution_result['result_type']}")
                
                if execution_result["result_type"] == "single_value":
                    print(f"Value: {execution_result['value']}")
                    
                elif execution_result["result_type"] == "single_row":
                    print("Row:")
                    for key, value in execution_result["row"].items():
                        print(f"  {key}: {value}")
                        
                elif execution_result["result_type"] == "multiple_rows":
                    print(f"Row count: {execution_result['row_count']}")
                    if execution_result['row_count'] > 0:
                        # Print column headers
                        headers = list(execution_result["rows"][0].keys())
                        print("  | ".join(headers))
                        print("-" * (sum(len(h) for h in headers) + 3 * len(headers)))
                        
                        # Print rows (limit to 10 for display)
                        for row in execution_result["rows"][:10]:
                            print("  | ".join(str(row[h]) for h in headers))
                        
                        if execution_result['row_count'] > 10:
                            print(f"... and {execution_result['row_count'] - 10} more rows")
            else:
                last_error = execution_result["error"]
                print(f"Error: {last_error}")
                print("\nType 'fix' to ask the model to fix the SQL query")
            
            continue
            
        # Save the current query for potential retry
        if query.lower() not in ['execute', 'fix', 'reset', 'retry', 'exit']:
            last_query = query
            
        print("\nGenerating SQL with auto-retry...\n")
        result = converter.generate_and_execute_with_retry(query)
        
        # Check if there was a connection error
        if result.get("execution_result", {}).get("connection_error", False):
            print(f"Error: {result.get('explanation', 'Failed to connect to the language model.')}")
            print("\nType 'retry' to try again.")
            continue
            
        last_sql = result["sql"]
        
        if result["execution_result"]["success"]:
            print("SQL (executed successfully):")
            if result["retries"] > 0:
                print(f"(Fixed after {result['retries']} retries)")
        else:
            print("SQL (execution failed):")
            last_error = result["execution_result"]["error"]
        
        print("---")
        print(result["sql"])
        print("\nExplanation:")
        print("---")
        print(result["explanation"])
        
        if result["execution_result"]["success"]:
            print("\nResults:")
            print("---")
            execution_result = result["execution_result"]
            
            if execution_result["result_type"] == "single_value":
                print(f"Value: {execution_result['value']}")
                
            elif execution_result["result_type"] == "single_row":
                print("Row:")
                for key, value in execution_result["row"].items():
                    print(f"  {key}: {value}")
                    
            elif execution_result["result_type"] == "multiple_rows":
                print(f"Row count: {execution_result['row_count']}")
                if execution_result['row_count'] > 0:
                    # Print column headers
                    headers = list(execution_result["rows"][0].keys())
                    print("  | ".join(headers))
                    print("-" * (sum(len(h) for h in headers) + 3 * len(headers)))
                    
                    # Print rows (limit to 10 for display)
                    for row in execution_result["rows"][:10]:
                        print("  | ".join(str(row[h]) for h in headers))
                    
                    if execution_result['row_count'] > 10:
                        print(f"... and {execution_result['row_count'] - 10} more rows")
        else:
            print("\nExecution failed:")
            print(f"Error: {last_error}")
            
            # Only suggest fix if it's not a connection error
            if not result["execution_result"].get("connection_error", False):
                print("\nType 'fix' to ask the model to fix the SQL query")
            else:
                print("\nType 'retry' to try again")
        
        print("\n" + "-" * 50)
    
    # Close the database connection
    await conn.close()
    logger.info("CLI demo completed")

def main():
    """Main entry point for the CLI demo"""
    try:
        asyncio.run(cli_demo())
    except KeyboardInterrupt:
        print("\nExiting...")
    except Exception as e:
        logger.error(f"Error in CLI demo: {e}", exc_info=True)
        print(f"\nError: {e}")

if __name__ == "__main__":
    main() 