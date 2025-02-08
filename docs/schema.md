# Data Schema

## 1️⃣ Organization Structure

### **Description**

An organization supports a **hierarchical org-unit structure**. Each organization has **multiple zones of responsibility**, with one default zone.

### **Schema Example** (MongoDB)

```json
{
  "_id": "org_123",
  "name": "Acme Corp",
  "org_units": [
    {
      "_id": "unit_1",
      "name": "Finance Division",
      "parent_unit_id": null
    },
    {
      "_id": "unit_2",
      "name": "IT Department",
      "parent_unit_id": "unit_1"
    }
  ],
  "zones": [
    {
      "_id": "zone_1",
      "name": "Default Zone"
    },
    {
      "_id": "zone_2",
      "name": "Advanced Analytics"
    }
  ]
}
```

---

## 2️⃣ Users & Authentication

### **Description**

Authentication is managed via **Keycloak**, which handles user identities, roles, and organizational attributes for multi-tenancy.

### **Schema Example** (MongoDB)

#### **Users Collection**
```json
{
  "_id": "user_001",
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
  "_id": "sys_001",
  "name": "SAP ERP",
  "type": "ERP",
  "connectors": [
    {
      "_id": "conn_01",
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
  "_id": "ds_001",
  "name": "Customer Data",
  "system_id": "sys_001",
  "connector_id": "conn_01"
}
```

#### **Data Objects Collection**

```json
{
  "_id": "do_101",
  "name": "Customers Table",
  "data_source_id": "ds_001",
  "schema": {
    "customer_id": "integer",
    "name": "string",
    "email": "string"
  }
}
```

---

## 4️⃣ Data Products

### **Description**

Each **data object** has a **1:1 relationship** with a **source-aligned data product**. Derived **data products** are created via transformations (e.g., column drops, filters, joins).

### **Schema Example**

```json
{
  "_id": "dp_001",
  "name": "Raw Customer Data",
  "type": "source-aligned",
  "zone_id": "zone_1",
  "data_object_id": "do_101",
  "schema": {
    "customer_id": "integer",
    "name": "string",
    "email": "string"
  },
  "transformations": []
}
```

```json
{
  "_id": "dp_002",
  "name": "High-Value Customers",
  "type": "derived",
  "zone_id": "zone_2",
  "derived_from": ["dp_001"],
  "schema": {
    "customer_id": "integer",
    "name": "string",
    "email": "string",
    "total_spent": "float"
  },
  "transformations": [
    {
      "type": "filter",
      "condition": "total_spent > 1000"
    }
  ]
}
```

---

## 5️⃣ Applications

### **Description**

A **data product** is bound to an **application** (e.g., dashboards, reports).

### **Schema Example**

```json
{
  "_id": "app_001",
  "name": "Sales Dashboard",
  "products": ["dp_002"]
}
```

---

## **Next Steps**

-

Let me know if any changes are needed! 🚀

