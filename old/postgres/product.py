import asyncpg
from models.data import SchemaField, DataType
from uuid import UUID
from typing import List, Optional
from odmantic import Model
from pydantic import ConfigDict
from enum import Enum

#TODO: replace with API call to foundation
class ColumnType(str, Enum):
    array = "ARRAY"
    bigint = "BIGINT"
    boolean = "BOOLEAN"
    byte = "BYTE"
    char = "CHAR"
    date = "DATE"
    decimal = "DECIMAL"
    double = "DOUBLE"
    integer = "INTEGER"
    json = "JSON"
    map = "MAP"
    real = "REAL"
    smallint = "SMALLINT"
    timestamp = "TIMESTAMP"
    timestamptz = "TIMESTAMPTZ"
    uuid = "UUID"
    varbinary = "VARBINARY"
    varchar = "VARCHAR"

DATA_TYPE_MAP = {
    ColumnType.array: DataType.struct,
    ColumnType.bigint: DataType.number,
    ColumnType.boolean: DataType.boolean,
    ColumnType.byte: DataType.boolean,
    ColumnType.char: DataType.string,
    ColumnType.date: DataType.date,
    ColumnType.decimal: DataType.number,
    ColumnType.double: DataType.number,
    ColumnType.integer: DataType.number,
    ColumnType.json: DataType.struct,
    ColumnType.map: DataType.struct,
    ColumnType.real: DataType.number,
    ColumnType.smallint: DataType.number,
    ColumnType.timestamp: DataType.time,
    ColumnType.timestamptz: DataType.time,
    ColumnType.uuid: DataType.string,
    ColumnType.varbinary: DataType.bytes,
    ColumnType.varchar: DataType.string,
}    


class Product(Model):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    identifier: UUID
    account_id: int
    urn: str
    label: str
    description: Optional[str] = None
    product_type: Optional[str] = None
    entity_info_id: Optional[int] = None
    compute_id: Optional[int] = None
    sanitized_name: str
    name: Optional[str] = None
    is_system: bool
    state_code: int
    state_reason: str
    state_healthy: bool
    host_mesh_id: int
    data_schema: List[SchemaField]
    table_name: Optional[str] = None
    engine: Optional[str] = None
    metadata: Optional[dict] = None

def serialize_product(product_record, schema_fields_records) -> Product:
    # Convert the records to SchemaField models with the column_type to data_type mapping
    schema_fields = [SchemaField(
        name=record['name'],
        description=record['description'],
        primary=record['primary'],
        optional=record['optional'],
        data_type=DATA_TYPE_MAP[ColumnType(record['data_type'])],  # Map the column_type using DATA_TYPE_MAP
        meta=record['meta'],
        classification=record['classification'],
        sensitivity=record['sensitivity']
    ) for record in schema_fields_records]
    
    # Create and return the Product model
    return Product(
        identifier=product_record['identifier'],
        account_id=product_record['account_id'],
        urn=product_record['urn'],
        label=product_record['label'],
        description=product_record['description'],
        product_type=product_record['product_type'],
        entity_info_id=product_record['entity_info_id'],
        compute_id=product_record['compute_id'],
        sanitized_name=product_record['sanitized_name'],
        name=product_record['name'],
        is_system=product_record['is_system'],
        state_code=product_record['state__code'],
        state_reason=product_record['state__reason'],
        state_healthy=product_record['state__healthy'],
        host_mesh_id=product_record['host_mesh_id'],
        table_name=product_record.get('table_name'),
        engine=product_record.get('engine'),
        data_schema=schema_fields,
        metadata={},  # Initialize metadata as empty dict
    )

