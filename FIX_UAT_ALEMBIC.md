# Fix UAT Alembic Migration Issue

## What We Did

1. **Renamed all migration files** to sequential order (001-006)
2. **Updated revision IDs** inside each file to match new naming
3. **Pushed changes** to `feat/new-ttyd` branch

## What You Need to Do

### Step 1: Update the Database `alembic_version` Table

The UAT database still has old revision IDs. You need to update them to match the new names.

**Connect to UAT Postgres and run:**

```sql
-- Check current state
SELECT * FROM alembic_version;

-- Update to new revision IDs
UPDATE alembic_version SET version_num = '002_add_request_id_to_task_registry' WHERE version_num = '17428b17ed11';
UPDATE alembic_version SET version_num = '003_add_conversation_tables' WHERE version_num = '002_conversation_tables';
UPDATE alembic_version SET version_num = '004_add_performance_indexes' WHERE version_num = '003_performance_indexes';
UPDATE alembic_version SET version_num = '005_add_product_warehouse_tables' WHERE version_num = '004_add_product_warehouse_tables';
UPDATE alembic_version SET version_num = '006_add_ttyd_tables' WHERE version_num = '005_add_ttyd_tables';

-- Verify - should show only one row with the latest migration
SELECT * FROM alembic_version;
```

### Step 2: Restart UAT Deployment

After updating the database, restart the deployment to pull the new Docker image with renamed migrations:

```bash
kubectl rollout restart deployment dai-backend -n velora
```

### Step 3: Verify

Check that the backend starts successfully:

```bash
kubectl logs -n velora -l app=dai-backend --tail=50 -f
```

You should see:
```
Running database migrations...
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 006_add_ttyd_tables
Starting uvicorn server...
```

## What This Fixes

**Before:**
```
001_pinned_dashboards.py
17428b17ed11_add_request_id_to_task_registry.py  ← Out of order!
002_add_conversation_tables.py
003_add_performance_indexes.py
004_add_product_warehouse_tables.py
005_add_ttyd_tables.py
```

**After:**
```
001_add_pinned_dashboard_features.py
002_add_request_id_to_task_registry.py
003_add_conversation_tables.py
004_add_performance_indexes.py
005_add_product_warehouse_tables.py
006_add_ttyd_tables.py
```

Now file order matches execution order - no more confusion!

## Prevention

Going forward, always use sequential naming for migrations:
- Use `alembic revision --autogenerate -m "description"` to generate migrations
- Or manually name them: `XXX_description` where XXX is sequential

See [ALEMBIC_MIGRATION_GUIDE.md](ALEMBIC_MIGRATION_GUIDE.md) for best practices.
