#!/usr/bin/env python3
"""
Sync tiles and dashboards from UAT to local database.

Usage:
    # List what's available on UAT vs local
    python scripts/sync_from_uat.py --list

    # Sync specific dashboard by name
    python scripts/sync_from_uat.py --dashboard "Construction"

    # Sync specific tile by name
    python scripts/sync_from_uat.py --tile "Weight @ Door"

    # Sync specific tile by ID
    python scripts/sync_from_uat.py --tile-id 66

    # Sync all dashboards
    python scripts/sync_from_uat.py --all-dashboards

Requirements:
    - kubectl configured with access to dai namespace
    - Local PostgreSQL running with dashboards database
"""

import argparse
import json
import os
import subprocess
import sys
from typing import Any

# Local database config
LOCAL_DB = {
    "host": os.getenv("MX_POSTGRES_HOST", "localhost"),
    "port": os.getenv("MX_POSTGRES_PORT", "5432"),
    "database": os.getenv("MX_POSTGRES_DATABASE", "dashboards"),
    "user": os.getenv("MX_POSTGRES_USER", "dai_user"),
    "password": os.getenv("MX_POSTGRES_PASSWORD", "dai_password"),
}

# UAT database config (accessed via kubectl exec)
UAT_POD_NAMESPACE = "dai"
UAT_POD_SELECTOR = "dai-backend"


