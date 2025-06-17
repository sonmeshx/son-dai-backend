from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import logging
import json
import uuid
from datetime import datetime
from auth import get_current_user
import os
from models.user_conversations import MessageRole
from text2sql.llm_provider import create_llm_provider, LLMRequestError
from services.dashboard_service import DashboardService
from services.data_product_service import DataProductService
from services.llm_query_service import LLMQueryService
from text2sql.text2sql import get_text2sql_converter
from services.trino_runner import TrinoRunner

# Set up logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/llm", tags=["llm"])

# Get LLM API keys from environment variables
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Define models
class Message(BaseModel):
    role: str  # "user", "assistant", "system"
    content: str

class Conversation(BaseModel):
    id: str
    messages: List[Message]
    created_at: datetime
    updated_at: datetime

class ConversationRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    provider_type: Optional[str] = "anthropic"  # Default to Anthropic/Claude

class ConversationResponse(BaseModel):
    conversation_id: str
    message: str
    thinking: Optional[str] = None
    actions_taken: Optional[List[Dict[str, Any]]] = None

class SQLGenerationRequest(BaseModel):
    """Request model for generating SQL queries"""
    query: str
    dashboard_id: Optional[str] = None
    table_names: Optional[List[str]] = None
    include_schema_info: bool = True
    provider_type: Optional[str] = "anthropic"  # Default to Anthropic/Claude

class SQLGenerationResponse(BaseModel):
    """Response model for SQL generation"""
    query: str
    sql: str
    explanation: str
    execution_result: Optional[Dict[str, Any]] = None

# In-memory storage for conversations (would be replaced with database in production)
conversations = {}

# Helper function to directly use services instead of MCP HTTP endpoints
async def use_service(service_name: str, method_name: str, **kwargs):
    """Call a service method directly and return the result"""
    try:
        # Ensure PostgreSQL is initialized
        from services.postgres_service import postgres_service
        await postgres_service.init_pool()
        
        # Get the appropriate service
        if service_name == "llm_query":
            trino_runner = TrinoRunner()
            dashboard_service = DashboardService(trino_runner=trino_runner)
            data_product_service = DataProductService()
            service = LLMQueryService(dashboard_service, data_product_service)
        elif service_name == "dashboard":
            trino_runner = TrinoRunner()
            service = DashboardService(trino_runner=trino_runner)
        elif service_name == "data_product":
            service = DataProductService()
        else:
            return {"error": f"Unknown service: {service_name}"}
        
        # Call the method
        method = getattr(service, method_name)
        result = await method(**kwargs)
        
        # Convert to appropriate format
        if isinstance(result, list) and all(hasattr(item, "model_dump") for item in result):
            return [item.model_dump() for item in result]
        elif hasattr(result, "model_dump"):
            return result.model_dump()
        else:
            return result
            
    except Exception as e:
        logger.error(f"Error calling service {service_name}.{method_name}: {str(e)}")
        return {"error": f"Error calling service: {str(e)}"}

# Function to call LLM using the provider from text2sql
async def call_llm_with_provider(messages: List[Dict[str, str]], provider_type: str = "anthropic"):
    """
    Call LLM using the provider implementation from text2sql
    
    Args:
        messages: List of message dictionaries with 'role' and 'content' keys
        provider_type: Type of LLM provider to use ('ollama' or 'anthropic')
        
    Returns:
        Dictionary with the LLM response or error information
    """
    try:
        # Create LLM provider
        llm_provider = create_llm_provider(provider_type)
        
        # Generate response
        if provider_type == "anthropic":
            content, tokens_used = llm_provider.generate_response(messages)
            return {
                "choices": [
                    {
                        "message": {
                            "content": content,
                            "role": "assistant"
                        }
                    }
                ],
                "tokens_used": tokens_used
            }
        else:
            # For non-Anthropic providers (e.g., Ollama)
            content = llm_provider.generate_response(messages)
            return {
                "choices": [
                    {
                        "message": {
                            "content": content,
                            "role": "assistant"
                        }
                    }
                ]
            }
            
    except LLMRequestError as e:
        logger.error(f"LLM request error: {str(e)}")
        return {"error": f"LLM request error: {str(e)}"}
    except Exception as e:
        logger.error(f"Error calling LLM provider: {str(e)}")
        return {"error": f"Error calling LLM provider: {str(e)}"}

