import streamlit as st
import asyncio
import pandas as pd
import argparse
from text2sql.text2sql import TextToSQL, initialize_converter
from text2sql.query_service import QueryService
import logging
from datetime import datetime
import sys

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

def run_cli():
    """Run the CLI interface"""
    print("\n=== Talk to Your Data CLI ===")
    print("Type 'exit' to quit")
    print("Type 'execute' after generating SQL to execute it")
    print("Type 'reset' to reset the chat history")
    print("Type 'fix' to fix a failed SQL query")
    print("Type 'retry' to retry the last query")
    
    # Initialize converter and query service
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        converter = loop.run_until_complete(initialize_converter())
        loop.close()
        
        if converter is None:
            print("Failed to initialize the database connection.")
            return
            
        query_service = QueryService(converter)
        print(f"\nUsing LLM provider: {type(converter.llm_provider).__name__}")
        
        last_sql = None
        last_error = None
        last_query = None
        
        while True:
            query = input("\nEnter natural language query (or 'execute', 'fix', 'reset', 'retry', 'exit'): ")
            
            if query.lower() in ['exit', 'quit', 'q']:
                break
                
            if query.lower() == 'reset':
                query_service.clear_history()
                last_sql = None
                last_error = None
                last_query = None
                print("Chat history has been reset.")
                continue
                
            if query.lower() == 'retry' and last_query:
                print(f"\nRetrying query: '{last_query}'\n")
                query = last_query
                
            if query.lower() == 'fix' and last_sql and last_error:
                print("\nFixing SQL...\n")
                result = converter.fix_sql_error(last_sql, last_error)
                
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
                            headers = list(execution_result["rows"][0].keys())
                            print("  | ".join(headers))
                            print("-" * (sum(len(h) for h in headers) + 3 * len(headers)))
                            
                            for row in execution_result["rows"][:10]:
                                print("  | ".join(str(row[h]) for h in headers))
                            
                            if execution_result['row_count'] > 10:
                                print(f"... and {execution_result['row_count'] - 10} more rows")
                else:
                    last_error = execution_result["error"]
                    print(f"Error: {last_error}")
                    print("\nType 'fix' to ask the model to fix the SQL query")
                
                continue
                
            if query.lower() not in ['execute', 'fix', 'reset', 'retry', 'exit']:
                last_query = query
                
            print("\nGenerating SQL with auto-retry...\n")
            try:
                result = query_service.process_query(query)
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
                            headers = list(execution_result["rows"][0].keys())
                            print("  | ".join(headers))
                            print("-" * (sum(len(h) for h in headers) + 3 * len(headers)))
                            
                            for row in execution_result["rows"][:10]:
                                print("  | ".join(str(row[h]) for h in headers))
                            
                            if execution_result['row_count'] > 10:
                                print(f"... and {execution_result['row_count'] - 10} more rows")
                else:
                    print("\nExecution failed:")
                    print(f"Error: {last_error}")
                    
                    if not result["execution_result"].get("connection_error", False):
                        print("\nType 'fix' to ask the model to fix the SQL query")
                    else:
                        print("\nType 'retry' to try again")
                
                print("\n" + "-" * 50)
                
            except Exception as e:
                print(f"Error: {str(e)}")
                print("\nType 'retry' to try again")
                
    except Exception as e:
        print(f"An error occurred: {str(e)}")

