"""MDL Generator Service - Generate MDL from Foundation data products"""
import logging
from typing import List, Optional, Dict

from src.ttyd.models.mdl import MDL, ModelMDL, ColumnMDL, RelationshipMDL, JoinType
from src.models.sql_users import AuthenticatedUser
from src.services.service_product import ProductService
from nats_models import ProductMetadata

logger = logging.getLogger(__name__)


def extract_table_name_from_full_path(full_table_name: str) -> str:
    """
    Extract the actual table name from a fully qualified table path.

    Examples:
        'iceberg.foundation."accidents_akrggh"' -> 'accidents_akrggh'
        'iceberg.foundation.accidents_akrggh' -> 'accidents_akrggh'
        'accidents_akrggh' -> 'accidents_akrggh'

    Args:
        full_table_name: The full table path from Foundation

    Returns:
        The extracted table name without catalog/schema prefix and quotes
    """
    if not full_table_name:
        return ""

    # Extract the last component (table name) from catalog.schema.table format
    parts = full_table_name.split(".")
    table_part = parts[-1] if parts else full_table_name

    # Remove surrounding quotes if present
    table_part = table_part.strip('"').strip("'")

    return table_part


class MDLGenerator:
    """Generate MDL from Foundation data products via warehouse (with NATS fallback)"""

    def __init__(self, product_service: ProductService):
        self.product_service = product_service

    async def generate_mdl(
        self, user: AuthenticatedUser, organization: str
    ) -> MDL:
        """
        Generate complete MDL from Foundation data products

        Flow:
        1. Get all data products from warehouse (with NATS fallback)
        2. Get all metadata in one batch query
        3. Transform to MDL format
        4. Infer relationships from naming patterns
        """
        logger.info(f"Generating MDL for organization: {organization}")

        # Get all data products from warehouse (falls back to NATS if not available)
        products = await self.product_service.get_products_by_organization(
            user=user, organization_id=organization
        )

        logger.info(f"Found {len(products)} data products")

        # Get all metadata in one batch query (from warehouse)
        all_metadata = await self.product_service.get_all_metadata_by_organization(
            organization_id=organization
        )
        logger.info(f"Fetched metadata for {len(all_metadata)} products in batch from warehouse")

        # If batch metadata is empty, fallback to NATS per product
        use_nats_fallback = len(all_metadata) == 0 and len(products) > 0
        if use_nats_fallback:
            logger.warning(
                f"Warehouse metadata empty, falling back to NATS for {len(products)} products"
            )

        # Build models from metadata
        models = []
        for product in products:
            try:
                metadata = all_metadata.get(product.identifier)

                # Fallback to NATS if batch metadata is empty
                if not metadata and use_nats_fallback:
                    try:
                        metadata = await self.product_service.get_product_metadata(
                            user=user,
                            organization_id=organization,
                            product_uuid=product.identifier,
                        )
                    except Exception as e:
                        logger.warning(
                            f"Failed to get metadata via NATS for {product.identifier}: {e}"
                        )

                if not metadata:
                    logger.warning(f"No metadata found for product {product.identifier}")
                    continue

                # Extract the correct table name from product (not from metadata.sanitized_name
                # which can be stale in Foundation)
                product_table_name = None
                if product.table and product.table.table_name:
                    product_table_name = extract_table_name_from_full_path(product.table.table_name)
                    metadata_sanitized = getattr(metadata, 'sanitized_name', None)
                    # Handle warehouse metadata which stores sanitized_name differently
                    if hasattr(metadata, 'metadata_data') and isinstance(metadata.metadata_data, dict):
                        metadata_sanitized = metadata.metadata_data.get('sanitized_name')
                    logger.info(
                        f"MDL: Using table name from product: {product_table_name} "
                        f"(metadata.sanitized_name: {metadata_sanitized})"
                    )

                model = self._transform_product_to_model(metadata, product_table_name)
                if model:
                    models.append(model)

            except Exception as e:
                logger.error(
                    f"Error processing product {product.identifier}: {e}",
                    exc_info=True,
                )
                continue

        # Infer relationships
        relationships = self._infer_relationships(models)

        # Build complete MDL
        mdl = MDL(
            catalog="iceberg",
            schema="foundation",
            models=models,
            relationships=relationships,
            metrics=[],
        )

        logger.info(
            f"Generated MDL with {len(models)} models and {len(relationships)} relationships"
        )

        return mdl

    def _transform_product_to_model(
        self, metadata: ProductMetadata, product_table_name: Optional[str] = None
    ) -> Optional[ModelMDL]:
        """Transform Foundation ProductMetadata to MDL Model

        Args:
            metadata: Product metadata from Foundation
            product_table_name: The actual table name extracted from product.table.table_name.
                               This takes precedence over metadata.sanitized_name which can be stale.
        """
        if not metadata.schema:
            logger.warning(f"Product {metadata.identifier} has no schema")
            return None

        # Use product_table_name if provided (authoritative), otherwise fall back to metadata
        # This fixes the issue where metadata.sanitized_name can be stale in Foundation
        table_name = product_table_name or metadata.sanitized_name or metadata.name or metadata.identifier

        # Log if there's a mismatch between product table name and metadata sanitized_name
        if product_table_name and metadata.sanitized_name and product_table_name != metadata.sanitized_name:
            logger.warning(
                f"Table name mismatch for product {metadata.identifier}: "
                f"product.table.table_name='{product_table_name}' vs "
                f"metadata.sanitized_name='{metadata.sanitized_name}'. "
                f"Using product.table.table_name as authoritative source."
            )

        # Infer primary key first
        primary_key = self._infer_primary_key(metadata.schema)

        # Transform columns
        columns = []
        for field in metadata.schema:
            field_name = field.get("name")
            column = ColumnMDL(
                name=field_name,
                type=self._map_data_type(
                    field.get("data_type", {}).get("column_type")
                ),
                is_calculated=False,
                is_primary_key=(field_name == primary_key),  # Mark if this is PK
                not_null=not field.get("optional", True),
                description=field.get("description"),
                display_name=field.get("name"),
                properties={
                    "classification": field.get("classification"),
                    "sensitivities": field.get("sensitivities"),
                    "tags": field.get("tags", []),
                },
            )
            columns.append(column)

        # Build model using the authoritative table_name
        model = ModelMDL(
            name=table_name,
            base_object=table_name,
            table_reference={
                "catalog": "foundation",
                "schema": "public",
                "table": table_name,
            },
            columns=columns,
            primary_key=self._infer_primary_key(metadata.schema),
            cached=False,
            description=metadata.description,
            display_name=metadata.name or table_name,
            data_quality_score=metadata.data_quality_score,
            identifier=metadata.identifier,
            sanitized_name=table_name,  # Use authoritative table_name
            tags=metadata.tags or [],
            owner=metadata.owner,
            urn=metadata.urn,
            properties={
                "rows": metadata.rows,
                "columns": metadata.columns,
                "last_updated": metadata.last_updated,
                "update_frequency": metadata.update_frequency,
            },
        )

        return model

    def _map_data_type(self, foundation_type: Optional[str]) -> str:
        """Map Foundation data types to SQL types"""
        if not foundation_type:
            return "VARCHAR"

        type_mapping = {
            "string": "VARCHAR",
            "long": "BIGINT",
            "integer": "INTEGER",
            "int": "INTEGER",
            "double": "DOUBLE",
            "float": "FLOAT",
            "boolean": "BOOLEAN",
            "timestamp": "TIMESTAMP",
            "date": "DATE",
            "decimal": "DECIMAL",
            "array": "ARRAY",
            "struct": "STRUCT",
            "map": "MAP",
        }

        foundation_type_lower = foundation_type.lower()
        return type_mapping.get(foundation_type_lower, foundation_type.upper())

    def _infer_primary_key(self, schema: List[Dict]) -> Optional[str]:
        """Infer primary key from schema"""
        for field in schema:
            if field.get("primary", False):
                return field.get("name")

            name = field.get("name", "").lower()
            if name in ["id", "uuid", "identifier"]:
                return field.get("name")

        return None

    def _infer_relationships(self, models: List[ModelMDL]) -> List[RelationshipMDL]:
        """Infer relationships from foreign key naming patterns"""
        relationships = []
        model_dict = {m.name: m for m in models}

        for model in models:
            for column in model.columns:
                col_name = column.name.lower()

                # Pattern: table_id or tableId
                if col_name.endswith("_id"):
                    potential_table = col_name[:-3]
                elif col_name.endswith("id") and len(col_name) > 2:
                    potential_table = col_name[:-2]
                else:
                    continue

                # Check variations
                for candidate_name in [
                    potential_table,
                    potential_table + "s",
                    potential_table[:-1] if potential_table.endswith("s") else potential_table,
                ]:
                    if candidate_name in model_dict:
                        target_model = model_dict[candidate_name]
                        pk = target_model.primary_key or "id"

                        relationship = RelationshipMDL(
                            name=f"{model.name}To{target_model.name}",
                            models=[model.name, target_model.name],
                            join_type=JoinType.MANY_TO_ONE,
                            condition=f"{model.name}.{column.name} = {target_model.name}.{pk}",
                        )
                        relationships.append(relationship)
                        break

        logger.info(f"Inferred {len(relationships)} relationships")
        return relationships