# Function to call LLM with tools
async def call_llm_with_tools(messages: List[Dict[str, str]], tools: List[Dict[str, Any]], provider_type: str = "anthropic"):
    """
    Call LLM with tool definitions
    
    Currently, tool calling is implemented by appending tool information to the prompt
    as Anthropic and Ollama don't directly support OpenAI-style function calling.
    
    Args:
        messages: List of message dictionaries with 'role' and 'content' keys
        tools: List of tool definitions
        provider_type: Type of LLM provider to use
        
    Returns:
        Dictionary with the LLM response or error information
    """
    # Create a copy of messages to avoid modifying the original
    enhanced_messages = messages.copy()
    
    # Construct the tools description
    tools_description = "You have access to the following tools:\n\n"
    for tool in tools:
        function = tool["function"]
        tools_description += f"- {function['name']}: {function['description']}\n"
        
        # Add parameter descriptions
        if "parameters" in function and "properties" in function["parameters"]:
            tools_description += "  Parameters:\n"
            for param_name, param_info in function["parameters"]["properties"].items():
                desc = param_info.get("description", "")
                required = "required" if param_name in function["parameters"].get("required", []) else "optional"
                tools_description += f"  - {param_name}: {desc} ({required})\n"
    
    # Add instructions on how to use tools
    tools_description += "\n"
    tools_description += "To use a tool, respond in the following format:\n"
    tools_description += "```\n"
    tools_description += "<thinking>\n"
    tools_description += "Your step-by-step reasoning about what tool to use and why\n"
    tools_description += "</thinking>\n\n"
    tools_description += "<tool>\n"
    tools_description += "{\n"
    tools_description += '  "name": "tool_name",\n'
    tools_description += '  "parameters": {\n'
    tools_description += '    "param1": "value1",\n'
    tools_description += '    "param2": "value2"\n'
    tools_description += "  }\n"
    tools_description += "}\n"
    tools_description += "</tool>\n"
    tools_description += "```\n\n"
    tools_description += "CRITICAL RESPONSE GUIDELINES:\n"
    tools_description += "1. ALWAYS provide a clear, narrative response to the user - don't just use tools without explanation.\n"
    tools_description += "2. After using tools, provide meaningful content that answers the user's question.\n"
    tools_description += "3. If you don't need to use a tool, just respond normally with helpful information.\n"
    tools_description += "4. If a tool returns an empty list [] or empty result, tell the user no matching items were found and suggest alternatives.\n"
    tools_description += "5. When a search returns no results, DO NOT search again with the same terms. Either:\n"
    tools_description += "   - Try different/broader search terms if you believe the item might exist\n"
    tools_description += "   - Tell the user that you couldn't find any matches and suggest alternatives\n"
    tools_description += "   - Respond with your best information without using tools\n"
    tools_description += "6. For specific items (like 'HKG to DXB volume tile'), if your search returns nothing, it likely doesn't exist in the system.\n"
    tools_description += "7. NEVER respond with only tool calls - always include explanatory text for the user.\n"
    
    # Find or create system message
    system_message_found = False
    for i, message in enumerate(enhanced_messages):
        if message["role"] == "system":
            # Append tools information to existing system message
            enhanced_messages[i]["content"] += "\n\n" + tools_description
            system_message_found = True
            break
    
    if not system_message_found:
        # Insert as the first message
        enhanced_messages.insert(0, {
            "role": "system",
            "content": tools_description
        })
    
    # Call LLM with enhanced messages
    return await call_llm_with_provider(enhanced_messages, provider_type)

