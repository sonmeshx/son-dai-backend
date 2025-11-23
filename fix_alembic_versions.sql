-- Fix alembic_version table to use new sequential revision IDs
-- Run this SQL script on your UAT database to update the migration history

-- First, show current state
SELECT 'Current alembic_version state:' as info;
SELECT * FROM alembic_version;

-- Update old revision IDs to new ones
UPDATE alembic_version SET version_num = '002_add_request_id_to_task_registry' WHERE version_num = '17428b17ed11';
UPDATE alembic_version SET version_num = '003_add_conversation_tables' WHERE version_num = '002_conversation_tables';
UPDATE alembic_version SET version_num = '004_add_performance_indexes' WHERE version_num = '003_performance_indexes';
UPDATE alembic_version SET version_num = '005_add_product_warehouse_tables' WHERE version_num = '004_add_product_warehouse_tables';
UPDATE alembic_version SET version_num = '006_add_ttyd_tables' WHERE version_num = '005_add_ttyd_tables';

-- Show updated state
SELECT 'Updated alembic_version state:' as info;
SELECT * FROM alembic_version;

-- Expected result: alembic_version should have only the highest migration applied
-- If there are multiple rows, something went wrong - keep only the latest one
