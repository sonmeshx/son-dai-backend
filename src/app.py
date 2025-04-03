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
from bson import ObjectId
from models.dashboard_models import Dashboard
from async_mongo_client import engine, recreate_client
from uuid import UUID
from services.postgres_service import postgres_service
from typing import Optional
from uuid import uuid4
from services.conversation_service import conversation_service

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

async def CommandLineInterface():
    """Run the CLI interface"""
    print("=====================")
    print("Talk to Your Data CLI")
    print("=====================\n")
    print("Type 'exit' to quit")
    print("Type 'reset' to start a new conversation")
    print("Type 'fix' to fix a failed SQL query")
    print("Type 'retry' to retry the last query")
    
    # Initialize converter and query service
    try:
        # Initialize the converter - now we can use await directly
        converter = await get_text2sql_converter()
        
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
                # Use await directly with the process_query method
                result = await query_service.process_query(query)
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

async def fetch_user_organizations():
    """
    Fetch organizations (accounts) the current user belongs to
    
    Returns:
        List of organization objects with id and name
    """
    # Recreate the client before database operations
    await recreate_client()
    
    organizations = []
    if (
        'authenticated' in st.session_state 
        and st.session_state.authenticated 
        and 'user_id' in st.session_state 
        and st.session_state.user_id
    ):
        try:
            # Try to parse user_id as UUID and get organization details (accounts)
            user_uuid = UUID(st.session_state.user_id)
            organizations = await postgres_service.get_organizations_for_user(user_uuid)
            logger.info(f"Found {len(organizations)} organizations (accounts) for user {st.session_state.user_id}")
        except Exception as e:
            logger.error(f"Error fetching organizations: {e}")
    
    return organizations

def render_organization_selector():
    """
    Render the organization selector in the sidebar
    
    This allows the user to select which organization's (account's) dashboards to view.
    The selection is stored in session state.
    """
    if 'organization_options' not in st.session_state:
        st.session_state.organization_options = []
    
    if 'selected_organization_id' not in st.session_state:
        st.session_state.selected_organization_id = None
    
    # Only show the selector if the user is authenticated and has organizations
    if 'authenticated' in st.session_state and st.session_state.authenticated:
        # Fetch organizations if not already in session state
        if not st.session_state.organization_options:
            with st.spinner("Loading your organizations..."):
                organizations = asyncio.run(fetch_user_organizations())
                
                # Create options list with "All Organizations" option first
                if organizations:
                    options = [{"id": None, "name": "All Organizations"}]
                    options.extend(organizations)
                    st.session_state.organization_options = options
        
        # Display the selector if there are options
        if st.session_state.organization_options:
            # Create a dictionary mapping names to IDs for the selectbox
            org_names = [org["name"] for org in st.session_state.organization_options]
            org_ids = [org["id"] for org in st.session_state.organization_options]
            name_to_id = dict(zip(org_names, org_ids))
            
            # If no organization is selected yet, default to "All Organizations"
            if st.session_state.selected_organization_id is None:
                default_index = 0
            else:
                # Find the index of the selected organization
                try:
                    default_index = org_ids.index(st.session_state.selected_organization_id)
                except ValueError:
                    default_index = 0
            
            # Create the selectbox
            selected_name = st.sidebar.selectbox(
                "Organization (Account)",
                options=org_names,
                index=default_index
            )
            
            # Update the selected organization ID in session state
            selected_id = name_to_id[selected_name]
            if selected_id != st.session_state.selected_organization_id:
                st.session_state.selected_organization_id = selected_id
                # Force refresh of dashboards when organization changes
                if 'dashboards' in st.session_state:
                    del st.session_state.dashboards