async def get_all_products_by_mesh_id(conn: asyncpg.Connection, mesh_id: Optional[int] = None) -> List[Product]:
    # Single optimized query to fetch products and their schema fields in one go
    if mesh_id is not None:
        # When mesh_id is provided, only fetch products with that mesh_id
        combined_query = """
        SELECT p.id, p.identifier, p.account_id, p.urn, p.label, p.description, p.product_type, 
               p.entity_info_id, p.compute_id, p.sanitized_name, p.name, p.is_system, 
               p.state__code, p.state__reason, p.state__healthy, p.host_mesh_id,
               pt.full_table_name as table_name, pt.engine,
               sf.name as field_name, sf.description as field_description, sf.type as field_type, 
               sf.primary as field_primary, sf.optional as field_optional, sf.data_type as field_data_type, 
               sf.meta as field_meta, sf.classification as field_classification, sf.sensitivity as field_sensitivity
        FROM public.product p
        LEFT JOIN public.product_table pt ON p.id = pt.product_id
        LEFT JOIN public.schema_field sf ON sf.schema_id = pt.schema_id
        WHERE p.host_mesh_id = $1 AND pt.full_table_name is not null
        ORDER BY p.id, sf.name;
        """
        records = await conn.fetch(combined_query, mesh_id)
    else:
        # When mesh_id is None, fetch all products
        combined_query = """
        SELECT p.id, p.identifier, p.account_id, p.urn, p.label, p.description, p.product_type, 
               p.entity_info_id, p.compute_id, p.sanitized_name, p.name, p.is_system, 
               p.state__code, p.state__reason, p.state__healthy, p.host_mesh_id,
               pt.full_table_name as table_name, pt.engine,
               sf.name as field_name, sf.description as field_description, sf.type as field_type, 
               sf.primary as field_primary, sf.optional as field_optional, sf.data_type as field_data_type, 
               sf.meta as field_meta, sf.classification as field_classification, sf.sensitivity as field_sensitivity
        FROM public.product p
        LEFT JOIN public.product_table pt ON p.id = pt.product_id
        LEFT JOIN public.schema_field sf ON sf.schema_id = pt.schema_id
        WHERE pt.full_table_name is not null
        ORDER BY p.id, sf.name;
        """
        records = await conn.fetch(combined_query)
    
    # Group records by product_id to handle the one-to-many relationship
    products_dict = {}
    for record in records:
        product_id = record['id']
        
        # If this is the first time we see this product, initialize it
        if product_id not in products_dict:
            products_dict[product_id] = {
                'product_record': {
                    'id': record['id'],
                    'identifier': record['identifier'],
                    'account_id': record['account_id'],
                    'urn': record['urn'],
                    'label': record['label'],
                    'description': record['description'],
                    'product_type': record['product_type'],
                    'entity_info_id': record['entity_info_id'],
                    'compute_id': record['compute_id'],
                    'sanitized_name': record['sanitized_name'],
                    'name': record['name'],
                    'is_system': record['is_system'],
                    'state__code': record['state__code'],
                    'state__reason': record['state__reason'],
                    'state__healthy': record['state__healthy'],
                    'host_mesh_id': record['host_mesh_id'],
                    'table_name': record['table_name'],
                    'engine': record['engine']
                },
                'schema_fields': []
            }
        
        # Add schema field if it exists (LEFT JOIN might return NULL fields)
        if record['field_name'] is not None:
            schema_field = {
                'name': record['field_name'],
                'description': record['field_description'],
                'type': record['field_type'],
                'primary': record['field_primary'],
                'optional': record['field_optional'],
                'data_type': record['field_data_type'],
                'meta': record['field_meta'],
                'classification': record['field_classification'],
                'sensitivity': record['field_sensitivity']
            }
            products_dict[product_id]['schema_fields'].append(schema_field)
    
    # Convert to Product instances
    products = []
    for product_data in products_dict.values():
        product = serialize_product(product_data['product_record'], product_data['schema_fields'])
        products.append(product)
    
    return products

async def get_products_for_tables(conn: asyncpg.Connection, table_names: List[str]) -> List[Product]:
    """
    Get products for a specific list of table names
    
    Args:
        conn: PostgreSQL connection
        table_names: List of table names to fetch products for
        
    Returns:
        List of Product instances with their schema fields
    """
    if not table_names:
        return []
        
    # Query to fetch products for specific tables
    products_query = """
    SELECT p.id, p.identifier, p.account_id, p.urn, p.label, p.description, p.product_type, 
           p.entity_info_id, p.compute_id, p.sanitized_name, p.name, p.is_system, 
           p.state__code, p.state__reason, p.state__healthy, p.host_mesh_id,
           pt.full_table_name as table_name, pt.engine
    FROM product p
    JOIN product_table pt ON p.id = pt.product_id
    WHERE pt.table_name = ANY($1);
    """
    
    # Execute query with array of table names
    products_records = await conn.fetch(products_query, table_names)
    
    products = []
    for product_record in products_records:
        # Query to fetch schema fields related to the product
        schema_field_query = """
        SELECT sf.name, sf.description, sf.type, sf.primary, sf.optional, sf.data_type, sf.meta, sf.classification, sf.sensitivity
        FROM public.schema_field sf
        INNER JOIN public.product_table pt ON sf.schema_id = pt.schema_id
        WHERE pt.product_id = $1;
        """
        
        # Execute the query to fetch related schema fields
        schema_fields_records = await conn.fetch(schema_field_query, product_record['id'])
        
        # Use the serialize_product function to create the Product instance
        product = serialize_product(product_record, schema_fields_records)
        products.append(product)
    
    return products

async def get_product_by_name(conn: asyncpg.Connection, product_name: str) -> Optional[Product]:
    """
    Get a single product by its name
    
    Args:
        conn: PostgreSQL connection
        product_name: Name of the product to fetch
        
    Returns:
        Product instance if found, None otherwise
    """
    # Query to fetch product by name
    products_query = """
    SELECT p.id, p.identifier, p.account_id, p.urn, p.label, p.description, p.product_type, 
           p.entity_info_id, p.compute_id, p.sanitized_name, p.name, p.is_system, 
           p.state__code, p.state__reason, p.state__healthy, p.host_mesh_id,
           pt.full_table_name as table_name, pt.engine
    FROM public.product p
    LEFT JOIN public.product_table pt ON p.id = pt.product_id
    WHERE p.name = $1 AND pt.full_table_name is not null
    LIMIT 1;
    """
    
    product_record = await conn.fetchrow(products_query, product_name)
    
    if not product_record:
        return None
    
    # Query to fetch schema fields related to the product
    schema_field_query = """
    SELECT sf.name, sf.description, sf.type, sf.primary, sf.optional, sf.data_type, sf.meta, sf.classification, sf.sensitivity
    FROM public.schema_field sf
    INNER JOIN public.product_table pt ON sf.schema_id = pt.schema_id
    WHERE pt.product_id = $1;
    """
    
    # Execute the query to fetch related schema fields
    schema_fields_records = await conn.fetch(schema_field_query, product_record['id'])
    
    # Use the serialize_product function to create the Product instance
    product = serialize_product(product_record, schema_fields_records)
    
    return product