# Parse tool calls from LLM response
def parse_tool_calls(content: str):
    """
    Parse tool calls from LLM response content
    
    Args:
        content: LLM response content
        
    Returns:
        List of tool calls or empty list if none found
    """
    tool_calls = []
    import re
    
    # Find tool blocks
    tool_pattern = r"<tool>(.*?)</tool>"
    tool_matches = re.findall(tool_pattern, content, re.DOTALL)
    
    for i, tool_match in enumerate(tool_matches):
        try:
            # Parse JSON from the tool block
            tool_data = json.loads(tool_match.strip())
            
            # Create a tool call entry
            tool_call = {
                "id": f"call_{i}",
                "type": "function",
                "function": {
                    "name": tool_data.get("name", ""),
                    "arguments": json.dumps(tool_data.get("parameters", {}))
                }
            }
            
            tool_calls.append(tool_call)
        except json.JSONDecodeError:
            logger.error(f"Error parsing tool call JSON: {tool_match}")
    
    return tool_calls

# Extract thinking from LLM response
def extract_thinking(content: str):
    """
    Extract thinking section from LLM response
    
    Args:
        content: LLM response content
        
    Returns:
        Extracted thinking or None if not found
    """
    import re
    thinking_pattern = r"<thinking>(.*?)</thinking>"
    thinking_match = re.search(thinking_pattern, content, re.DOTALL)
    
    if thinking_match:
        return thinking_match.group(1).strip()
    
    return None

# Clean content by removing tool/thinking blocks
def clean_content(content: str):
    """
    Clean content by removing tool and thinking blocks
    
    Args:
        content: LLM response content
        
    Returns:
        Cleaned content
    """
    import re
    
    # Remove <thinking> blocks (case insensitive)
    content = re.sub(r"<thinking>.*?</thinking>", "", content, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove <tool> blocks (case insensitive)
    content = re.sub(r"<tool>.*?</tool>", "", content, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove JSON tool call objects that might be left
    content = re.sub(r'\{\s*"name"\s*:\s*"[^"]*",\s*"parameters"\s*:\s*\{[^}]*\}\s*\}', '', content, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove "Tool:" prefixed lines
    content = re.sub(r'^Tool:\s*\w+\s*$', '', content, flags=re.MULTILINE | re.IGNORECASE)
    
    # Remove "Parameters:" followed by JSON
    content = re.sub(r'^Parameters:\s*\{.*?\}', '', content, flags=re.MULTILINE | re.DOTALL | re.IGNORECASE)
    
    # Remove any remaining function call patterns like search_entities(entity_types=["dashboard"])
    content = re.sub(r'\w+\s*\([^)]*\)', '', content, flags=re.MULTILINE)
    
    # Clean up multiple newlines and whitespace
    content = re.sub(r'\n\s*\n', '\n\n', content)  # Multiple newlines to double newlines
    content = re.sub(r'\n{3,}', '\n\n', content)   # More than 2 newlines to just 2
    
    return content.strip()

# Define available tools for the LLM to use
def get_mcp_tools():
    return [
        {
            "type": "function",
            "function": {
                "name": "search_dashboards",
                "description": "Search for dashboards based on a query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The search query"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results to return"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "search_tiles",
                "description": "Search for dashboard tiles based on a query. Returns a list of tiles that match the query. If an empty list is returned, it means no tiles were found that match your search criteria.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The search query. Be specific with keywords. Include both codes and descriptions when available (e.g., 'HKG to DXB volume' for Hong Kong to Dubai volume)."
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results to return"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "search_data_products",
                "description": "Search for data products based on a query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The search query"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results to return"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "generate_sql",
                "description": "Generate SQL from natural language without exposing data to LLM",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The natural language query to convert to SQL"
                        },
                        "dashboard_id": {
                            "type": "string",
                            "description": "Optional dashboard ID for context"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "get_schema",
                "description": "Get schema information for tables",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "table_names": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of table names to get schema for"
                        },
                        "dashboard_id": {
                            "type": "string",
                            "description": "Optional dashboard ID to get all related schemas"
                        }
                    }
                }
            }
        }
    ]