async def run_streamlit():
    """Initialize session state and set up the main Streamlit interface"""
    # Set up page configuration
    st.set_page_config(
        page_title="Text-to-SQL Converter",
        page_icon="💬",
        layout="wide"
    )

    # Initialize session state
    if 'auth_token' not in st.session_state:
        st.session_state.auth_token = None
    
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
    
    if 'user_info' not in st.session_state:
        st.session_state.user_info = None
    
    if 'user_id' not in st.session_state:
        # In development mode, generate a unique ID
        if config.is_development:
            st.session_state.user_id = str(uuid4())
    
    # Initialize the conversation ID for this session
    if 'conversation_id' not in st.session_state:
        st.session_state.conversation_id = str(uuid4())
        # Create a new conversation in the database
        new_conversation = asyncio.run(conversation_service.create_conversation(
            user_id=st.session_state.user_id,
            title="Text-to-SQL Session"
        ))
        
    # Show login/auth status in sidebar
    with st.sidebar:
        if st.session_state.authenticated:
            st.success("✅ Authenticated")
        else:
            st.warning("⚠️ Not authenticated")
            st.info("Using development mode user ID")
        
        # Show user ID in small text
        if st.session_state.user_id:
            st.write(f"User ID: {st.session_state.user_id[:8]}...")
    
    # Add organization selector to sidebar
    render_organization_selector()
    
    # Add dashboard selection in the main area before showing conversation UI
    st.subheader("📊 Select a Dashboard")
    
    try:
        # Fetch available dashboards
        dashboards = []
        with st.spinner("Loading dashboards..."):
            dashboards = await fetch_available_dashboards(st.session_state.selected_organization_id)
        
        if not dashboards:
            if 'selected_organization_id' in st.session_state and st.session_state.selected_organization_id:
                org_name = "the selected organization (account)"
                for org in st.session_state.organization_options:
                    if org["id"] == st.session_state.selected_organization_id:
                        org_name = org["name"]
                        break
                st.info(f"No dashboards available for {org_name}. Please check your permissions or create a new dashboard.")
            else:
                st.info("No dashboards available. Please check your permissions or create a new dashboard.")
        else:
            # Create dashboard selector with names and IDs
            dashboard_names = [d["name"] for d in dashboards]
            dashboard_ids = [d["id"] for d in dashboards]
            dashboard_dict = dict(zip(dashboard_names, dashboard_ids))
            
            # Default to first dashboard if nothing selected
            if 'selected_dashboard' not in st.session_state or st.session_state.selected_dashboard not in dashboard_names:
                st.session_state.selected_dashboard = dashboard_names[0] if dashboard_names else None
            
            col1, col2 = st.columns([3, 1])
            with col1:
                selected_dashboard = st.selectbox(
                    "Dashboard", 
                    options=dashboard_names,
                    key="selected_dashboard"
                )
            
            with col2:
                st.write(" ")
                st.write(" ")
                if st.button("Refresh Dashboards"):
                    # Clear dashboards from session state to force refresh
                    st.experimental_rerun()
            
            # Store the selected dashboard ID
            if selected_dashboard:
                st.session_state.selected_dashboard_id = dashboard_dict[selected_dashboard]
            else:
                st.session_state.selected_dashboard_id = None
                
            # Display dashboard metadata if selected
            if st.session_state.selected_dashboard_id:
                st.write(f"Using dashboard: **{selected_dashboard}**")
                dashboard_id = st.session_state.selected_dashboard_id
                # Additional dashboard details could be shown here if needed
                
                # Initialize the text-to-SQL converter with user ID and dashboard ID
                text2sql = Text2SQLConverter(
                    dashboard_id=dashboard_id,
                    user_id=st.session_state.user_id
                )
            else:
                st.warning("Please select a dashboard to continue.")
                
    except Exception as e:
        st.error(f"Error loading dashboards: {str(e)}")
        logger.error(f"Error loading dashboards: {str(e)}", exc_info=True)

async def cleanup_resources_async():
    """Async version of cleanup_resources when the app is shutting down"""
    global token_introspector
    
    # Clean up text2sql converter resources if any
    try:
        from text2sql.text2sql import cleanup_global_converter
        
        # Run the cleanup function directly with await
        await cleanup_global_converter()
    except Exception as e:
        logger.error(f"Error during resource cleanup: {str(e)}")
    
    # Clear any other global resources
    token_introspector = None
    
    # Log cleanup completion
    logger.info("Resources cleaned up successfully")

async def cleanup_resources():
    """Clean up resources when Streamlit session ends"""
    logger.info("Cleaning up resources...")
    
    # Clean up converter
    if st.session_state.converter is not None:
        try:
            await st.session_state.converter.cleanup()
            logger.info("Cleaned up TextToSQL converter")
        except Exception as e:
            logger.error(f"Error cleaning up converter: {e}")
    
    st.session_state.cleanup_done = True
    logger.info("All resources cleaned up")

