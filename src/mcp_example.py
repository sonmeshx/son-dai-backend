"""
Example usage of the MCP Python interface
"""

import asyncio
from mcp import get_mcp
from auth import MCP_SERVICE_API_KEY

async def example_usage():
    # Get MCP instance with authentication
    mcp = get_mcp(api_key=MCP_SERVICE_API_KEY)
    
    # Example 1: Search across all entities
    search_results = await mcp.search("sales dashboard", limit=5)
    print(f"Found {len(search_results['results']['dashboards'])} dashboards")
    print(f"Found {len(search_results['results']['tiles'])} tiles")
    print(f"Found {len(search_results['results']['data_products'])} data products")
    
    # Example 2: Get all dashboards
    dashboards = await mcp.get_dashboards()
    print(f"\nTotal dashboards: {len(dashboards)}")
    
    if dashboards:
        # Example 3: Get a specific dashboard by ID
        dashboard_id = dashboards[0]["id"]
        dashboard = await mcp.get_dashboard(dashboard_id)
        print(f"\nDashboard name: {dashboard['name']}")
        print(f"Tiles in dashboard: {len(dashboard['tiles'])}")
        
        # Example 4: Generate SQL from natural language
        sql_result = await mcp.generate_sql(
            "Show me total sales by month",
            dashboard_id=dashboard_id
        )
        print(f"\nGenerated SQL: {sql_result['sql']}")
        
    # Example 5: Get all products
    products = await mcp.get_products()
    print(f"\nTotal products: {len(products)}")
    
    if products:
        # Example 6: Get a specific product
        product = await mcp.get_product(products[0]["name"])
        print(f"\nProduct: {product['name']}")
        print(f"Schema fields: {len(product['schema'])}")

if __name__ == "__main__":
    asyncio.run(example_usage()) 