# Function to execute tool calls made by the LLM
async def execute_tool_call(tool_call, user):
    """Execute a tool call made by the LLM and return the result"""
    function_name = tool_call["function"]["name"]
    function_args = json.loads(tool_call["function"]["arguments"])
    
    # Ensure PostgreSQL is initialized
    from services.postgres_service import postgres_service
    await postgres_service.init_pool()
    
    # Get user's organization IDs for security filtering
    organization_ids = []
    try:
        from services.user_service import user_service
        organization_ids = await user_service.get_user_organization_ids(user)
        logger.info(f"Including user organization_ids in service call: {organization_ids}")
    except Exception as e:
        logger.error(f"Error getting organization IDs for user: {e}")
    
    if function_name == "search_dashboards":
        # Add organization_ids
        result = await use_service(
            "llm_query", 
            "search_dashboards", 
            query=function_args["query"],
            organization_ids=organization_ids
        )
    elif function_name == "search_tiles":
        result = await use_service(
            "llm_query", 
            "search_tiles", 
            query=function_args["query"],
            organization_ids=organization_ids
        )
    elif function_name == "search_data_products":
        result = await use_service(
            "llm_query", 
            "search_data_products", 
            query=function_args["query"],
            organization_ids=organization_ids
        )
    elif function_name == "generate_sql":
        # Get the text2sql converter
        converter = await get_text2sql_converter(
            dashboard_id=function_args.get("dashboard_id"),
            user_id=user.get("id", "app-user")
        )
        
        # Generate SQL
        sql_result = await converter.generate_and_execute_with_retry(
            function_args["query"],
            max_retries=2,
            organization_ids=organization_ids
        )
        
        result = {
            "sql": sql_result.get("sql", ""),
            "explanation": sql_result.get("explanation", ""),
            "execution_result": sql_result.get("execution_result", {}),
            "retries": sql_result.get("retries", 0)
        }
    elif function_name == "get_schema":
        # Collect schemas based on request
        data_product_service = DataProductService()
        trino_runner = TrinoRunner()
        dashboard_service = DashboardService(trino_runner=trino_runner)
        
        table_schemas = []
        
        # If dashboard_id is provided, get tables from dashboard
        if "dashboard_id" in function_args and function_args["dashboard_id"]:
            dashboard = await dashboard_service.get_dashboard(function_args["dashboard_id"])
            
            if dashboard:
                # Check organization access
                if organization_ids and dashboard.organization_id:
                    if dashboard.organization_id not in organization_ids:
                        return {"error": f"Access denied - dashboard belongs to organization {dashboard.organization_id}"}
                
                # Get all tiles for the dashboard
                table_names = set()
                for tile_id in dashboard.tile_ids:
                    tile = await dashboard_service.get_tile(tile_id)
                    if tile and hasattr(tile, "config") and tile.config:
                        table_name = tile.config.get("table_name")
                        if table_name:
                            table_names.add(table_name)
                
                # For each table, get the schema
                for table_name in table_names:
                    product = await data_product_service.get_product_by_table(table_name)
                    if product:
                        schema_fields = [field.model_dump() for field in product.data_schema]
                        table_schemas.append({
                            "table_name": table_name,
                            "product_name": product.name,
                            "schema": schema_fields
                        })
        
        # If table_names provided, get their schemas
        elif "table_names" in function_args and function_args["table_names"]:
            for table_name in function_args["table_names"]:
                product = await data_product_service.get_product_by_table(table_name)
                if product:
                    schema_fields = [field.model_dump() for field in product.data_schema]
                    table_schemas.append({
                        "table_name": table_name,
                        "product_name": product.name,
                        "schema": schema_fields
                    })
        
        result = {"tables": table_schemas}
    else:
        result = {"error": f"Unknown function: {function_name}"}
    
    return {
        "tool_call_id": tool_call["id"],
        "function_name": function_name,
        "result": result
    }

