# Alembic Migration Guide

## Creating New Migrations

To avoid conflicts and ensure smooth deployments, follow these guidelines when creating database migrations.

### 1. Always Use Descriptive Revision IDs

**Bad:**
```python
revision = '005'
```

**Good:**
```python
revision = '005_add_ttyd_tables'
```

Use the format: `XXX_description` where XXX is a sequential number and description explains what the migration does.

### 2. Check the Latest Migration Before Creating a New One

```bash
# Find the latest migration
alembic current

# Or list all migration heads
alembic heads

# Or check the last migration file
ls -t alembic/versions/ | head -1
```

### 3. Set the Correct down_revision

The `down_revision` should point to the **most recent migration** in the chain.

```bash
# Check migration chain
grep -h "^revision\|^down_revision" alembic/versions/*.py | paste - -
```

Current migration chain:
```
001_pinned_dashboards (base)
  ↓
17428b17ed11_add_request_id_to_task_registry
  ↓
002_conversation_tables
  ↓
003_performance_indexes
  ↓
004_add_product_warehouse_tables
  ↓
005_add_ttyd_tables (current)
```

### 4. Generate Migrations Using Alembic

Always use alembic to generate migrations:

```bash
# Auto-generate migration from model changes
alembic revision --autogenerate -m "add_new_table"

# Or create empty migration
alembic revision -m "add_new_table"
```

This ensures:
- Proper revision ID generation (UUID format)
- Correct down_revision is set automatically
- No conflicts with existing migrations

### 5. Test Migration Before Committing

```bash
# Test upgrade
alembic upgrade head

# Test downgrade
alembic downgrade -1

# Upgrade again
alembic upgrade head
```

### 6. Never Modify Committed Migrations

Once a migration is committed and deployed:
- **Never modify it**
- Create a new migration to fix issues
- Use `alembic downgrade` only in development

### 7. Handle Multiple Branches (If Needed)

If you need to work on multiple features simultaneously:

```bash
# Create a branch label
alembic revision --branch-label=feature_x -m "add_feature_x"

# Merge branches
alembic merge -m "merge_branches" head1 head2
```

## Common Errors and Fixes

### Error: "Requested revision XXX overlaps with other requested revisions"

**Cause:** Two migrations have the same parent (down_revision) without being merged.

**Fix:**
1. Check migration chain: `grep -h "^revision\|^down_revision" alembic/versions/*.py | paste - -`
2. Ensure the new migration points to the latest migration
3. Update `down_revision` in the conflicting migration

### Error: "Can't locate revision identified by 'XXX'"

**Cause:** Migration file doesn't exist or revision ID is wrong.

**Fix:**
1. Check if migration file exists
2. Verify revision ID matches filename
3. Ensure all migration files are committed to git

## Pre-commit Checklist

Before committing migrations:

- [ ] Migration has descriptive revision ID (e.g., `XXX_description`)
- [ ] `down_revision` points to the correct parent
- [ ] Migration tested with `alembic upgrade head`
- [ ] Downgrade tested with `alembic downgrade -1`
- [ ] Both `upgrade()` and `downgrade()` functions are implemented
- [ ] Migration is idempotent (can run multiple times safely)
- [ ] No SQL syntax errors

## Best Practices

1. **Keep migrations small and focused** - One migration per logical change
2. **Use idempotent operations** - Check if table/column exists before creating
3. **Add indexes strategically** - Don't create indexes in the same migration as table creation for large tables
4. **Document data migrations** - Add comments explaining complex data transformations
5. **Test with production-like data** - Use realistic data volumes when testing
6. **Never use `op.execute()` for DDL** - Use alembic operations instead

## Example Migration Template

```python
"""Add user preferences table

Revision ID: 006_add_user_preferences
Revises: 005_add_ttyd_tables
Create Date: 2025-01-22

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic
revision = '006_add_user_preferences'
down_revision = '005_add_ttyd_tables'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create user_preferences table"""
    op.create_table(
        'user_preferences',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('preferences', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )
    op.create_index('ix_user_preferences_user_id', 'user_preferences', ['user_id'])


def downgrade() -> None:
    """Drop user_preferences table"""
    op.drop_index('ix_user_preferences_user_id', table_name='user_preferences')
    op.drop_table('user_preferences')
```

## Resources

- [Alembic Documentation](https://alembic.sqlalchemy.org/)
- [Alembic Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
- [Working with Branches](https://alembic.sqlalchemy.org/en/latest/branches.html)