def run_streamlit():
    """Run the Streamlit interface"""
    # Initialize session state
    if 'query_service' not in st.session_state:
        st.session_state.query_service = None
    if 'converter' not in st.session_state:
        st.session_state.converter = None
    if 'query_history' not in st.session_state:
        st.session_state.query_history = []

    # Page config
    st.set_page_config(
        page_title="Talk to Your Data",
        page_icon="🗣️",
        layout="wide"
    )

    # Custom CSS
    st.markdown("""
    <style>
        .step-box {
            background-color: #f0f2f6;
            border-radius: 5px;
            padding: 10px;
            margin: 5px 0;
        }
        .sql-box {
            background-color: #1e1e1e;
            color: #ffffff;
            border-radius: 5px;
            padding: 10px;
            font-family: 'Courier New', Courier, monospace;
        }
        .result-box {
            border: 1px solid #e0e0e0;
            border-radius: 5px;
            padding: 10px;
            margin: 10px 0;
        }
        .token-info {
            color: #666;
            font-size: 0.8em;
            margin-top: 5px;
        }
    </style>
    """, unsafe_allow_html=True)

    # Title and description
    st.title("🗣️ Talk to Your Data")
    st.markdown("""
    This app allows you to query your data using natural language. Simply type your question,
    and the AI will convert it into SQL and fetch the results for you.
    """)

    # Initialize converter and query service
    if st.session_state.converter is None:
        st.info("Initializing connection to database...")
        try:
            loop = asyncio.new_event_loop()
            converter = loop.run_until_complete(initialize_converter())
            loop.close()
            
            if converter is not None:
                st.session_state.converter = converter
                st.session_state.query_service = QueryService(converter)
                st.success("Successfully connected to the database!")
            else:
                st.error("Failed to initialize the database connection. Please refresh the page to try again.")
                st.stop()
        except Exception as e:
            st.error(f"An error occurred during initialization: {str(e)}")
            st.stop()

    # Create two columns for the layout
    col1, col2 = st.columns([2, 1])

    with col1:
        # Query input with form
        with st.form(key='query_form', clear_on_submit=False):
            query = st.text_area(
                "Ask a question about your data:",
                height=100,
                key="query_input",
                help="Press Enter to submit, Shift+Enter for new line"
            )
            submit = st.form_submit_button("Submit", use_container_width=True)
            
            if submit and query:
                try:
                    # Run the async function using asyncio
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    result = loop.run_until_complete(st.session_state.query_service.process_query(query))
                    loop.close()
                    
                    # Display query building process
                    for step in st.session_state.query_service.get_query_history():
                        # Set expanded=True only for results
                        is_expanded = step['type'] == 'result'
                        with st.expander(f"{step['type'].replace('_', ' ').title()} - {step['timestamp'].strftime('%H:%M:%S')}", expanded=is_expanded):
                            if step['type'] == 'sql_generation':
                                st.markdown("**Generated SQL:**")
                                st.markdown(f"```sql\n{step['content']}\n```")
                                st.markdown("**Explanation:**")
                                st.markdown(step['explanation'])
                                if 'tokens_used' in step:
                                    st.markdown(f"<div class='token-info'>Tokens used: {step['tokens_used']:,}</div>", unsafe_allow_html=True)
                            
                            elif step['type'] == 'result':
                                if isinstance(step['content'], pd.DataFrame):
                                    st.dataframe(step['content'])
                                else:
                                    data = step['content']
                                    if data['result_type'] == 'single_value':
                                        st.markdown(f"## {data['value']}")
                                    elif data['result_type'] == 'single_row':
                                        for key, value in data['row'].items():
                                            st.markdown(f"**{key}:** {value}")
                                    else:
                                        st.json(data)
                            
                            elif step['type'] == 'error':
                                st.error(step['content'])
                    
                except Exception as e:
                    st.error(f"An error occurred: {str(e)}")

    with col2:
        # Display stats
        st.markdown("### Stats")
        
        # Calculate token cost ($1.63 per million tokens)
        token_cost = (st.session_state.query_service.get_total_tokens() / 1_000_000) * 1.63
        
        # Display token stats with cost
        st.markdown(f"""
        **Total Tokens Used:** {st.session_state.query_service.get_total_tokens():,}  
        **Estimated Cost:** ${token_cost:.4f}
        """)
        
        if st.button("Clear History"):
            st.session_state.query_service.clear_history()
            st.experimental_rerun()
        
        # Display query history
        st.markdown("### Query History")
        for step in st.session_state.query_service.get_query_history():
            if step['type'] == 'sql_generation':
                st.markdown(f"**Query:** {step['content']}")

def main():
    """Main entry point that determines which interface to use"""
    parser = argparse.ArgumentParser(description='Talk to Your Data')
    parser.add_argument('--cli', action='store_true', help='Run in CLI mode')
    args = parser.parse_args()
    
    if args.cli:
        run_cli()
    else:
        sys.argv.extend(["--server.port", "8501"])  # Default or your preferred port
        run_streamlit()

if __name__ == "__main__":
    main()