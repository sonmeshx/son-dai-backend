import sys
sys.dont_write_bytecode = True
sys.path.append('../src')
sys.path.append('src')
from async_mongo_client import client, AIOEngine
from models.data import DataSource, SchemaField, DataType, Product, System
from models.organization import Organization, Domain
from bson import ObjectId
import asyncio
import threading

async def apply_changes(data: dict, engine: AIOEngine):
    domain_data = data.get("domain", {})
    systems_data = domain_data.get("systems", [])

    # Query the default domain for the current organization
    organization = await engine.find_one(Organization)
    if not organization:
        raise ValueError("Organization not found")
    default_domain_id = organization.default_domain_id

    for system_data in systems_data:
        # Create or update the system within the current domain
        system = await engine.find_one(System, System.name == system_data["name"])
        if not system:
            system = System(name=system_data["name"], type=system_data["type"])
            await engine.save(system)

        for datasource_data in system_data.get("datasources", []):
            # Create or update the datasource within the current domain
            datasource = await engine.find_one(DataSource, DataSource.name == datasource_data["name"])
            if not datasource:
                datasource = DataSource(
                    name=datasource_data["name"],
                    system_id=str(system.id),
                    connector_id="",  # Assuming connector_id is not provided in the LLM output
                    table_name=datasource_data["table_name"],
                    data_schema=[]
                )
                await engine.save(datasource)

            # Update schema fields
            schema_fields = []
            for field_data in datasource_data.get("schema", []):
                schema_field = SchemaField(
                    name=field_data["name"],
                    data_type=DataType(field_data["data_type"]),
                    classification=field_data.get("classification", "General")  # Default classification
                )
                schema_fields.append(schema_field)

            # Update the datasource with the new schema
            datasource.data_schema = schema_fields
            await engine.save(datasource)

            # Create a product for each datasource
            product = Product(
                name=f"{datasource.name}_product",
                type="source-aligned",
                domain_id=default_domain_id,
                data_schema=schema_fields,
                transformations=[],
                derived_from=[str(datasource.id)],
                version=1,
                owner_id="some_user",
                metadata={},
                tags=[],
                contract={},
                access_policies=[]
            )
            await engine.save(product)


def apply_sync(data, engine):
    def run():
        asyncio.run(apply_changes(data, engine))  # Runs in a fresh event loop

    thread = threading.Thread(target=run)
    thread.start()  # Start the async function in a background thread

def __main__():
    data = {"domain": {"systems": [{"name": "SAP", "type": "ERP", "datasources": [{"name": "users", "table_name": "users", "schema": [{"name": "id", "data_type": "integer"}, {"name": "name", "data_type": "string"}, {"name": "email", "data_type": "string"}]}, {"name": "departments", "table_name": "departments", "schema": [{"name": "id", "data_type": "integer"}, {"name": "name", "data_type": "string"}]}, {"name": "user_departments", "table_name": "user_departments", "schema": [{"name": "user_id", "data_type": "integer", "foreign_key": {"table": "users", "column": "id"}}, {"name": "department_id", "data_type": "integer", "foreign_key": {"table": "departments", "column": "id"}}]}]}]}}
    engine = AIOEngine(client=client, database="test_db")
    apply_sync(data, engine)