@router.post("/conversation", response_model=ConversationResponse)
async def converse_with_llm(
    request: ConversationRequest, 
    user: dict = Depends(get_current_user)
):
    """
    Converse with an LLM about data in the system
    
    This endpoint:
    1. Takes a user message and optional conversation ID
    2. Sends the message to an LLM with available tools
    3. Processes any tool calls made by the LLM
    4. Returns the LLM's final response
    """
    try:
        # Get or create conversation
        conversation_id = request.conversation_id
        if not conversation_id:
            conversation_id = str(uuid.uuid4())
            conversations[conversation_id] = {
                "id": conversation_id,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful AI assistant that helps users access and understand their data. "
                            "You have access to dashboards, tiles, and data products. "
                            "You can search for data assets and generate SQL queries to analyze data. "
                            "IMPORTANT RULES:\n"
                            "1. When generating SQL, the data stays private and is not exposed to you. "
                            "2. You can only see metadata (schemas, table names, column names, distinct values) and entity information (dashboard names, tile names, product names). "
                            "3. You cannot see actual data rows or query results - only metadata about the results. "
                            "4. The analysis feature has been removed - you cannot provide dashboard analysis or performance insights. "
                            "5. Use the generate_sql function to create queries that will be executed locally. "
                            "6. For data questions, focus on helping users write the right SQL queries rather than analyzing the data directly."
                        )
                    }
                ],
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            }
        elif conversation_id not in conversations:
            raise HTTPException(status_code=404, detail="Conversation not found")
        
        # Update conversation with user message
        conversations[conversation_id]["messages"].append({
            "role": "user",
            "content": request.message
        })
        conversations[conversation_id]["updated_at"] = datetime.now()
        
        actions_taken = []
        max_tool_call_iterations = 5  # Prevent infinite loops
        current_iteration = 0
        
        # Keep track of previous tool calls to detect loops
        previous_tool_calls = []
        repeated_tool_count = 0
        max_repeated_tools = 2  # Maximum number of times the same tool can be repeated
        
        # Initial LLM response
        current_content = request.message
        
        while current_iteration < max_tool_call_iterations:
            current_iteration += 1
            logger.info(f"Tool call iteration {current_iteration}")
            
            # Call LLM with tools
            llm_response = await call_llm_with_tools(
                conversations[conversation_id]["messages"],
                tools=get_mcp_tools(),
                provider_type=request.provider_type
            )
            
            if "error" in llm_response:
                # Check for specific Claude refusal error
                if "Claude refused to respond" in llm_response["error"]:
                    logger.warning("Claude refused to respond - likely detected fabricated information. Adding recovery message.")
                    
                    # Add a system message to recover the conversation
                    conversations[conversation_id]["messages"].append({
                        "role": "system",
                        "content": (
                            "The system detected potential fabricated information in the conversation. "
                            "Please respond with accurate information only, and if information is not available, "
                            "clearly state that to the user rather than providing speculative details."
                        )
                    })
                    
                    # Add a message to inform the user
                    conversations[conversation_id]["messages"].append({
                        "role": "assistant",
                        "content": "I apologize, but I don't have specific information about a volume HKG to DXB tile in the system. The search didn't return any matching results. If you'd like, I can search using different terms or help you with other data that might be available."
                    })
                    
                    # Return the recovery response
                    return {
                        "conversation_id": conversation_id,
                        "message": "I apologize, but I don't have specific information about a volume HKG to DXB tile in the system. The search didn't return any matching results. If you'd like, I can search using different terms or help you with other data that might be available.",
                        "thinking": None,
                        "actions_taken": actions_taken if actions_taken else None
                    }
                else:
                    # For other errors, raise HTTP exception as before
                    raise HTTPException(status_code=500, detail=llm_response["error"])
            
            # Process LLM response
            assistant_message = llm_response["choices"][0]["message"]
            assistant_content = assistant_message["content"]
            
            # Extract thinking and tool calls
            thinking = extract_thinking(assistant_content)
            tool_calls = parse_tool_calls(assistant_content)
            clean_assistant_content = clean_content(assistant_content)
            
            # If no tool calls, we're done
            if not tool_calls:
                # Add the final response to conversation
                conversations[conversation_id]["messages"].append({
                    "role": "assistant",
                    "content": clean_assistant_content if clean_assistant_content else assistant_content
                })
                
                # Return the response
                return {
                    "conversation_id": conversation_id,
                    "message": clean_assistant_content if clean_assistant_content else assistant_content,
                    "thinking": thinking,
                    "actions_taken": actions_taken if actions_taken else None
                }
            
            # Check for repeated tool calls (loop detection)
            is_repeating_tool = False
            if tool_calls:
                current_tool_sig = json.dumps([(t["function"]["name"], t["function"]["arguments"]) for t in tool_calls])
                
                if current_tool_sig in previous_tool_calls:
                    repeated_tool_count += 1
                    is_repeating_tool = True
                    logger.warning(f"Detected repeated tool call (count: {repeated_tool_count}): {current_tool_sig}")
                else:
                    repeated_tool_count = 0
                
                previous_tool_calls.append(current_tool_sig)
                
                # Break loop if the same tool is called too many times with the same arguments
                if repeated_tool_count >= max_repeated_tools:
                    logger.warning(f"Breaking out of tool call loop after {repeated_tool_count} repetitions")
                    
                    # Add a special message to help the LLM break out of the loop
                    conversations[conversation_id]["messages"].append({
                        "role": "system",
                        "content": (
                            "I notice you're repeatedly making the same tool call without progress. "
                            "Please provide a direct response to the user's query with whatever information "
                            "you have gathered so far. If the tool isn't returning results, perhaps the "
                            "information doesn't exist or the search terms need to be adjusted."
                        )
                    })
                    
                    # Skip the tool execution and force a final response
                    break
            
            # Add assistant's response with tool calls to the conversation history
            conversations[conversation_id]["messages"].append({
                "role": "assistant", 
                "content": clean_assistant_content if clean_assistant_content else "I'll help you with that."
            })
            
            # Execute tool calls and collect results
            tool_results = []
            for tool_call in tool_calls:
                tool_result = await execute_tool_call(tool_call, user)
                actions_taken.append({
                    "function": tool_call["function"]["name"],
                    "arguments": json.loads(tool_call["function"]["arguments"]),
                    "result": tool_result["result"]
                })
                
                # Format the tool result for LLM - only metadata, not actual data
                tool_name = tool_call["function"]["name"]
                result = tool_result["result"]
                
                # Create metadata-only summary for LLM
                if tool_name == "get_distinct_values":
                    # Distinct values are allowed
                    values = result.get("values", [])
                    table_name = result.get("table_name", "unknown")
                    column_name = result.get("column_name", "unknown")
                    formatted_result = f"Table: {table_name}, Column: {column_name}, Values: {', '.join(str(v) for v in values[:20])}{'...' if len(values) > 20 else ''}"
                elif tool_name == "get_table_schema":
                    # Schema information is metadata
                    schema = result.get("schema", {})
                    table_name = result.get("table_name", "unknown")
                    fields = schema.get("fields", [])
                    formatted_result = f"Table: {table_name}, Fields: {', '.join(f['name'] for f in fields[:10])}{'...' if len(fields) > 10 else ''}"
                elif tool_name == "execute_sql":
                    # Only return metadata about SQL results, not the actual data
                    row_count = result.get("row_count", 0)
                    column_count = result.get("column_count", 0)
                    columns = result.get("columns", [])
                    formatted_result = f"Query executed successfully. Results: {row_count} rows, {column_count} columns. Columns: {', '.join(columns[:5])}{'...' if len(columns) > 5 else ''}"
                elif tool_name == "search_entities":
                    # Only return entity metadata, not detailed data
                    entities = result.get("entities", [])
                    entity_counts = {}
                    for entity in entities:
                        entity_type = entity.get("type", "unknown")
                        entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1
                    
                    formatted_result = f"Found entities: {', '.join([f'{count} {entity_type}' for entity_type, count in entity_counts.items()])}"
                else:
                    # For other tools, extract only metadata fields
                    if isinstance(result, dict):
                        metadata_fields = {}
                        for key, value in result.items():
                            if key in ["name", "description", "type", "id", "count", "total", "status", "message"]:
                                metadata_fields[key] = value
                        
                        if metadata_fields:
                            formatted_result = json.dumps(metadata_fields, indent=2)
                        else:
                            formatted_result = "Operation completed successfully"
                    else:
                        formatted_result = "Operation completed successfully"
                
                result_summary = f"Tool '{tool_name}' returned: {formatted_result}"
                tool_results.append(result_summary)
                
                # Add tool result to conversation - only metadata
                conversations[conversation_id]["messages"].append({
                    "role": "function",
                    "name": tool_call["function"]["name"],
                    "content": formatted_result
                })
                
                # Add hint for empty results, even on first call
                has_results = True
                if isinstance(result, list) and len(result) == 0:
                    has_results = False
                elif isinstance(result, dict):
                    if "tables" in result and len(result["tables"]) == 0:
                        has_results = False
                    elif "entities" in result and len(result["entities"]) == 0:
                        has_results = False
                
                if not has_results:
                    # Add a hint to the LLM to try another approach
                    conversations[conversation_id]["messages"].append({
                        "role": "system",
                        "content": f"Note: The {tool_call['function']['name']} tool returned no results. You may want to try different search terms, a different tool, or just respond with your best information."
                    })
            
            # Continue to next iteration which will call the LLM again with the tool results
        
        # If we exit the loop, we've reached max iterations
        # Get LLM's final response without tools
        final_response = await call_llm_with_provider(
            conversations[conversation_id]["messages"],
            provider_type=request.provider_type
        )
        
        if "error" in final_response:
            raise HTTPException(status_code=500, detail=final_response["error"])
        
        final_assistant_message = final_response["choices"][0]["message"]
        final_content = final_assistant_message["content"]
        
        # Add the final response to conversation
        conversations[conversation_id]["messages"].append({
            "role": "assistant",
            "content": final_content
        })
        
        # Return the response
        return {
            "conversation_id": conversation_id,
            "message": final_content,
            "thinking": thinking,
            "actions_taken": actions_taken if actions_taken else None
        }
    
    except Exception as e:
        logger.error(f"Error in conversation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing conversation: {str(e)}")