def get_uat_pod_name() -> str:
    """Get the name of a running UAT backend pod."""
    result = subprocess.run(
        ["kubectl", "get", "pods", "-n", UAT_POD_NAMESPACE, "-l", f"app={UAT_POD_SELECTOR}",
         "-o", "jsonpath={.items[0].metadata.name}"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        # Try without label selector
        result = subprocess.run(
            ["kubectl", "get", "pods", "-n", UAT_POD_NAMESPACE,
             "-o", "jsonpath={.items[?(@.metadata.name)].metadata.name}"],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(f"Failed to get UAT pod: {result.stderr}")
        pods = result.stdout.split()
        backend_pods = [p for p in pods if "backend" in p]
        if not backend_pods:
            raise RuntimeError("No backend pod found in UAT")
        return backend_pods[0]
    return result.stdout.strip()


def run_uat_query(query: str) -> list[dict[str, Any]]:
    """Run a SQL query on UAT database via kubectl exec."""
    pod_name = get_uat_pod_name()

    python_code = f'''
import json
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
import os

async def run_query():
    host = os.environ.get("MX_POSTGRES_HOST")
    user = os.environ.get("MX_POSTGRES_USER")
    password = os.environ.get("MX_POSTGRES_PASSWORD")
    database = os.environ.get("MX_POSTGRES_DATABASE")

    engine = create_async_engine(
        f"postgresql+asyncpg://{{user}}:{{password}}@{{host}}:5432/{{database}}"
    )
    async with engine.connect() as conn:
        result = await conn.execute(text("""{query}"""))
        rows = [dict(row._mapping) for row in result]
        print(json.dumps(rows, default=str))

asyncio.run(run_query())
'''

    result = subprocess.run(
        ["kubectl", "exec", "-n", UAT_POD_NAMESPACE, pod_name, "--", "python3", "-c", python_code],
        capture_output=True, text=True
    )

    if result.returncode != 0:
        raise RuntimeError(f"UAT query failed: {result.stderr}")

    return json.loads(result.stdout)


def run_local_query(query: str) -> list[dict[str, Any]]:
    """Run a SQL query on local database."""
    import psycopg2
    from psycopg2.extras import RealDictCursor

    conn = psycopg2.connect(**LOCAL_DB)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(query)

    if query.strip().upper().startswith("SELECT"):
        rows = [dict(row) for row in cur.fetchall()]
    else:
        rows = []
        conn.commit()

    cur.close()
    conn.close()
    return rows


def run_local_insert(table: str, data: dict[str, Any], conflict_column: str = "id") -> None:
    """Insert or update a row in local database."""
    import psycopg2
    from psycopg2.extras import Json

    conn = psycopg2.connect(**LOCAL_DB)
    cur = conn.cursor()

    # Tables with varchar[] tags column (not JSON)
    ARRAY_TAGS_TABLES = {"dashboard"}

    # Convert dict/list fields appropriately
    processed_data = {}
    for k, v in data.items():
        if k == "tags":
            # Ensure tags is a list
            if isinstance(v, dict):
                v = []
            elif v is None:
                v = []
            # For tables with varchar[] tags, keep as Python list (psycopg2 handles it)
            # For tables with json tags, wrap in Json
            if table in ARRAY_TAGS_TABLES:
                processed_data[k] = v  # psycopg2 converts list to PostgreSQL array
            else:
                processed_data[k] = Json(v)
        elif isinstance(v, dict):
            processed_data[k] = Json(v)
        elif isinstance(v, list) and k != "tags":
            processed_data[k] = Json(v)
        else:
            processed_data[k] = v

    columns = list(processed_data.keys())
    placeholders = [f"%({k})s" for k in columns]

    # Build upsert query
    update_cols = [c for c in columns if c != conflict_column]
    update_clause = ", ".join([f'"{c}" = EXCLUDED."{c}"' for c in update_cols])

    # Quote column names to handle reserved words like "order"
    quoted_columns = [f'"{c}"' for c in columns]

    query = f'''
        INSERT INTO {table} ({", ".join(quoted_columns)})
        VALUES ({", ".join(placeholders)})
        ON CONFLICT ({conflict_column}) DO UPDATE SET {update_clause}
    '''

    cur.execute(query, processed_data)
    conn.commit()
    cur.close()
    conn.close()


def list_comparison():
    """List dashboards and tiles on UAT vs local."""
    print("Fetching data from UAT...")
    uat_dashboards = run_uat_query("SELECT id, name, organization_id FROM dashboard ORDER BY id")
    uat_tiles = run_uat_query("SELECT id, name, organization_id FROM tile ORDER BY id")

    print("Fetching data from local...")
    try:
        local_dashboards = run_local_query("SELECT id, name, organization_id FROM dashboard ORDER BY id")
        local_tiles = run_local_query("SELECT id, name, organization_id FROM tile ORDER BY id")
    except Exception as e:
        print(f"Warning: Could not query local database: {e}")
        local_dashboards = []
        local_tiles = []

    local_dashboard_ids = {d["id"] for d in local_dashboards}
    local_tile_ids = {t["id"] for t in local_tiles}

    print("\n" + "=" * 60)
    print("DASHBOARDS")
    print("=" * 60)
    print(f"{'ID':<6} {'Name':<40} {'Status':<10}")
    print("-" * 60)
    for d in uat_dashboards:
        status = "✓ synced" if d["id"] in local_dashboard_ids else "✗ missing"
        print(f"{d['id']:<6} {d['name']:<40} {status}")

    print("\n" + "=" * 60)
    print("TILES")
    print("=" * 60)
    print(f"{'ID':<6} {'Name':<40} {'Status':<10}")
    print("-" * 60)
    for t in uat_tiles:
        status = "✓ synced" if t["id"] in local_tile_ids else "✗ missing"
        print(f"{t['id']:<6} {t['name']:<40} {status}")

    missing_dashboards = len(uat_dashboards) - len(local_dashboard_ids & {d["id"] for d in uat_dashboards})
    missing_tiles = len(uat_tiles) - len(local_tile_ids & {t["id"] for t in uat_tiles})

    print("\n" + "=" * 60)
    print(f"Summary: {missing_dashboards} missing dashboards, {missing_tiles} missing tiles")
    print("=" * 60)


def sync_tile(tile_id: int = None, tile_name: str = None):
    """Sync a specific tile and its metrics from UAT."""
    if tile_id:
        where_clause = f"id = {tile_id}"
    elif tile_name:
        where_clause = f"name = '{tile_name}'"
    else:
        raise ValueError("Either tile_id or tile_name must be provided")

    print(f"Fetching tile from UAT ({where_clause})...")

    # Get tile
    tiles = run_uat_query(f"SELECT * FROM tile WHERE {where_clause}")
    if not tiles:
        print(f"Tile not found on UAT: {where_clause}")
        return

    tile = tiles[0]
    tile_id = tile["id"]
    print(f"Found tile: {tile['id']} - {tile['name']}")

    # Get metrics for this tile
    metrics = run_uat_query(f"""
        SELECT m.* FROM metric m
        JOIN metrictile mt ON mt.metric_id = m.id
        WHERE mt.tile_id = {tile_id}
    """)
    print(f"Found {len(metrics)} metrics")

    # Get metrictile relationships
    metrictiles = run_uat_query(f"SELECT * FROM metrictile WHERE tile_id = {tile_id}")

    # Get dashboardtile relationships
    dashboardtiles = run_uat_query(f"SELECT * FROM dashboardtile WHERE tile_id = {tile_id}")

    # Get related dashboards
    if dashboardtiles:
        dashboard_ids = [dt["dashboard_id"] for dt in dashboardtiles]
        dashboards = run_uat_query(f"SELECT * FROM dashboard WHERE id IN ({','.join(map(str, dashboard_ids))})")
    else:
        dashboards = []

    # Sync to local
    print("\nSyncing to local database...")

    # 1. Sync tile
    run_local_insert("tile", tile)
    print(f"  ✓ Tile {tile['id']}: {tile['name']}")

    # 2. Sync metrics
    for metric in metrics:
        run_local_insert("metric", metric)
        print(f"  ✓ Metric {metric['id']}: {metric['name']} ({metric['type']})")

    # 3. Sync metrictile relationships
    for mt in metrictiles:
        run_local_insert("metrictile", mt, conflict_column="metric_id, tile_id")
        print(f"  ✓ Linked metric {mt['metric_id']} to tile {mt['tile_id']}")

    # 4. Sync dashboards
    for dashboard in dashboards:
        run_local_insert("dashboard", dashboard)
        print(f"  ✓ Dashboard {dashboard['id']}: {dashboard['name']}")

    # 5. Sync dashboardtile relationships
    for dt in dashboardtiles:
        run_local_insert("dashboardtile", dt)
        print(f"  ✓ Linked tile {dt['tile_id']} to dashboard {dt['dashboard_id']}")

    print(f"\n✓ Sync complete for tile '{tile['name']}'")


def sync_dashboard(dashboard_name: str = None, dashboard_id: int = None):
    """Sync a dashboard and all its tiles from UAT."""
    if dashboard_id:
        where_clause = f"id = {dashboard_id}"
    elif dashboard_name:
        where_clause = f"name = '{dashboard_name}'"
    else:
        raise ValueError("Either dashboard_id or dashboard_name must be provided")

    print(f"Fetching dashboard from UAT ({where_clause})...")

    # Get dashboard
    dashboards = run_uat_query(f"SELECT * FROM dashboard WHERE {where_clause}")
    if not dashboards:
        print(f"Dashboard not found on UAT: {where_clause}")
        return

    dashboard = dashboards[0]
    dashboard_id = dashboard["id"]
    print(f"Found dashboard: {dashboard['id']} - {dashboard['name']}")

    # Get all tiles in this dashboard
    tiles = run_uat_query(f"""
        SELECT t.* FROM tile t
        JOIN dashboardtile dt ON dt.tile_id = t.id
        WHERE dt.dashboard_id = {dashboard_id}
    """)
    print(f"Found {len(tiles)} tiles")

    # Get dashboardtile relationships
    dashboardtiles = run_uat_query(f"SELECT * FROM dashboardtile WHERE dashboard_id = {dashboard_id}")

    # Get all metrics for all tiles
    if tiles:
        tile_ids = [t["id"] for t in tiles]
        metrics = run_uat_query(f"""
            SELECT m.* FROM metric m
            WHERE m.id IN (
                SELECT DISTINCT mt.metric_id FROM metrictile mt
                WHERE mt.tile_id IN ({','.join(map(str, tile_ids))})
            )
        """)
        metrictiles = run_uat_query(f"""
            SELECT * FROM metrictile WHERE tile_id IN ({','.join(map(str, tile_ids))})
        """)
    else:
        metrics = []
        metrictiles = []

    print(f"Found {len(metrics)} metrics total")

    # Sync to local
    print("\nSyncing to local database...")

    # 1. Sync dashboard
    run_local_insert("dashboard", dashboard)
    print(f"  ✓ Dashboard {dashboard['id']}: {dashboard['name']}")

    # 2. Sync tiles
    for tile in tiles:
        run_local_insert("tile", tile)
        print(f"  ✓ Tile {tile['id']}: {tile['name']}")

    # 3. Sync metrics
    for metric in metrics:
        run_local_insert("metric", metric)
        print(f"  ✓ Metric {metric['id']}: {metric['name']} ({metric['type']})")

    # 4. Sync metrictile relationships
    for mt in metrictiles:
        run_local_insert("metrictile", mt, conflict_column="metric_id, tile_id")
    print(f"  ✓ Linked {len(metrictiles)} metric-tile relationships")

    # 5. Sync dashboardtile relationships
    for dt in dashboardtiles:
        run_local_insert("dashboardtile", dt)
    print(f"  ✓ Linked {len(dashboardtiles)} dashboard-tile relationships")

    print(f"\n✓ Sync complete for dashboard '{dashboard['name']}' ({len(tiles)} tiles, {len(metrics)} metrics)")


def sync_all_dashboards():
    """Sync all dashboards from UAT."""
    print("Fetching all dashboards from UAT...")
    dashboards = run_uat_query("SELECT id, name FROM dashboard ORDER BY id")

    print(f"Found {len(dashboards)} dashboards")
    for dashboard in dashboards:
        print(f"\n{'=' * 60}")
        sync_dashboard(dashboard_id=dashboard["id"])


def main():
    parser = argparse.ArgumentParser(description="Sync tiles and dashboards from UAT to local")
    parser.add_argument("--list", action="store_true", help="List dashboards/tiles comparison")
    parser.add_argument("--dashboard", type=str, help="Sync dashboard by name")
    parser.add_argument("--dashboard-id", type=int, help="Sync dashboard by ID")
    parser.add_argument("--tile", type=str, help="Sync tile by name")
    parser.add_argument("--tile-id", type=int, help="Sync tile by ID")
    parser.add_argument("--all-dashboards", action="store_true", help="Sync all dashboards")

    args = parser.parse_args()

    if args.list:
        list_comparison()
    elif args.dashboard:
        sync_dashboard(dashboard_name=args.dashboard)
    elif args.dashboard_id:
        sync_dashboard(dashboard_id=args.dashboard_id)
    elif args.tile:
        sync_tile(tile_name=args.tile)
    elif args.tile_id:
        sync_tile(tile_id=args.tile_id)
    elif args.all_dashboards:
        sync_all_dashboards()
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
