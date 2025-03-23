import asyncio
import logging
from text2sql.text2sql import get_text2sql_converter
from text2sql.query_service import QueryService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

async def test_schema_id():
    """Test the schema ID feature for token optimization"""
    # Initialize converter and query service
    converter = await get_text2sql_converter()
    if converter is None:
        print("Failed to initialize the database connection.")
        return
        
    query_service = QueryService(converter)
    print(f"\nUsing LLM provider: {type(converter.llm_provider).__name__}")
    print(f"Schema ID: {converter.schema_id}")
    
    # First query - should send schema
    print("\n=== First query (with schema) ===")
    first_result = await query_service.process_query("What tables do I have?")
    print(f"Response: {first_result['sql']}")
    print(f"Tokens used: {first_result['tokens_used']}")
    
    # Second query - should reference schema by ID
    print("\n=== Second query (with schema ID reference) ===")
    second_result = await query_service.process_query("Show me all columns in the customer table")
    print(f"Response: {second_result['sql']}")
    print(f"Tokens used: {second_result['tokens_used']}")
    
    # Compare token usage
    print("\n=== Token Usage Comparison ===")
    print(f"First query: {first_result['tokens_used']} tokens")
    print(f"Second query: {second_result['tokens_used']} tokens")
    
    # Calculate token savings
    if first_result['tokens_used'] > 0 and second_result['tokens_used'] > 0:
        savings_pct = ((first_result['tokens_used'] - second_result['tokens_used']) / first_result['tokens_used']) * 100
        print(f"Token savings: {savings_pct:.2f}%")
    else:
        print("Could not calculate token savings due to zero usage")
    
    # Reset chat history and generate a new schema ID
    print("\n=== Resetting chat history ===")
    old_schema_id = converter.schema_id
    converter.reset_chat()
    print(f"Old schema ID: {old_schema_id}")
    print(f"New schema ID: {converter.schema_id}")
    
    # Try a query with the new schema ID
    print("\n=== First query after reset (with new schema) ===")
    third_result = await query_service.process_query("Count all records in the customer table")
    print(f"Response: {third_result['sql']}")
    print(f"Tokens used: {third_result['tokens_used']}")

if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(test_schema_id())
    loop.close() 