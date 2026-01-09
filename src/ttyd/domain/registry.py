"""Domain Registry - Manages domain-specific context for different industries/dashboards"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class DomainContext:
    """Domain-specific context for analysis"""
    name: str
    description: str
    key_metrics: Dict[str, str]  # metric_name -> what it means
    business_rules: List[str]  # domain-specific analysis rules
    thresholds: Dict[str, Dict[str, float]]  # metric -> {warning, critical}
    terminology: Dict[str, str]  # abbreviation -> full meaning


class DomainRegistry:
    """Registry for domain-specific contexts"""

    _domains: Dict[str, DomainContext] = {}

    @classmethod
    def register(cls, domain_id: str, context: DomainContext):
        """Register a domain context"""
        cls._domains[domain_id.lower()] = context
        logger.info(f"Registered domain: {domain_id}")

    @classmethod
    def get(cls, domain_id: str) -> Optional[DomainContext]:
        """Get domain context by ID"""
        return cls._domains.get(domain_id.lower())

    @classmethod
    def detect_from_dashboard(cls, dashboard_name: str) -> Optional[DomainContext]:
        """Auto-detect domain from dashboard name"""
        return cls._detect_domain(dashboard_name)

    @classmethod
    def detect_from_tile(cls, tile_name: str) -> Optional[DomainContext]:
        """Auto-detect domain from tile name or product name"""
        return cls._detect_domain(tile_name)

    @classmethod
    def _detect_domain(cls, text: str) -> Optional[DomainContext]:
        """Auto-detect domain from text (dashboard name, tile name, or product name)"""
        text_lower = text.lower()

        # Aviation keywords
        if any(kw in text_lower for kw in [
            "aviation", "cargo", "flight", "airport", "airline",
            "pharma", "perishable", "rcs", "rcf", "uld", "awb",
            "passenger", "baggage", "freight"
        ]):
            return cls.get("aviation")

        # Construction keywords
        if any(kw in text_lower for kw in [
            "construction", "excavation", "building", "site",
            "pile", "foundation", "concrete"
        ]):
            return cls.get("construction")

        # Logistics keywords
        if any(kw in text_lower for kw in [
            "logistics", "shipping", "warehouse", "delivery",
            "inventory", "fulfillment", "distribution"
        ]):
            return cls.get("logistics")

        return None

    @classmethod
    def get_prompt_context(cls, domain: DomainContext) -> str:
        """Generate prompt context from domain"""
        parts = [f"### DOMAIN: {domain.name} ###", domain.description, ""]

        if domain.key_metrics:
            parts.append("**Key Metrics & Meaning:**")
            for metric, meaning in domain.key_metrics.items():
                parts.append(f"- {metric}: {meaning}")
            parts.append("")

        if domain.business_rules:
            parts.append("**Business Analysis Rules:**")
            for rule in domain.business_rules:
                parts.append(f"- {rule}")
            parts.append("")

        if domain.thresholds:
            parts.append("**Alert Thresholds:**")
            for metric, levels in domain.thresholds.items():
                warning = levels.get("warning", "N/A")
                critical = levels.get("critical", "N/A")
                parts.append(f"- {metric}: Warning at {warning}, Critical at {critical}")
            parts.append("")

        if domain.terminology:
            parts.append("**Terminology:**")
            for abbr, full in domain.terminology.items():
                parts.append(f"- {abbr} = {full}")

        return "\n".join(parts)


# Register default domains on module load
def _register_default_domains():
    """Register built-in domain contexts"""

    # Aviation/Cargo domain
    aviation = DomainContext(
        name="Aviation Cargo Operations",
        description="Air cargo handling, ground operations, and logistics at airports. Focus on throughput, compliance, and operational efficiency.",
        key_metrics={
            "RCS Compliance": "Ready for Carriage - % of cargo ready for flight on time",
            "RCF Compliance": "Ready for Collection - % of cargo ready for pickup on time",
            "Cargo Weight": "Total weight of cargo processed (kg)",
            "Passenger Weight": "Weight of passenger baggage (kg)",
            "Perishables Weight": "Temperature-sensitive cargo weight - critical for freshness",
            "Pharma Weight": "Pharmaceutical cargo - requires strict handling protocols",
            "Revenue": "Total billing from cargo handling services",
            "Total Invoices": "Number of billing transactions processed",
            "Equipment Availability": "% of ground handling equipment operational",
            "Equipment Usage Hours": "Total hours equipment was in use",
            "Headcount": "Number of ground crew staff on shift",
            "Manpower Cost": "Total labor cost for ground operations",
        },
        # business_rules=[
        #     "RCS compliance below 90% indicates cargo handling delays - investigate ground crew capacity",
        #     "RCF compliance below 85% means collection bottlenecks - check warehouse operations",
        #     "If Perishables or Pharma weight is high but compliance is low, prioritize these shipments",
        #     "Equipment availability below 80% signals maintenance issues or fleet shortage",
        #     "Compare headcount to cargo volume - understaffing causes compliance drops",
        #     "High overtime hours with low compliance = process inefficiency, not just staffing",
        #     "Revenue per kg cargo is a key efficiency metric",
        #     "Predicted vs actual headcount gap > 20% indicates forecasting issues",
        # ],
        # thresholds={
        #     "RCS Compliance": {"warning": 90, "critical": 85},
        #     "RCF Compliance": {"warning": 85, "critical": 80},
        #     "Equipment Availability": {"warning": 85, "critical": 75},
        # },
        business_rules=[],
        thresholds={},
        terminology={
            "RCS": "Ready for Carriage (outbound cargo)",
            "RCF": "Ready for Collection (inbound cargo)",
            "ULD": "Unit Load Device (cargo container)",
            "AWB": "Air Waybill (cargo tracking document)",
            "GHA": "Ground Handling Agent",
            "SLA": "Service Level Agreement",
            "TACT": "The Air Cargo Tariff",
        },
    )
    DomainRegistry.register("aviation", aviation)

    # Construction domain
    construction = DomainContext(
        name="Construction Operations",
        description="Construction site operations including excavation, equipment, and workforce management.",
        key_metrics={
            "Excavation Volume": "Cubic meters of earth moved - primary progress indicator",
            "Piles Installed": "Number of foundation piles driven",
            "Equipment Cost": "Total cost of equipment rental/operation",
            "Equipment Usage Hours": "Hours equipment was actively used",
            "Equipment Availability": "% of equipment ready for use (not under repair)",
            "Headcount": "Workers on site",
            "Manpower Cost": "Total labor cost",
            "Overtime Hours": "Extra hours worked beyond standard shift",
            "Accident Count": "Safety incidents - MUST be zero or near-zero",
        },
        # business_rules=[
        #     "Excavation volume should track with equipment hours - low ratio = inefficiency",
        #     "Equipment availability below 80% delays project timeline",
        #     "ANY accident count > 0 is a critical safety concern requiring immediate attention",
        #     "Negative values in any metric indicate data quality issues",
        #     "Compare predicted vs actual headcount to validate workforce planning",
        #     "High overtime with flat productivity = fatigue or process issues",
        #     "Equipment cost per excavation volume is key efficiency metric",
        #     "Weather affects excavation - check if low volume correlates with conditions",
        # ],
        # thresholds={
        #     "Equipment Availability": {"warning": 85, "critical": 75},
        #     "Accident Count": {"warning": 1, "critical": 3},
        #     "Overtime Hours": {"warning": 100, "critical": 200},
        # },
        business_rules=[],
        thresholds={},
        terminology={
            "CY": "Cubic Yards",
            "LF": "Linear Feet",
            "SF": "Square Feet",
            "RFI": "Request for Information",
            "NCR": "Non-Conformance Report",
        },
    )
    DomainRegistry.register("construction", construction)

    # Logistics domain
    logistics = DomainContext(
        name="Logistics Operations",
        description="Warehouse and distribution operations including inventory, shipping, and delivery management.",
        key_metrics={
            "Orders Processed": "Total orders fulfilled",
            "On-Time Delivery": "% of deliveries meeting promised date",
            "Inventory Turnover": "How quickly inventory sells/ships",
            "Pick Accuracy": "% of orders picked correctly",
            "Warehouse Utilization": "% of storage capacity in use",
            "Shipping Cost": "Total cost of outbound logistics",
            "Returns Rate": "% of orders returned",
        },
        # business_rules=[
        #     "On-time delivery below 95% impacts customer satisfaction",
        #     "Pick accuracy below 99% indicates training or system issues",
        #     "Warehouse utilization above 90% risks stockout situations",
        #     "High returns rate may indicate quality or fulfillment problems",
        #     "Compare orders processed to headcount for productivity analysis",
        # ],
        # thresholds={
        #     "On-Time Delivery": {"warning": 95, "critical": 90},
        #     "Pick Accuracy": {"warning": 99, "critical": 97},
        #     "Warehouse Utilization": {"warning": 85, "critical": 95},
        # },
        business_rules=[],
        thresholds={},
        terminology={
            "3PL": "Third-Party Logistics",
            "WMS": "Warehouse Management System",
            "SKU": "Stock Keeping Unit",
            "FIFO": "First In, First Out",
            "LTL": "Less Than Truckload",
            "FTL": "Full Truckload",
        },
    )
    DomainRegistry.register("logistics", logistics)


# Auto-register on import
_register_default_domains()
