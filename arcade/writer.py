import sys
sys.dont_write_bytecode = True
sys.path.append('../src')
sys.path.append('src')
from async_mongo_client import client, AIOEngine
from models.data import System, DataSource, SchemaField, DataType
from bson import ObjectId
import asyncio

async def apply_changes(data: dict, engine: AIOEngine):
    domain_data = data.get("domain", {})
    systems_data = domain_data.get("systems", [])

    for system_data in systems_data:
        # Create or update the system
        system = await engine.find_one(System, System.name == system_data["name"])
        if not system:
            system = System(name=system_data["name"], type=system_data["type"])
            await engine.save(system)

        for datasource_data in system_data.get("datasources", []):
            # Create or update the datasource
            datasource = await engine.find_one(DataSource, DataSource.name == datasource_data["name"])
            if not datasource:
                datasource = DataSource(
                    name=datasource_data["name"],
                    system_id=str(system.id),
                    connector_id="", 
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
                    classification=field_data.get("classification", "General")  
                )
                schema_fields.append(schema_field)

            # Update the datasource with the new schema
            datasource.data_schema = schema_fields
            await engine.save(datasource)


def apply_sync(data, engine):
    async def run():
        await apply_changes(data, engine)
    asyncio.run(run())

def __main__():
    data = {"domain": {"systems": [{"name": "SAP", "type": "ERP", "datasources": [{"name": "users", "table_name": "users", "schema": [{"name": "id", "data_type": "integer"}, {"name": "name", "data_type": "string"}, {"name": "email", "data_type": "string"}]}, {"name": "departments", "table_name": "departments", "schema": [{"name": "id", "data_type": "integer"}, {"name": "name", "data_type": "string"}]}, {"name": "user_departments", "table_name": "user_departments", "schema": [{"name": "user_id", "data_type": "integer", "foreign_key": {"table": "users", "column": "id"}}, {"name": "department_id", "data_type": "integer", "foreign_key": {"table": "departments", "column": "id"}}]}]}]}}
    engine = AIOEngine(client=client, database="test_db")
    apply_sync(data, engine)