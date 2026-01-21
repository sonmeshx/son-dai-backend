"""MDL Generator Service - Generate MDL from Foundation data products"""
import logging
from typing import List, Optional, Dict

from src.ttyd.models.mdl import MDL, ModelMDL, ColumnMDL, RelationshipMDL, JoinType
from src.models.sql_users import AuthenticatedUser
from src.services.service_product import ProductService
from nats_models import ProductMetadata

logger = logging.getLogger(__name__)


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
        2. Get metadata for each product from warehouse (with NATS fallback)
        3. Transform to MDL format
        4. Infer relationships from naming patterns
        """
        logger.info(f"Generating MDL for organization: {organization}")

        # Get all data products from warehouse (falls back to NATS if not available)
        products = await self.product_service.get_products_by_organization(
            user=user, organization_id=organization
        )

        logger.info(f"Found {len(products)} data products")

        # Get metadata and build models
        models = []
        for product in products:
            try:
                metadata = await self.product_service.get_product_metadata(
                    user=user,
                    organization_id=organization,
                    product_uuid=product.identifier,
                )

                model = self._transform_product_to_model(metadata)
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
        self, metadata: ProductMetadata
    ) -> Optional[ModelMDL]:
        """Transform Foundation ProductMetadata to MDL Model"""
        if not metadata.schema:
            logger.warning(f"Product {metadata.identifier} has no schema")
            return None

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

        # Build model
        model = ModelMDL(
            name=metadata.sanitized_name or metadata.name or metadata.identifier,
            base_object=metadata.sanitized_name,
            table_reference={
                "catalog": "foundation",
                "schema": "public",
                "table": metadata.sanitized_name,
            },
            columns=columns,
            primary_key=self._infer_primary_key(metadata.schema),
            cached=False,
            description=metadata.description,
            display_name=metadata.name or metadata.sanitized_name,
            data_quality_score=metadata.data_quality_score,
            identifier=metadata.identifier,
            sanitized_name=metadata.sanitized_name,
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
