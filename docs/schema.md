# Data Schema (With Data Mesh Considerations)

## 1️⃣ Organization Structure

### **Description**

An organization supports a **hierarchical org-unit structure**. Each organization has **multiple domains of responsibility** (previously called zones) with one default. Domains (or domains_zones) can belong to either the **organization** or a specific **org unit**.

### **Schema Example** (MongoDB)

```json
{
  "id": "org_123",
  "name": "Acme Corp",
  "org_units": [
    {
      "id": "unit_1",
      "name": "Finance Division",
      "parent_unit_id": null
    },
    {
      "id": "unit_2",
      "name": "IT Department",
      "parent_unit_id": "unit_1"
    }
  ],
  "default_domain_id": "domain_1"
}
```

#### **Domains Collection** (Previously Zones)

```json
{
  "id": "domain_1",
  "name": "Default Domain",
  "organization_id": "org_123",
  "org_unit_id": null
}
```

- A domain can be associated with either an **organization** (`organization_id`) or an **org unit** (`org_unit_id`).
- If `org_unit_id` is `null`, the domain is tied directly to the organization.

---

## 2️⃣ Users & Authentication

### **Description**

Authentication is managed via **Keycloak**, which handles user identities, roles, and organizational attributes for multi-tenancy.

### **Schema Example** (MongoDB)

#### **Users Collection**
```json
{
  "id": "user_001",
  "keycloak_id": "kc_123456",
  "email": "user@example.com",
  "name": "John Doe",
  "organization_id": "org_123",
  "roles": ["admin", "data_consumer"]
}
```

- Users are managed by **Keycloak**.
- **Organization ID is assigned via Keycloak attributes** to support multi-tenancy.
- Users have **roles** (e.g., `admin`, `data_consumer`, `data_provider`).

---

## 3️⃣ External Systems & Data Sources

### **Description**

A **system** (e.g., SAP, PostgreSQL) contains multiple **data sources** connected via **connectors** (code plugins providing a universal interface).

### **Schema Example** (MongoDB)

#### **Systems Collection**

```json
{
  "id": "sys_001",
  "name": "SAP ERP",
  "type": "ERP",
  "connectors": [
    {
      "id": "conn_01",
      "name": "SAP HANA Connector",
      "interface": "JDBC",
      "version": "1.2"
    }
  ]
}
```

#### **Data Sources Collection**

```json
{
  "id": "ds_001",
  "name": "Customer Data",
  "system_id": "sys_001",
  "connector_id": "conn_01"
}
```

#### **Schema Definition**

Schema is a reusable type representing structured data in **Data Products**. For each field:

| Field Name      | Field Type | Classification  | Extra Data  |
|---------------|-----------|----------------|------------|
| field_name    | string    | General        | Column name |
| field_type    | string    | Data Type      | e.g., integer, string, float |
| classification| string    | Security       | e.g., PII, Sensitive, General |
| extra_data    | object    | Metadata       | Additional schema properties |

---

## 4️⃣ Transformations

### **Description**

Transformations define how derived data products are created.

### **Supported Types**
- `drop_column` (removes specified columns)
- `rename_column` (changes column names)
- `filter` (applies conditions like `amount > 1000`)
- `join` (merges datasets based on keys)
- `aggregate` (grouping and summarizing data)
- `deduplicate` (removes duplicate rows)
- `pivot`/`unpivot` (reshapes data)
- `type_cast` (changes data type of columns)
- `extract_nested` (flattens nested fields)

### **Example**
```json
{
  "type": "join",
  "source_ids": ["dp_001", "dp_002"],
  "join_type": "inner",
  "on": [
    { "source": "dp_001", "column": "customer_id" },
    { "source": "dp_002", "column": "customer_id" }
  ]
}
```

---

## 5️⃣ Data Contracts & Governance

To align with data mesh principles, each Data Product should include a **contract** specifying guarantees (schema version, SLAs) and **access_policies** or roles that govern usage.

```json
{
  "contract": {
    "schema_version": 1,
    "expected_freshness": "daily",
    "sla": "99.9% availability",
    "change_notification": "slack://data-team"
  },
  "access_policies": [
    {
      "role": "data_consumer",
      "permissions": ["read"]
    },
    {
      "role": "data_provider",
      "permissions": ["read", "write"]
    }
  ]
}
```