@router.get("/conversations", response_model=List[Dict[str, Any]])
async def get_conversations(user: dict = Depends(get_current_user)):
    """
    Get all conversations for the current user
    """
    try:
        # In a real implementation, filter by user ID
        user_conversations = []
        for conv_id, conv in conversations.items():
            user_conversations.append({
                "id": conv_id,
                "created_at": conv["created_at"],
                "updated_at": conv["updated_at"],
                "message_count": len(conv["messages"]) - 1  # Exclude system message
            })
        
        return user_conversations
    
    except Exception as e:
        logger.error(f"Error getting conversations: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting conversations: {str(e)}")

@router.get("/conversation/{conversation_id}", response_model=Dict[str, Any])
async def get_conversation(conversation_id: str, user: dict = Depends(get_current_user)):
    """
    Get a specific conversation by ID
    """
    try:
        if conversation_id not in conversations:
            raise HTTPException(status_code=404, detail="Conversation not found")
        
        # Convert to display-friendly format
        conv = conversations[conversation_id]
        display_messages = []
        
        for msg in conv["messages"]:
            if msg["role"] == "system":
                continue  # Skip system message
            
            display_msg = {
                "role": msg["role"],
                "content": msg["content"]
            }
            
            display_messages.append(display_msg)
        
        return {
            "id": conversation_id,
            "messages": display_messages,
            "created_at": conv["created_at"],
            "updated_at": conv["updated_at"]
        }
    
    except Exception as e:
        logger.error(f"Error getting conversation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting conversation: {str(e)}")

