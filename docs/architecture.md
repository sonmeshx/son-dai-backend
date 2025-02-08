# Architecture Overview

## **1️⃣ System Components**

### **Description**
The architecture consists of multiple components responsible for **data ingestion, transformation, storage, querying, and application integration**. The system is designed with a **data mesh approach**, allowing independent data product ownership.

### **Key Components:**
1. **Organization & Zones** - Defines ownership and access boundaries.
2. **External Systems & Connectors** - Integrates with external data sources.
3. **Data Sources & Data Objects** - Structured storage of raw data tables.
4. **Data Products & Transformations** - Enables derived datasets.
5. **Applications & Query Engine** - Provides data access through APIs and dashboards.

---

## **2️⃣ High-Level Architecture Diagram**

```
+--------------------+
|  Organization &   |
|  Zones of Resp.   |
+--------------------+
         |
         v
+--------------------+
|   External Systems |
|  (SAP, PostgreSQL) |
+--------------------+
         |
         v
+--------------------+
|   Connectors      |
| (JDBC, REST, etc.)|
+--------------------+
         |
         v
+--------------------+
|   Data Sources    |
| (Multiple Tables) |
+--------------------+
         |
         v
+--------------------+
|   Data Objects    |
|   (Tables)        |
+--------------------+
         |
         v
+--------------------+
| Source-Aligned DP |
| Derived DP        |
| (Transformations) |
+--------------------+
         |
         v
+--------------------+
|   Applications    |
|  (Dashboards)     |
+--------------------+
```

---

## **3️⃣ Component Details**

### **Organizations & Zones**
- Organizations have hierarchical **org-units**.
- Each organization has **zones of responsibility** for access control.

### **External Systems & Connectors**
- Systems (SAP, databases) expose **data sources**.
- **Connectors** abstract connection details.

### **Data Sources & Objects**
- A **data source** contains multiple **data objects** (tables).
- Data objects **define a schema**.

### **Data Products & Transformations**
- Data products exist in **two forms**:
  - **Source-Aligned** (1:1 mapping to Data Objects)
  - **Derived** (transformed from existing Data Products)
- Transformations include **column drops, filtering, joins**.

### **Applications & Query Engine**
- Applications (Dashboards, BI tools) consume Data Products.
- **Trino** is used as a SQL-based query engine.

---

## **4️⃣ Data Flow**
1. External data **enters through connectors**.
2. Data is **stored as Data Objects** in Data Sources.
3. Data Objects **become Source-Aligned Data Products**.
4. Data Products **can be transformed** into new datasets.
5. Applications **query and visualize data**.

---

## **5️⃣ Technology Stack**

| Component              | Technology Choices         |
|------------------------|---------------------------|
| Backend API           | FastAPI / Django Ninja    |
| Database Layer        | MongoDB (NoSQL)           |
| Object Storage        | MinIO / S3                |
| Data Querying        | Trino (SQL Engine)        |
| Event Processing      | Kafka / Redis Streams     |
| Infrastructure        | Kubernetes / Docker       |
| API Gateway          | Traefik / Nginx           |
| Authentication       | Keycloak / OIDC           |

---

## **6️⃣ Next Steps**
- [ ] Validate architectural decisions.
- [ ] Define API contracts for data interaction.
- [ ] Implement prototype with rapid iteration.

---

Let me know if this matches your vision! 🚀

