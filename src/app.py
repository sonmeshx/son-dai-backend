import streamlit as st
import asyncio
import pandas as pd
import argparse
from text2sql.text2sql import get_text2sql_converter, cleanup_global_converter
from text2sql.query_service import QueryService
import logging
from datetime import datetime
import sys
import requests
from config import config
from tokens import TokenIntrospector
import time
import atexit
import signal
import threading

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

# Auth configuration
DISABLE_AUTH = False  # Set to True to bypass authentication for development/testing

# Create TokenIntrospector instance for JWT validation
token_introspector = TokenIntrospector(config.secret_key)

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
        converter = loop.run_until_complete(get_text2sql_converter())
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
                            print("No data returned for this query.")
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
                
                if result.get("is_sql_response", True):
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
                                print("No data returned for this query.")
                    else:
                        print("\nExecution failed:")
                        print(f"Error: {last_error}")
                        
                        if not result["execution_result"].get("connection_error", False):
                            print("\nType 'fix' to ask the model to fix the SQL query")
                        else:
                            print("\nType 'retry' to try again")
                else:
                    # Handle informational responses
                    print("\nInformation:")
                    print("---")
                    print(result["explanation"])
                
                print("\n" + "-" * 50)
                
            except Exception as e:
                print(f"Error: {str(e)}")
                print("\nType 'retry' to try again")
                
    except Exception as e:
        print(f"An error occurred: {str(e)}")

async def validate_token(token):
    """
    Verify if the JWT token is valid using the TokenIntrospector
    
    Args:
        token: JWT token to validate
        
    Returns:
        The decoded token data if valid, None otherwise
    """
    try:
        # Use the TokenIntrospector to validate the token
        user_data = await token_introspector.introspect_token(token)
        return user_data
    except Exception as e:
        logger.error(f"Token validation error: {str(e)}")
        return None

def login_form():
    """
    Display a login form and handle authentication with the auth service
    
    Returns:
        True if login is successful, False otherwise
    """
    st.title("🔒 Login to Talk to Your Data")
    
    st.markdown("""
    Please log in with your credentials to access the application.
    """)
    
    # Use columns to create a centered, compact form
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        # Create a form for the login inputs
        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submit_button = st.form_submit_button("Login", use_container_width=True)
            
            if submit_button:
                if not username or not password:
                    st.error("Please enter both username and password")
                    return False
                
                # Show loading indicator during authentication
                with st.spinner("Authenticating..."):
                    # Attempt to authenticate with the auth service
                    try:
                        # Prepare request data and headers
                        payload = {"user": username, "password": password}
                        headers = {"Content-Type": "application/json"}
                        
                        # Make the API request
                        response = requests.post(
                            config.auth_service_url,
                            json=payload,
                            headers=headers
                        )
                        
                        # Check if request was successful
                        if response.status_code == 200:
                            # Extract token from response
                            data = response.json()
                            token = data.get("access_token")
                            
                            if token:
                                # Validate the token
                                loop = asyncio.new_event_loop()
                                asyncio.set_event_loop(loop)
                                user_data = loop.run_until_complete(validate_token(token))
                                loop.close()
                                
                                if user_data:
                                    # Store token and user data in session state
                                    st.session_state["token"] = token
                                    st.session_state["user"] = user_data
                                    st.success("Login successful!")
                                    # Give time for success message to display before refreshing
                                    time.sleep(1)  
                                    st.rerun()
                                    return True
                                else:
                                    st.error("Invalid token received from authentication service")
                            else:
                                st.error("No token received from authentication service")
                        else:
                            st.error(f"Authentication failed: {response.status_code}")
                            if response.content:
                                try:
                                    error_data = response.json()
                                    st.error(f"Error: {error_data.get('detail', 'Unknown error')}")
                                except:
                                    st.error(response.text)
                    except Exception as e:
                        logger.error(f"Authentication error: {str(e)}")
                        st.error(f"Authentication error: {str(e)}")
                
                return False
        
        # Show a helpful note
        st.info("""
        If you're having trouble logging in, please contact your administrator 
        or try again with correct credentials.
        """)
    
    return False

def auth():
    """
    Check if the user is authenticated
    
    Returns:
        True if authenticated, False otherwise
    """
    # Check if authentication is disabled
    if DISABLE_AUTH:
        # Set a default user for development if not already set
        if "user" not in st.session_state:
            st.session_state["user"] = {
                "sub": "dev_user",
                "scopes": ["all"],
                "exp": int((datetime.now().timestamp() + 3600))  # 1 hour from now
            }
        # Set a dummy token if not set
        if "token" not in st.session_state:
            st.session_state["token"] = "dev_token"
        return True
        
    # Check if token exists in session state from previous authentication
    if "token" in st.session_state and st.session_state["token"]:
        # Verify the token is still valid
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        user_data = loop.run_until_complete(validate_token(st.session_state["token"]))
        loop.close()
        
        if user_data:
            # Update user data in session state
            st.session_state["user"] = user_data
            return True
        else:
            # Token is invalid or expired, remove it
            if "token" in st.session_state:
                del st.session_state["token"]
            if "user" in st.session_state:
                del st.session_state["user"]
    
    # No valid token found, show login form
    return login_form()

