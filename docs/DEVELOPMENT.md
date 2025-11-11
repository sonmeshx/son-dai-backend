# Development Guide

## Local Testing Setup

### Prerequisites

1. **Database Access**: Ensure you can connect to the UAT database
2. **Auth0 Token**: Get a valid bearer token from the UAT environment

### Testing Warehouse Sync Locally

Before pushing any warehouse sync changes, **always test locally first**:

```bash
# 1. Set your Auth0 token (get it from browser DevTools)
export AUTH0_TOKEN="your_bearer_token_here"

# 2. Run the local test script
python scripts/test_warehouse_sync_local.py

# 3. Check for errors and verify output
```

### Pre-Push Checklist

Before pushing code or tagging a release, verify:

#### For Warehouse Sync Changes

- [ ] **Tested locally** with `scripts/test_warehouse_sync_local.py`
- [ ] **Check datetime serialization** - Any JSON fields storing Python objects?
- [ ] **Review all upsert methods** - product, metadata, quality score all updated?
- [ ] **Verify error handling** - Are exceptions logged and sync logs updated?
- [ ] **Check session management** - Using flush() in services, commit() in tasks?

#### For Database Changes

- [ ] **Alembic migration created** with proper revision ID format
- [ ] **Migration tested locally** with `uv run alembic upgrade head`
- [ ] **Down migration works** with `uv run alembic downgrade -1`
- [ ] **No hardcoded values** - Use environment variables

#### For API Changes

- [ ] **Endpoints tested** with curl or Postman
- [ ] **Authentication checked** - All protected endpoints have auth?
- [ ] **Error responses** - HTTPExceptions have proper status codes?
- [ ] **Background tasks** - Do they complete after response?

### Running Local Server

```bash
# Start local development server
make dev

# Or directly
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### Common Testing Scenarios

#### Test Warehouse Sync

```bash
# Test with demo org
export AUTH0_TOKEN="..."
python scripts/test_warehouse_sync_local.py --organization-id demo

# Expected output:
# - No datetime serialization errors
# - Products synced successfully
# - Metadata synced for products with UUIDs
# - Sync log created with stats
```

#### Test API Endpoint

```bash
# Trigger sync via API
curl -X POST "http://localhost:8000/api/v1/admin/warehouse/sync" \
  -H "Authorization: Bearer $AUTH0_TOKEN" \
  -H "Content-Type: application/json"

# Check sync history
curl -X GET "http://localhost:8000/api/v1/admin/warehouse/sync-history?limit=5" \
  -H "Authorization: Bearer $AUTH0_TOKEN"
```

## Debugging Tips

### View Database State

```bash
# Connect to UAT database
export DATABASE_URL="postgresql://user:pass@host:port/db"
psql $DATABASE_URL

# Check warehouse tables
SELECT COUNT(*) FROM product_warehouse;
SELECT * FROM product_sync_log ORDER BY started_at DESC LIMIT 5;
```

### Check Logs

```bash
# Local logs
# Just check terminal output

# UAT pod logs
kubectl logs -n velora deployment/dai-backend --tail=100 | grep -i sync
```

## Development Workflow

### Making Changes

1. **Create feature branch**
   ```bash
   git checkout -b feature/your-feature
   ```

2. **Make changes and test locally**
   ```bash
   # Run relevant test scripts
   python scripts/test_warehouse_sync_local.py
   ```

3. **Commit with clear message**
   ```bash
   git add .
   git commit -m "feat: add warehouse sync datetime serialization"
   ```

4. **Push and create PR**
   ```bash
   git push origin feature/your-feature
   # Create PR on GitHub
   ```

### Hotfixes (UAT)

For urgent fixes that need immediate testing in UAT:

1. **Make changes on uat branch**
2. **Test locally first** (mandatory!)
3. **Commit and tag**
   ```bash
   git add .
   git commit -m "fix: critical warehouse sync issue"
   git tag v0.0.X
   git push origin uat
   git push origin v0.0.X
   ```

4. **Monitor deployment**
   ```bash
   # Watch for new pod
   kubectl get pods -n velora -l app=dai-backend -w

   # Check logs
   kubectl logs -n velora deployment/dai-backend -f --tail=50
   ```

## Avoiding Common Pitfalls

### 1. Datetime Serialization
❌ **Wrong**: Storing Python datetime in JSON
```python
product_data = {"created_at": datetime.now()}  # Will fail!
```

✓ **Correct**: Serialize before storing
```python
product_data = _serialize_datetime_objects({"created_at": datetime.now()})
```

### 2. Session Management
❌ **Wrong**: Committing in service methods
```python
async def upsert_product(self, ...):
    self.session.add(product)
    await self.session.commit()  # Bad!
```

✓ **Correct**: Flush in services, commit in tasks
```python
async def upsert_product(self, ...):
    self.session.add(product)
    await self.session.flush()  # Good!

# In task/route:
await warehouse_service.upsert_product(...)
await session.commit()  # Commit here
```

### 3. Background Tasks
❌ **Wrong**: Running subprocess without token
```python
process = await asyncio.create_subprocess_exec("python", "sync.py")
# Script can't access user's token!
```

✓ **Correct**: Use FastAPI BackgroundTasks
```python
background_tasks.add_task(sync_function, org_id, user)
# User token available in sync_function
```

## Performance Testing

### Benchmark Warehouse Queries

```python
# Test query performance
import time
start = time.time()
products = await warehouse_service.get_products_by_organization("demo")
elapsed = (time.time() - start) * 1000
print(f"Query took {elapsed:.2f}ms")

# Should be < 50ms for typical org
```

### Monitor Sync Duration

```bash
# Check recent sync times
psql $DATABASE_URL -c "
  SELECT
    started_at,
    duration_seconds,
    products_total,
    status
  FROM product_sync_log
  ORDER BY started_at DESC
  LIMIT 10;
"
```

## Need Help?

- Check existing code patterns in the codebase
- Review recent PRs for similar changes
- Ask team members before pushing experimental changes
- When in doubt, test locally first!
