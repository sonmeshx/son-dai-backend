import streamlit as st
import asyncio
import pandas as pd
from text2sql.text2sql import TextToSQL, initialize_converter
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize session state
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'converter' not in st.session_state:
    st.session_state.converter = None
if 'query_building_steps' not in st.session_state:
    st.session_state.query_building_steps = []
if 'total_tokens' not in st.session_state:
    st.session_state.total_tokens = 0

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

async def init_converter():
    """Initialize the TextToSQL converter if not already initialized"""
    try:
        converter = await initialize_converter()
        return converter
    except Exception as e:
        st.error(f"Failed to initialize converter: {str(e)}")
        return None

# Title and description
st.title("🗣️ Talk to Your Data")
st.markdown("""
This app allows you to query your data using natural language. Simply type your question,
and the AI will convert it into SQL and fetch the results for you.
""")

# Initialize converter
if st.session_state.converter is None:
    st.info("Initializing connection to database...")
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        st.session_state.converter = loop.run_until_complete(init_converter())
        loop.close()
        
        if st.session_state.converter is not None:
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
            # Clear previous query building steps
            st.session_state.query_building_steps = []
            
            try:
                # Generate SQL with the converter
                result = st.session_state.converter.generate_and_execute_with_retry(
                    query,
                    query_building_steps=st.session_state.query_building_steps
                )
                
                # Add SQL generation step with token usage
                tokens_used = result.get('tokens_used', 0)
                st.session_state.total_tokens += tokens_used
                
                st.session_state.query_building_steps.append({
                    'type': 'sql_generation',
                    'content': result['sql'],
                    'explanation': result['explanation'],
                    'tokens_used': tokens_used,
                    'timestamp': datetime.now()
                })
                
                # Add execution result
                if result['execution_result']['success']:
                    data = result['execution_result']
                    if data['result_type'] == 'multiple_rows':
                        df = pd.DataFrame(data['rows'])
                        st.session_state.query_building_steps.append({
                            'type': 'result',
                            'content': df,
                            'timestamp': datetime.now()
                        })
                    else:
                        st.session_state.query_building_steps.append({
                            'type': 'result',
                            'content': data,
                            'timestamp': datetime.now()
                        })
                else:
                    st.session_state.query_building_steps.append({
                        'type': 'error',
                        'content': result['execution_result']['error'],
                        'timestamp': datetime.now()
                    })
                
            except Exception as e:
                st.error(f"An error occurred: {str(e)}")
                st.session_state.query_building_steps.append({
                    'type': 'error',
                    'content': str(e),
                    'timestamp': datetime.now()
                })

    # Display query building process
    if st.session_state.query_building_steps:
        
        for step in st.session_state.query_building_steps:
            # Set expanded=True only for results
            is_expanded = step['type'] == 'result'
            with st.expander(f"{step['type'].replace('_', ' ').title()} - {step['timestamp'].strftime('%H:%M:%S')}", expanded=is_expanded):
                if step['type'] == 'distinct_values':
                    st.markdown(f"**Distinct Values for {step['table']}.{step['column']}:**")
                    st.write(', '.join(step['values']))
                
                elif step['type'] == 'sql_generation':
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
                        # Handle different result types
                        data = step['content']
                        if data['result_type'] == 'single_value':
                            st.markdown(f"## {data['value']}")
                        elif data['result_type'] == 'single_row':
                            for key, value in data['row'].items():
                                st.markdown(f"**{key}:** {value}")
                        else:
                            # Fallback to showing the raw data
                            st.json(data)
                
                elif step['type'] == 'error':
                    st.error(step['content'])

with col2:
    # Display chat history and token usage
    st.markdown("### Stats")
    
    # Calculate token cost ($1.63 per million tokens)
    token_cost = (st.session_state.total_tokens / 1_000_000) * 1.63
    
    # Display token stats with cost
    st.markdown(f"""
    **Total Tokens Used:** {st.session_state.total_tokens:,}  
    **Estimated Cost:** ${token_cost:.4f}
    """)
    
    if st.button("Clear History"):
        st.session_state.chat_history = []
        st.session_state.query_building_steps = []
        st.session_state.total_tokens = 0
        st.experimental_rerun()
    
    st.markdown("### Chat History")
    for entry in st.session_state.chat_history:
        st.markdown(f"**{entry['role'].title()}:** {entry['content']}")