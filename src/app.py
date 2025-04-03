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
from services.conversation_service import conversation_service
from models.user_conversations import MessageRole, FeedbackType
import uuid

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

# Auth configuration
DISABLE_AUTH = True  # Set to True to bypass authentication for development/testing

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

async def run_streamlit():
    """Initialize session state and set up the main Streamlit interface"""
    # Initialize session state variables if they don't exist
    if 'converter' not in st.session_state:
        st.session_state.converter = None
    if 'query_service' not in st.session_state:
        st.session_state.query_service = None
    if 'auth_token' not in st.session_state:
        st.session_state.auth_token = None
    if 'user_info' not in st.session_state:
        st.session_state.user_info = None
    if 'dashboards' not in st.session_state:
        st.session_state.dashboards = []
    if 'selected_dashboard_id' not in st.session_state:
        st.session_state.selected_dashboard_id = None
    if 'query_result' not in st.session_state:
        st.session_state.query_result = None
    if 'setup_complete' not in st.session_state:
        st.session_state.setup_complete = False
    if 'conversation_id' not in st.session_state:
        st.session_state.conversation_id = None
    if 'user_id' not in st.session_state:
        # Generate a unique user ID if we're in development mode without auth
        if DISABLE_AUTH:
            st.session_state.user_id = f"dev-user-{str(uuid.uuid4())[:8]}"
        else:
            st.session_state.user_id = None

    # Set up async cleanup function to run when Streamlit session ends
    if 'cleanup_done' not in st.session_state:
        st.session_state.cleanup_done = False
        
        # Register cleanup with Streamlit's session when it ends
        import atexit
        atexit.register(lambda: asyncio.run(cleanup_resources()) if not st.session_state.cleanup_done else None)
    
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
                    asyncio.run(cleanup_resources_async())
            
            # Use session state to monitor when Streamlit session ends
            st.experimental_user.on_change(on_change)
        except:
            # Fallback for older Streamlit versions - use atexit
            logger.info("Using atexit for Streamlit cleanup (older Streamlit version)")
            # Already registered in global scope
            pass
    
    # Check authentication first
    if not await auth():
        # If not authenticated, login_form has already been displayed by auth()
        return
    
    # Title and description
    st.title("🗣️ Talk to Your Data")
    
    st.markdown("""
    This app allows you to query your data using natural language. Simply select a dashboard, 
    then ask a question about your data, and the AI will convert it into SQL and fetch the results for you.
    """)
    
    # Load available dashboards if not loaded yet
    if not st.session_state.dashboards:
        with st.spinner("Loading available dashboards..."):
            try:
                # Now we can use await directly
                dashboards = await fetch_available_dashboards()
                
                if dashboards:
                    st.session_state.dashboards = dashboards
                else:
                    st.warning("No dashboards available. Using all tables.")
            except Exception as e:
                st.error(f"Error loading dashboards: {str(e)}")
                logger.error(f"Error loading dashboards: {str(e)}", exc_info=True)
    
    # Add dashboard selection in the main area before showing conversation UI
    st.subheader("📊 Select a Dashboard")
    
    if st.session_state.dashboards:
        # Extract dashboard names and IDs
        dashboard_options = ["All Tables"] + [d["name"] for d in st.session_state.dashboards]
        dashboard_ids = [None] + [d["id"] for d in st.session_state.dashboards]
        
        # Create a dashboard selector with a helpful description
        st.markdown("""
        Choose a dashboard to narrow down the tables the AI can query. 
        Each dashboard contains specific tables related to a particular business area.
        When you select a dashboard, it will automatically load and limit your conversation to only the tables in that dashboard.
        """)
        
        # Create a dashboard selector
        selected_index = 0
        if st.session_state.selected_dashboard_id:
            # Find the index of the currently selected dashboard
            if st.session_state.selected_dashboard_id in dashboard_ids:
                selected_index = dashboard_ids.index(st.session_state.selected_dashboard_id)
        
        # Get the current dashboard selection for comparing changes
        previous_dashboard_id = st.session_state.selected_dashboard_id
        
        selected_dashboard = st.selectbox(
            "Choose a dashboard to query:",
            options=dashboard_options,
            index=selected_index,
            key="dashboard_selector"
        )
        
        # Get selected dashboard id
        new_dashboard_id = None
        if selected_dashboard != "All Tables":
            selected_index = dashboard_options.index(selected_dashboard)
            new_dashboard_id = dashboard_ids[selected_index]
        
        # If dashboard selection changed, update automatically
        if new_dashboard_id != previous_dashboard_id:
            # Create a placeholder for loading message
            load_placeholder = st.empty()
            
            dashboard_name = selected_dashboard if selected_dashboard != "All Tables" else "All Tables"
            load_placeholder.info(f"Loading {'tables for '+dashboard_name if dashboard_name != 'All Tables' else 'all tables'}...")
            
            # Update session state with new dashboard ID
            st.session_state.selected_dashboard_id = new_dashboard_id
            
            # Reset converter with new dashboard_id to force reloading data
            if st.session_state.converter is not None:
                st.session_state.converter = None
                st.session_state.query_service = None
                
                # Display a spinner while reloading
                with st.spinner():
                    # Force a rerun to reload data with the new dashboard
                    st.rerun()
    else:
        st.warning("No dashboards available. The system will use all tables.")
        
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
                # Give time for success message to display before refreshing
                time.sleep(1)  
                st.rerun()
                
        # Dashboard information (just show current selection)
        if st.session_state.selected_dashboard_id:
            st.markdown("### Current Dashboard")
            dashboard_name = "Unknown"
            for d in st.session_state.dashboards:
                if d["id"] == st.session_state.selected_dashboard_id:
                    dashboard_name = d["name"]
                    break
            st.markdown(f"**Selected:** {dashboard_name}")
            
            # Add button to clear dashboard cache
            if st.button("Clear Dashboard Cache", key="clear_dashboard_cache"):
                from text2sql.dashboard_utils import clear_dashboard_cache
                clear_dashboard_cache(st.session_state.selected_dashboard_id)
                st.success(f"Cache cleared for dashboard: {dashboard_name}")
                
                # Reset the converter to force reloading from the database
                if st.session_state.converter is not None:
                    st.session_state.converter = None
                    st.session_state.query_service = None
                st.rerun()
                
        elif st.session_state.dashboards:
            st.markdown("### Current Dashboard")
            st.markdown("**Selected:** All Tables")
            
            # Add button to clear all dashboard caches
            if st.button("Clear All Dashboards Cache", key="clear_all_cache"):
                from text2sql.dashboard_utils import clear_dashboard_cache
                clear_dashboard_cache()
                st.success("All dashboard caches cleared")
                
                # Reset the converter to force reloading from the database
                if st.session_state.converter is not None:
                    st.session_state.converter = None
                    st.session_state.query_service = None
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

    # Show which dashboard is selected
    if st.session_state.converter is not None:
        st.markdown("---")
        
        if st.session_state.selected_dashboard_id:
            dashboard_name = "Unknown"
            for d in st.session_state.dashboards:
                if d["id"] == st.session_state.selected_dashboard_id:
                    dashboard_name = d["name"]
                    break
            st.markdown(f"### 🔍 Currently querying: {dashboard_name}")
            table_count = len(st.session_state.converter.products) if hasattr(st.session_state.converter, 'products') else 0
            st.markdown(f"Your conversation is limited to **{table_count} tables** from this dashboard. You can view them by expanding 'Available Tables' below.")
        else:
            st.markdown("### 🔍 Currently querying: All Tables")
            table_count = len(st.session_state.converter.products) if hasattr(st.session_state.converter, 'products') else 0
            st.markdown(f"Your conversation can include any of **{table_count} tables** from the database. You can view them by expanding 'Available Tables' below.")
        
        st.markdown("---")
        
    # Display available tables for this dashboard
    if st.session_state.converter and hasattr(st.session_state.converter, 'products'):
        with st.expander("Available Tables", expanded=False):
            if len(st.session_state.converter.products) > 0:
                # Show dashboard information if selected
                if st.session_state.selected_dashboard_id:
                    dashboard_name = "Unknown"
                    for d in st.session_state.dashboards:
                        if d["id"] == st.session_state.selected_dashboard_id:
                            dashboard_name = d["name"]
                            break
                    st.markdown(f"**Tables available in dashboard:** {dashboard_name}")
                    st.markdown("The conversation is limited to queries involving these tables only.")
                else:
                    st.markdown("**All available tables in the system**")
                    st.markdown("The conversation can query any of these tables.")
                
                # Create a table to show available tables and their schemas
                table_info = []
                for product in st.session_state.converter.products:
                    # Get column names
                    column_count = len(product.data_schema) if product.data_schema else 0
                    column_names = ", ".join([field.name for field in product.data_schema[:5]]) 
                    if column_count > 5:
                        column_names += f"... ({column_count-5} more)"
                    
                    table_info.append({
                        "Table": product.table_name,
                        "Product": product.name,
                        "Dashboard": dashboard_name if st.session_state.selected_dashboard_id else "All Tables",
                        "Columns": column_names,
                        "Column Count": column_count
                    })
                
                # Show as a dataframe with better styling
                if table_info:
                    st.dataframe(
                        table_info,
                        column_config={
                            "Table": st.column_config.TextColumn("Table Name", help="The name of the table in the database"),
                            "Product": st.column_config.TextColumn("Product", help="The product this table belongs to"),
                            "Dashboard": st.column_config.TextColumn("Dashboard", help="The dashboard this table belongs to"),
                            "Columns": st.column_config.TextColumn("Column Names", help="The column names in this table"),
                            "Column Count": st.column_config.NumberColumn("# Columns", help="The number of columns in this table")
                        },
                        use_container_width=True
                    )
                    
                    if st.session_state.selected_dashboard_id:
                        st.info(f"Your conversation is limited to queries about these {len(table_info)} tables from the '{dashboard_name}' dashboard.")
                    else:
                        st.info(f"You can ask questions about any of these {len(table_info)} tables. The AI will translate your questions into SQL queries.")
            else:
                if st.session_state.selected_dashboard_id:
                    dashboard_name = "Unknown"
                    for d in st.session_state.dashboards:
                        if d["id"] == st.session_state.selected_dashboard_id:
                            dashboard_name = d["name"]
                            break
                    st.warning(f"No tables available for the '{dashboard_name}' dashboard. Please try selecting a different dashboard.")
                else:
                    st.warning("No tables available. Please check your database connection.")

    # Initialize converter and query service with selected dashboard_id
    if st.session_state.converter is None:
        with st.spinner("Initializing connection to database..."):
            try:
                # Create a placeholder for loading information
                loading_placeholder = st.empty()
                
                # Get dashboard name if applicable
                dashboard_name = "All Tables"
                if st.session_state.selected_dashboard_id:
                    for d in st.session_state.dashboards:
                        if d["id"] == st.session_state.selected_dashboard_id:
                            dashboard_name = d["name"]
                            break
                
                if st.session_state.selected_dashboard_id:
                    loading_placeholder.info(f"Loading tables for dashboard: **{dashboard_name}**")
                else:
                    loading_placeholder.info("Loading all available tables...")
                
                # Now we can use await directly with user ID
                converter = await get_text2sql_converter(st.session_state.selected_dashboard_id, st.session_state.user_id)
                
                # Process the converter result
                if converter is not None:
                    st.session_state.converter = converter
                    st.session_state.query_service = QueryService(converter)
                    
                    # Create a new conversation for this session
                    if not st.session_state.conversation_id:
                        conversation = await conversation_service.create_conversation(
                            user_id=st.session_state.user_id,
                            dashboard_id=st.session_state.selected_dashboard_id
                        )
                        st.session_state.conversation_id = str(conversation.id)
                        await conversation_service.increment_conversation_count(
                            user_id=st.session_state.user_id,
                            date=datetime.now()
                        )
                        logger.info(f"Created new conversation: {st.session_state.conversation_id}")
                    
                    # Update loading information with count of tables
                    table_count = len(converter.products) if hasattr(converter, 'products') else 0
                    
                    if st.session_state.selected_dashboard_id:
                        loading_placeholder.success(f"Successfully connected to database. Loaded **{table_count} tables** from dashboard: **{dashboard_name}**")
                    else:
                        loading_placeholder.success(f"Successfully connected to database. Loaded **{table_count} tables**.")
                else:
                    loading_placeholder.error("Failed to initialize the database connection. Please refresh the page to try again.")
                    st.stop()
            except Exception as e:
                st.error(f"Error loading data: {str(e)}. Please refresh the page and try again.")
                logger.error(f"Error initializing converter: {str(e)}", exc_info=True)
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
                # We need to use a session state placeholder to store the result
                # since we can't await inside a form submit callback
                # Set a flag to process the query after form submission
                st.session_state.process_query = True
                st.session_state.query_to_process = query
                # Force a rerun to process the query
                st.rerun()
        
        # Display conversation history from MongoDB, not just from query service
        if st.session_state.conversation_id:
            try:
                # Load the conversation messages
                messages = await conversation_service.get_conversation_messages(st.session_state.conversation_id)
                
                # Show a conversation header
                st.markdown("### Conversation History")
                
                for message in messages:
                    # Create a message container with different styling based on role
                    if message.role == MessageRole.USER:
                        with st.chat_message("user"):
                            st.markdown(message.content)
                    elif message.role == MessageRole.ASSISTANT:
                        with st.chat_message("assistant"):
                            # Show SQL if available
                            if message.sql_generated:
                                with st.expander("Generated SQL"):
                                    st.code(message.sql_generated, language="sql")
                            
                            # Show the response content
                            st.markdown(message.content)
                            
                            # Show metrics if available
                            metrics_text = []
                            if message.tokens_used:
                                metrics_text.append(f"Tokens used: {message.tokens_used:,}")
                            if message.processing_time:
                                metrics_text.append(f"Processing time: {message.processing_time:.2f}s")
                            if message.retries:
                                metrics_text.append(f"Retries: {message.retries}")
                            
                            if metrics_text:
                                st.markdown(f"<div class='token-info'>{' | '.join(metrics_text)}</div>", unsafe_allow_html=True)
                            
                            # Add feedback buttons for assistant messages
                            col1, col2, col3 = st.columns([1, 1, 3])
                            with col1:
                                if st.button("👍", key=f"thumbs_up_{message.id}", help="This was helpful"):
                                    # Set flag to add positive feedback
                                    st.session_state.add_feedback = {
                                        "message_id": str(message.id),
                                        "feedback_type": FeedbackType.POSITIVE
                                    }
                                    st.rerun()
                            with col2:
                                if st.button("👎", key=f"thumbs_down_{message.id}", help="This could be improved"):
                                    # Set flag to add negative feedback
                                    st.session_state.add_feedback = {
                                        "message_id": str(message.id),
                                        "feedback_type": FeedbackType.NEGATIVE
                                    }
                                    st.rerun()
            except Exception as e:
                logger.error(f"Error loading conversation history: {e}", exc_info=True)
                st.error(f"Error loading conversation: {str(e)}")
        
        # Process feedback if requested
        if hasattr(st.session_state, 'add_feedback') and st.session_state.add_feedback:
            with st.spinner("Saving feedback..."):
                try:
                    # Add feedback
                    await conversation_service.add_feedback(
                        conversation_id=st.session_state.conversation_id,
                        message_id=st.session_state.add_feedback["message_id"],
                        user_id=st.session_state.user_id,
                        feedback_type=st.session_state.add_feedback["feedback_type"]
                    )
                    
                    if st.session_state.add_feedback["feedback_type"] == FeedbackType.POSITIVE:
                        st.success("Thank you for your positive feedback!")
                    else:
                        st.warning("Thank you for your feedback. We'll use it to improve.")
                        
                except Exception as e:
                    logger.error(f"Error saving feedback: {e}", exc_info=True)
                    st.error(f"Error saving feedback: {str(e)}")
                finally:
                    # Clear the flag
                    st.session_state.add_feedback = None
    
    # Process query after form submission if needed
    if hasattr(st.session_state, 'process_query') and st.session_state.process_query:
        with st.spinner("Processing query..."):
            try:
                start_time = time.time()
                # Store the user message in conversation history
                await conversation_service.add_message(
                    conversation_id=st.session_state.conversation_id,
                    user_id=st.session_state.user_id,
                    role=MessageRole.USER,
                    content=st.session_state.query_to_process
                )
                
                # Make sure query_result exists
                if 'query_result' not in st.session_state:
                    st.session_state.query_result = None
                
                # Now we can await directly
                result = await st.session_state.query_service.process_query(st.session_state.query_to_process)
                
                # Calculate processing time
                processing_time = time.time() - start_time
                
                # Store the assistant response in conversation history
                retries = result.get("retries", 0)
                await conversation_service.add_message(
                    conversation_id=st.session_state.conversation_id,
                    user_id=st.session_state.user_id,
                    role=MessageRole.ASSISTANT,
                    content=result.get("explanation", ""),
                    tokens_used=result.get("tokens_used", 0),
                    sql_generated=result.get("sql", ""),
                    execution_success=result.get("execution_result", {}).get("success", False),
                    processing_time=processing_time,
                    retries=retries
                )
                
                st.session_state.query_result = result
                logger.info(f"Query processed successfully in {processing_time:.2f}s with {retries} retries")
            except Exception as e:
                error_message = f"Error processing query: {str(e)}"
                st.error(error_message)
                logger.error(f"Error during query processing: {str(e)}", exc_info=True)
                
                # Store error message in conversation
                await conversation_service.add_message(
                    conversation_id=st.session_state.conversation_id,
                    user_id=st.session_state.user_id,
                    role=MessageRole.ASSISTANT,
                    content=error_message,
                    execution_success=False
                )
                
                # Add error to query history for UI display
                if hasattr(st.session_state, 'query_service') and st.session_state.query_service:
                    # Check if QueryService has the add_error_to_history method
                    if hasattr(st.session_state.query_service, 'add_error_to_history'):
                        st.session_state.query_service.add_error_to_history(error_message)
                    else:
                        # Fallback if method doesn't exist
                        st.session_state.query_service.query_history.append({
                            'type': 'error',
                            'content': error_message,
                            'timestamp': datetime.now()
                        })
            finally:
                # Clear the flag
                st.session_state.process_query = False
                # Force a rerun to display the results
                st.rerun()

    with col2:
        # Display stats
        st.markdown("### Stats")
        
        # Display user ID in a label
        if st.session_state.user_id:
            st.markdown(f"**User ID:** `{st.session_state.user_id}`")
        
        # Calculate token cost ($1.63 per million tokens)
        token_cost = (st.session_state.query_service.get_total_tokens() / 1_000_000) * 1.63
        
        # Display token stats with cost
        st.markdown(f"""
        **Total Tokens Used:** {st.session_state.query_service.get_total_tokens():,}  
        **Estimated Cost:** ${token_cost:.4f}
        """)
        
        try:
            # Show activity stats for this user
            user_stats = await conversation_service.get_user_stats(st.session_state.user_id, days=7)
            if user_stats:
                # Aggregate stats for display
                total_conversations = sum(s.total_conversations for s in user_stats)
                total_messages = sum(s.total_messages for s in user_stats)
                total_tokens = sum(s.total_tokens for s in user_stats)
                total_queries = sum(s.total_sql_queries for s in user_stats)
                successful_queries = sum(s.successful_queries for s in user_stats)
                success_rate = round((successful_queries / total_queries * 100) if total_queries > 0 else 0, 1)
                
                st.markdown("### User Activity (7 days)")
                stats_data = {
                    "Total Conversations": total_conversations,
                    "Total Messages": total_messages,
                    "Total SQL Queries": total_queries,
                    "Success Rate": f"{success_rate}%",
                    "Total Tokens": f"{total_tokens:,}",
                }
                
                # Display as a table for better layout
                st.table(pd.DataFrame([stats_data]).T.rename(columns={0: "Value"}))
        except Exception as e:
            logger.error(f"Error loading user stats: {e}", exc_info=True)
        
        if st.button("Clear History"):
            if st.session_state.conversation_id:
                # Mark the current conversation as inactive
                await conversation_service.mark_conversation_inactive(st.session_state.conversation_id)
                # Create a new conversation
                conversation = await conversation_service.create_conversation(
                    user_id=st.session_state.user_id,
                    dashboard_id=st.session_state.selected_dashboard_id
                )
                st.session_state.conversation_id = str(conversation.id)
                # Clear the query service history
                st.session_state.query_service.clear_history()
                st.success("Conversation cleared and archived. Started a new conversation.")
                st.rerun()
        
        # Create a new button for viewing all user conversations
        if st.button("View All Conversations"):
            st.session_state.show_all_conversations = True
            st.rerun()
        
        # Show all conversations if requested
        if hasattr(st.session_state, 'show_all_conversations') and st.session_state.show_all_conversations:
            try:
                st.markdown("### All Conversations")
                conversations = await conversation_service.get_user_conversations(st.session_state.user_id)
                
                # Convert to DataFrame for better display
                if conversations:
                    conv_data = []
                    for conv in conversations:
                        conv_data.append({
                            "id": str(conv.id),
                            "title": conv.title,
                            "created": conv.created_at.strftime("%Y-%m-%d %H:%M"),
                            "active": "Yes" if conv.is_active else "No",
                            "dashboard": conv.dashboard_id or "All Tables"
                        })
                    
                    # Display as a DataFrame
                    conv_df = pd.DataFrame(conv_data)
                    st.dataframe(conv_df, use_container_width=True)
                    
                    # Add a selectbox to switch conversations
                    selected_conv = st.selectbox(
                        "Switch to conversation:",
                        options=[c["id"] for c in conv_data],
                        format_func=lambda x: f"{next((c['title'] for c in conv_data if c['id'] == x), 'Unknown')} ({x})"
                    )
                    
                    if st.button("Switch"):
                        st.session_state.conversation_id = selected_conv
                        st.success(f"Switched to conversation: {next((c['title'] for c in conv_data if c['id'] == selected_conv), 'Unknown')}")
                        st.session_state.show_all_conversations = False
                        st.rerun()
                else:
                    st.info("No conversations found for this user.")
            except Exception as e:
                logger.error(f"Error loading conversations: {e}", exc_info=True)
                st.error(f"Error loading conversations: {str(e)}")
            
            if st.button("Close"):
                st.session_state.show_all_conversations = False
                st.rerun()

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

async def fetch_available_dashboards():
    """
    Fetch available dashboards from MongoDB
    
    Returns:
        List of dashboard objects with id and name
    """
    # Recreate the client before database operations
    await recreate_client()
    
    # Fetch all dashboards - let errors propagate to caller
    dashboards = await engine.find(Dashboard)
    
    # Convert to list of dicts with just id and name for UI display
    dashboard_list = []
    for dashboard in dashboards:
        dashboard_list.append({
            "id": str(dashboard.id),
            "name": dashboard.name
        })
    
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