async def auth():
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
        # Verify the token is still valid - now we can use await directly
        user_data = await validate_token(st.session_state["token"])
        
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
    return await login_form()

async def login_form():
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
                                # Validate the token - now we can use await directly
                                if 'login_token' not in st.session_state:
                                    # Store token temporarily to validate on next run
                                    st.session_state.login_token = token
                                    st.rerun()
                                
                                # This will run on the next rerun after storing the token
                                user_data = await validate_token(st.session_state.login_token)
                                
                                if user_data:
                                    # Store token and user data in session state
                                    st.session_state["token"] = st.session_state.login_token
                                    st.session_state["user"] = user_data
                                    # Clean up temporary token
                                    del st.session_state.login_token
                                    st.success("Login successful!")
                                    # Give time for success message to display before refreshing
                                    time.sleep(1)  
                                    st.rerun()
                                    return True
                                else:
                                    if 'login_token' in st.session_state:
                                        del st.session_state.login_token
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

async def fetch_available_dashboards(organization_id: Optional[str] = None):
    """
    Fetch available dashboards from MongoDB, filtered by organization_id (account_id) if provided
    
    Args:
        organization_id: Optional organization identifier (account identifier) to filter by. If None, returns
                         dashboards from all organizations the user belongs to.
    
    Returns:
        List of dashboard objects with id and name that match the user's organizations (accounts)
    """
    # Recreate the client before database operations
    await recreate_client()
    
    # Try to get organization IDs (account identifiers) from token if authenticated
    organization_ids = []
    if (
        'authenticated' in st.session_state 
        and st.session_state.authenticated 
        and 'user_id' in st.session_state 
        and st.session_state.user_id
    ):
        try:
            # Try to parse user_id as UUID and get organization details including IDs
            user_uuid = UUID(st.session_state.user_id)
            organizations = await postgres_service.get_organizations_for_user(user_uuid)
            if organizations:
                # Organization IDs are already strings from the get_organizations_for_user method
                organization_ids = [org["id"] for org in organizations]
                logger.info(f"Found {len(organization_ids)} organizations (accounts) for user {st.session_state.user_id}")
            else:
                logger.warning(f"No organizations (accounts) found for user {st.session_state.user_id}")
                return [] # Return empty list if no organizations found
        except (ValueError, TypeError) as e:
            logger.warning(f"Could not retrieve organizations for user {st.session_state.user_id}: {e}")
            return [] # Return empty list if error retrieving organizations
    else:
        logger.warning("User not authenticated, no dashboards will be returned")
        return [] # Return empty list if user not authenticated
    
    # Filter dashboards by organization_id if provided
    dashboard_list = []
    try:
        if organization_id:
            # Check if user belongs to this organization (account)
            if organization_id in organization_ids:
                # Find dashboards for specific organization (account)
                dashboards = await engine.find(Dashboard, Dashboard.organization_id == organization_id)
                logger.info(f"Found {len(dashboards)} dashboards for specified organization (account) {organization_id}")
            else:
                logger.warning(f"User {st.session_state.user_id} does not belong to organization (account) {organization_id}")
                return []
        else:
            # Create query for all user's organizations (accounts)
            query = None
            for org_id in organization_ids:
                if query is None:
                    query = (Dashboard.organization_id == org_id)
                else:
                    query = query | (Dashboard.organization_id == org_id)
                
            # Find dashboards for all user's organizations (accounts)
            dashboards = await engine.find(Dashboard, query)
            logger.info(f"Found {len(dashboards)} dashboards for user's organizations (accounts) {organization_ids}")
        
        # Convert to list of dicts with just id and name for UI display
        for dashboard in dashboards:
            dashboard_list.append({
                "id": str(dashboard.id),
                "name": dashboard.name,
                "organization_id": dashboard.organization_id
            })
        
    except Exception as e:
        logger.error(f"Error fetching dashboards: {e}")
    
    return dashboard_list

async def main():
    """Main entry point that determines which interface to use"""
    parser = argparse.ArgumentParser(description='Talk to Your Data')
    parser.add_argument('--cli', action='store_true', help='Run in CLI mode')
    args = parser.parse_args()
    
    if args.cli:
        await CommandLineInterface()
    else:
        # Always try to run Streamlit, auth() will handle showing the login form if needed
        await run_streamlit()

if __name__ == "__main__":
    asyncio.run(main())