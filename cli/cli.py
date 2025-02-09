import typer
import httpx
import json

app = typer.Typer()
organization_app = typer.Typer()
product_app = typer.Typer()

BASE_URL = "http://localhost:8000"  # Adjust the base URL as needed


# Add subcommands to the main app
app.add_typer(organization_app, name="organization")
app.add_typer(product_app, name="product")

async def fetch_openapi_schema():
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{BASE_URL}/openapi.json")
        return response.json()

def create_command(path, method, operation_id, parameters):
    async def command(**kwargs):
        url = BASE_URL + path.format(**kwargs)
        response = await getattr(httpx, method.lower())(url, json=kwargs)
        typer.echo(response.json())

    return command

async def generate_cli():
    openapi_schema = await fetch_openapi_schema()
    for path, path_item in openapi_schema["paths"].items():
        for method, operation in path_item.items():
            operation_id = operation.get("operationId")
            parameters = operation.get("parameters", [])
            command = create_command(path, method, operation_id, parameters)
            app.command(name=operation_id)(command)

if __name__ == "__main__":
    import asyncio
    asyncio.run(generate_cli())
    app()