def api_request(method: str, url: str, **kwargs) -> requests.Response:
    """
    Make an authenticated API request using the JWT token
    
    Args:
        method: HTTP method (get, post, put, delete)
        url: API endpoint URL
        **kwargs: Additional arguments to pass to the requests function
        
    Returns:
        The response from the API
    """
    if "token" not in st.session_state or not st.session_state["token"]:
        st.error("Not authenticated")
        st.stop()
    
    # Use token from session state
    token = st.session_state["token"]
    
    # Add authorization header
    headers = kwargs.get("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    kwargs["headers"] = headers
    
    try:
        # Make the API request
        response = getattr(requests, method.lower())(url, **kwargs)
        
        # Handle 401 errors (token expired or invalid)
        if response.status_code == 401:
            # Log the error
            logger.error(f"Authentication failed (401): {url}")
            
            # Clear the token
            if "token" in st.session_state:
                del st.session_state["token"]
            if "user" in st.session_state:
                del st.session_state["user"]
                
            # Notify user
            st.error("Your session has expired. Please log in again.")
            st.rerun()
            
        return response
    except Exception as e:
        logger.error(f"API request error ({url}): {str(e)}")
        # Re-raise the exception to be handled by the caller
        raise

def run_streamlit():
    """Run the Streamlit interface"""
    # Initialize session state
    if 'query_service' not in st.session_state:
        st.session_state.query_service = None
    if 'converter' not in st.session_state:
        st.session_state.converter = None
    if 'query_history' not in st.session_state:
        st.session_state.query_history = []
    if 'setup_complete' not in st.session_state:
        st.session_state.setup_complete = False

    # Page config
    st.set_page_config(
        page_title="Talk to Your Data",
        page_icon="🗣️",
        layout="wide"
    )
    
    # Setup shutdown handler to run when Streamlit exits
    if not st.session_state.setup_complete:
        st.session_state.setup_complete = True
        # Register the cleanup function with Streamlit's on_session_end event
        try:
            # For newer Streamlit versions
            st.experimental_singleton.clear()
            
            # Register cleanup function to be run on exit
            def on_change():
                if st.session_state.converter:
                    logger.info("Streamlit session ending, cleaning up resources")
                    cleanup_resources()
            
            # Use session state to monitor when Streamlit session ends
            st.experimental_user.on_change(on_change)
        except:
            # Fallback for older Streamlit versions - use atexit
            logger.info("Using atexit for Streamlit cleanup (older Streamlit version)")
            # Already registered in global scope
            pass
    
    # Check authentication first
    if not auth():
        # If not authenticated, login_form has already been displayed by auth()
        return
    
    # Add user info and logout in sidebar
    with st.sidebar:
        st.markdown("### User")
        if "user" in st.session_state and st.session_state["user"]:
            user_data = st.session_state["user"]
            
            # Display user info
            st.markdown(f"**User:** {user_data.get('sub', 'Unknown')}")
            
            # Display debug info if auth is disabled
            if DISABLE_AUTH:
                st.warning("⚠️ Authentication is disabled")
            
            # Display scopes/permissions if available
            if "scopes" in user_data and user_data["scopes"]:
                st.markdown("**Permissions:**")
                for scope in user_data["scopes"]:
                    st.markdown(f"- {scope}")
            
            # Display token expiration if available
            if "exp" in user_data:
                exp_time = datetime.fromtimestamp(user_data["exp"])
                now = datetime.now()
                if exp_time > now:
                    time_left = exp_time - now
                    minutes_left = time_left.total_seconds() / 60
                    st.markdown(f"**Session expires in:** {int(minutes_left)} minutes")
            
            # Logout button (don't show if auth is disabled)
            if not DISABLE_AUTH and st.button("Logout"):
                # Clear token and user data from session state
                if "token" in st.session_state:
                    del st.session_state["token"]
                if "user" in st.session_state:
                    del st.session_state["user"]
                st.success("Logged out successfully!")
                st.rerun()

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
            converter = loop.run_until_complete(get_text2sql_converter())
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
                                data = step['content']
                                # Check if data is a dataframe first
                                if isinstance(step['content'], pd.DataFrame):
                                    st.dataframe(step['content'])
                                # For single_value results - handle both formats for backward compatibility
                                elif isinstance(data, dict) and 'value' in data:
                                    # If it has a result_type field, check it
                                    if 'result_type' in data:
                                        if data['result_type'] == 'single_value':
                                            st.markdown(f"## {data['value']}")
                                        elif data['result_type'] == 'information':
                                            # For informational responses, display as regular text with markdown
                                            st.markdown(data['value'])
                                    # Otherwise just show the value
                                    else:
                                        st.markdown(f"## {data['value']}")
                                # For other result_type based results
                                elif isinstance(data, dict) and 'result_type' in data:
                                    if data['result_type'] == 'multiple_rows':
                                        if 'rows' in data and data['rows'] and len(data['rows']) > 0:
                                            st.dataframe(data['rows'])
                                        else:
                                            st.info("No data returned for this query.")
                                    elif data['result_type'] == 'information':
                                        # For informational responses, display as regular text with markdown
                                        st.markdown(data['value'])
                                    else:
                                        st.json(data)
                                # Fallback - just display JSON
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
            st.rerun()
        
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
        # Always try to run Streamlit, auth() will handle showing the login form if needed
        run_streamlit()

if __name__ == "__main__":
    main()