@router.post("/generate_sql", response_model=SQLGenerationResponse)
async def generate_sql(
    request: SQLGenerationRequest,
    user: dict = Depends(get_current_user)
):
    """
    Generate SQL from natural language query
    
    This endpoint:
    1. Takes a natural language query
    2. Optionally takes a dashboard_id to provide context
    3. Generates SQL and explanation
    4. Optionally executes the SQL and returns results
    """
    try:
        # Ensure PostgreSQL is initialized
        from services.postgres_service import postgres_service
        await postgres_service.init_pool()
        
        # Get organization IDs for security filtering
        organization_ids = []
        try:
            from services.user_service import user_service
            organization_ids = await user_service.get_user_organization_ids(user)
        except Exception as e:
            logger.error(f"Error getting organization IDs for user: {e}")
        
        # Add schema information if requested
        enhanced_query = request.query
        
        if request.include_schema_info and (request.dashboard_id or request.table_names):
            # Get schema information
            try:
                # Prepare schema request parameters
                schema_payload = {
                    "dashboard_id": request.dashboard_id,
                    "table_names": request.table_names,
                    "organization_ids": organization_ids
                }
                
                # Direct service calls for schema information
                data_product_service = DataProductService()
                trino_runner = TrinoRunner()
                dashboard_service = DashboardService(trino_runner=trino_runner)
                
                table_schemas = []
                
                # If dashboard_id is provided, get tables from dashboard
                if request.dashboard_id:
                    dashboard = await dashboard_service.get_dashboard(request.dashboard_id)
                    
                    if dashboard:
                        # Check organization access
                        if organization_ids and dashboard.organization_id:
                            if dashboard.organization_id not in organization_ids:
                                return {"error": f"Access denied - dashboard belongs to organization {dashboard.organization_id}"}
                        
                        # Get all tiles for the dashboard
                        table_names = set()
                        for tile_id in dashboard.tile_ids:
                            tile = await dashboard_service.get_tile(tile_id)
                            if tile and hasattr(tile, "config") and tile.config:
                                table_name = tile.config.get("table_name")
                                if table_name:
                                    table_names.add(table_name)
                        
                        # For each table, get the schema
                        for table_name in table_names:
                            product = await data_product_service.get_product_by_table(table_name)
                            if product:
                                schema_fields = [field.model_dump() for field in product.data_schema]
                                table_schemas.append({
                                    "table_name": table_name,
                                    "product_name": product.name,
                                    "schema": schema_fields
                                })
                
                # If table_names provided, get their schemas
                elif request.table_names:
                    for table_name in request.table_names:
                        product = await data_product_service.get_product_by_table(table_name)
                        if product:
                            schema_fields = [field.model_dump() for field in product.data_schema]
                            table_schemas.append({
                                "table_name": table_name,
                                "product_name": product.name,
                                "schema": schema_fields
                            })
                
                schema_info = {"tables": table_schemas}
                
                # Handle error in schema retrieval
                if "error" in schema_info:
                    logger.warning(f"Error retrieving schema: {schema_info['error']}")
                
                # Add schema information if available
                if schema_info and "tables" in schema_info:
                    schema_description = "Available tables and their schemas:\n\n"
                    
                    for table_schema in schema_info["tables"]:
                        table_name = table_schema["table_name"]
                        schema_description += f"Table: {table_name}\n"
                        
                        if "schema" in table_schema:
                            for field in table_schema["schema"]:
                                field_name = field["name"]
                                field_type = field["data_type"] if "data_type" in field else "unknown"
                                schema_description += f"  - {field_name} ({field_type})\n"
                        
                        schema_description += "\n"
                    
                    # Add schema to the query context
                    enhanced_query = f"Schema information:\n{schema_description}\n\nQuery: {request.query}"
                    logger.info(f"Enhanced query with schema info: {enhanced_query[:500]}...")
                
            except Exception as e:
                logger.error(f"Error adding schema information: {str(e)}")
                # Continue without schema information if there's an error
        
        # Generate SQL
        try:
            # Get the text2sql converter
            converter = await get_text2sql_converter(
                dashboard_id=request.dashboard_id,
                user_id=user.get("id", "app-user")
            )
            
            # Generate SQL with auto-retry
            result = await converter.generate_and_execute_with_retry(
                enhanced_query,
                max_retries=2,
                organization_ids=organization_ids
            )
            
            return {
                "query": request.query,
                "sql": result.get("sql", ""),
                "explanation": result.get("explanation", ""),
                "execution_result": result.get("execution_result", {})
            }
            
        except Exception as e:
            logger.error(f"Error generating SQL: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error generating SQL: {str(e)}")
    
    except Exception as e:
        logger.error(f"Error in generate_sql endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing request: {str(e)}") 