---

## 6️⃣ Data Products (class name - Product)

```json
{
  "id": "dp_001",
  "name": "Raw Customer Data",
  "type": "source-aligned",
  "domain_id": "domain_1",  // previously zone_id
  "schema": [
    { "field_name": "customer_id", "field_type": "integer", "classification": "General", "extra_data": {} },
    { "field_name": "name", "field_type": "string", "classification": "PII", "extra_data": {} },
    { "field_name": "email", "field_type": "string", "classification": "PII", "extra_data": {} }
  ],
  "transformations": [],
  "version": 1,
  "owner_id": "user_002",
  "metadata": {
    "description": "Source-aligned product for customer data",
    "created_at": "2025-02-10T00:00:00Z",
    "updated_at": "2025-02-10T12:00:00Z",
    "lifecycle_stage": "production"
  },
  "tags": ["customers", "raw"],
  "contract": {
    "schema_version": 1,
    "expected_freshness": "daily",
    "sla": "99.9% availability",
    "change_notification": "slack://data-team"
  },
  "access_policies": [
    {
      "role": "data_consumer",
      "permissions": ["read"]
    },
    {
      "role": "data_provider",
      "permissions": ["read", "write"]
    }
  ]
}
```

- **domain_id** indicates which domain owns this product.
- **contract** outlines data SLAs, versioning, and how changes are communicated.
- **access_policies** define federated governance.
- **metadata.lifecycle_stage** clarifies readiness (e.g., `experimental`, `production`).

---

## 7️⃣ Applications

```json
{
  "id": "app_001",
  "name": "Sales Dashboard",
  "products": ["dp_002"],
  "transformations": [
    {
      "type": "aggregate",
      "columns": ["total_spent"],
      "aggregations": ["SUM"]
    }
  ],
  "version": 1,
  "owner_id": "user_001",
  "metadata": {
    "description": "Main sales dashboard for high-value customers",
    "created_at": "2025-02-10T00:00:00Z",
    "updated_at": "2025-02-10T09:30:00Z",
    "lifecycle_stage": "experimental"
  },
  "tags": ["sales", "dashboard"],
  "contract": {
    "schema_version": 1,
    "expected_freshness": "near-real-time",
    "sla": "99.5% availability",
    "change_notification": "slack://app-team"
  },
  "access_policies": [
    {
      "role": "data_consumer",
      "permissions": ["read"]
    },
    {
      "role": "app_owner",
      "permissions": ["read", "write"]
    }
  ]
}
```

---

## 8️⃣ Simple Data Checks

Data checks help ensure **data quality** and **validity**. These checks can be stored directly on a data product. Examples:

```json
{
  "id": "dc_001",
  "target_id": "dp_001",         // referencing a data product
  "checks": [
    {
      "rule": "not_null",
      "column": "customer_id",
      "severity": "critical",
      "description": "Customer ID is mandatory for all records"
    },
    {
      "rule": "regex",
      "column": "email",
      "pattern": "^\\w+@\\w+\\.\\w+$",
      "severity": "low",
      "description": "Email should match standard pattern"
    },
    {
      "rule": "max_value",
      "column": "order_amount",
      "value": 100000,
      "severity": "medium",
      "description": "Order amount should not exceed 100k"
    }
  ],
  "status": "pass",               // pass, fail, or unknown
  "last_checked": "2025-02-10T12:30:00Z"
}
```

### **Common Simple Checks**
- **not_null**: verifies no `null` or empty values in a column
- **regex**: ensures column values match a specific pattern (e.g., email format)
- **max_value / min_value**: enforces numeric constraints
- **enum**: restricts column values to a set (e.g., `["Active", "Inactive"]`)

**Domain Context** can also be included (e.g., “must reference existing customer in domain X”).

---

## 9️⃣ Optional Enhancements
- **Federated Catalog**: Add business context for discoverability, e.g. `business_descriptions`, `owners`, `support_channels`.
- **Data Quality Dashboards**: Summarize checks across multiple data products.

These changes reinforce **domain ownership**, **data contracts**, **federated governance**, and **clear data checks**—all crucial for a data mesh approach.
