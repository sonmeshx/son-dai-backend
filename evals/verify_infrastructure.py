"""
Infrastructure Verification Script

Verifies all eval infrastructure components are running and healthy:
  - PostgreSQL (schema + test user)
  - Trino (tables + data)
  - NATS (health + Mock Foundation subscription)
  - Qdrant (API responsive)
  - Mock Foundation (process running)
  - OpenAI API (connectivity)

Usage:
    cd dai-backend
    .venv/bin/python evals/verify_infrastructure.py
"""
import json
import os
import subprocess
import sys
import urllib.request
import urllib.error


def check(label, ok, detail=""):
    status = "\033[32m PASS \033[0m" if ok else "\033[31m FAIL \033[0m"
    line = f"  [{status}] {label}"
    if detail:
        line += f"  —  {detail}"
    print(line)
    return ok


def http_get(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read().decode()
    except Exception as e:
        return None, str(e)


def main():
    passed = 0
    failed = 0

    def track(ok):
        nonlocal passed, failed
        if ok:
            passed += 1
        else:
            failed += 1

    print()
    print("=" * 60)
    print("  Eval Infrastructure Verification")
    print("=" * 60)

    # ── 1. PostgreSQL ─────────────────────────────────────────
    print()
    print("1. PostgreSQL (localhost:5432)")
    print("-" * 40)

    try:
        result = subprocess.run(
            ["docker", "exec", "dai-postgres", "pg_isready", "-U", "dai_user", "-d", "dashboards"],
            capture_output=True, text=True, timeout=5,
        )
        pg_ready = result.returncode == 0
    except Exception:
        pg_ready = False
    track(check("Connection", pg_ready))

    if pg_ready:
        try:
            result = subprocess.run(
                ["docker", "exec", "dai-postgres", "psql", "-U", "dai_user", "-d", "dashboards",
                 "-t", "-A", "-c", "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'"],
                capture_output=True, text=True, timeout=5,
            )
            table_count = int(result.stdout.strip())
            track(check("Tables", table_count >= 15, f"{table_count} tables found"))
        except Exception as e:
            track(check("Tables", False, str(e)))

        try:
            result = subprocess.run(
                ["docker", "exec", "dai-postgres", "psql", "-U", "dai_user", "-d", "dashboards",
                 "-t", "-A", "-c", "SELECT username, email FROM \"user\" WHERE id=1"],
                capture_output=True, text=True, timeout=5,
            )
            row = result.stdout.strip()
            track(check("Test user", "testuser" in row, row.replace("|", " / ")))
        except Exception as e:
            track(check("Test user", False, str(e)))
    else:
        track(check("Tables", False, "skipped — no connection"))
        track(check("Test user", False, "skipped — no connection"))

    # ── 2. Trino ──────────────────────────────────────────────
    print()
    print("2. Trino (localhost:8080)")
    print("-" * 40)

    status, body = http_get("http://localhost:8080/v1/info")
    trino_up = status == 200
    track(check("Connection", trino_up))

    if trino_up:
        try:
            import trino as trino_lib
            conn = trino_lib.dbapi.connect(
                host="localhost", port=8080, user="verify",
                catalog="memory", schema="default",
            )
            cur = conn.cursor()

            cur.execute("SHOW TABLES FROM memory.default")
            tables = [r[0] for r in cur.fetchall()]
            track(check("Tables exist", "cargo_flights" in tables and "hubs" in tables,
                         ", ".join(tables)))

            cur.execute("SELECT count(*) FROM memory.default.cargo_flights")
            cf_count = cur.fetchone()[0]
            track(check("cargo_flights data", cf_count == 8, f"{cf_count} rows"))

            cur.execute("SELECT count(*) FROM memory.default.hubs")
            hubs_count = cur.fetchone()[0]
            track(check("hubs data", hubs_count == 4, f"{hubs_count} rows"))

            # Schema check
            cur.execute("DESCRIBE memory.default.cargo_flights")
            cf_cols = [r[0] for r in cur.fetchall()]
            expected_cf = {"id", "hub", "volume", "flight_date"}
            track(check("cargo_flights schema", expected_cf.issubset(set(cf_cols)),
                         ", ".join(cf_cols)))

            cur.execute("DESCRIBE memory.default.hubs")
            hub_cols = [r[0] for r in cur.fetchall()]
            expected_hub = {"hub_code", "hub_name", "city", "country"}
            track(check("hubs schema", expected_hub.issubset(set(hub_cols)),
                         ", ".join(hub_cols)))

            # JOIN test
            cur.execute("""
                SELECT count(*) FROM memory.default.cargo_flights cf
                JOIN memory.default.hubs h ON cf.hub = h.hub_code
            """)
            join_count = cur.fetchone()[0]
            track(check("JOIN query", join_count == 8, f"{join_count} joined rows"))

        except ImportError:
            track(check("Tables exist", False, "trino python package not installed"))
        except Exception as e:
            track(check("Trino queries", False, str(e)))
    else:
        for label in ["Tables exist", "cargo_flights data", "hubs data",
                       "cargo_flights schema", "hubs schema", "JOIN query"]:
            track(check(label, False, "skipped — no connection"))

    # ── 3. NATS ───────────────────────────────────────────────
    print()
    print("3. NATS (localhost:4222)")
    print("-" * 40)

    status, body = http_get("http://localhost:8222/healthz")
    nats_up = status == 200
    track(check("Connection", nats_up))

    if nats_up:
        status, body = http_get("http://localhost:8222/varz")
        if status == 200:
            varz = json.loads(body)
            conns = varz.get("connections", 0)
            subs = varz.get("subscriptions", 0)
            track(check("Active connections", conns >= 1, f"{conns} connections"))
            track(check("Subscriptions", subs >= 1, f"{subs} subscriptions"))
        else:
            track(check("Stats", False, "could not read /varz"))
    else:
        track(check("Active connections", False, "skipped — no connection"))
        track(check("Subscriptions", False, "skipped — no connection"))

    # ── 4. Qdrant ─────────────────────────────────────────────
    print()
    print("4. Qdrant (localhost:6333)")
    print("-" * 40)

    status, body = http_get("http://localhost:6333/collections")
    qdrant_up = status == 200
    if qdrant_up:
        collections = json.loads(body).get("result", {}).get("collections", [])
        detail = f"{len(collections)} collections"
    else:
        detail = ""
    track(check("Connection", qdrant_up, detail))

    # ── 5. Mock Foundation ────────────────────────────────────
    print()
    print("5. Mock Foundation")
    print("-" * 40)

    try:
        result = subprocess.run(
            ["pgrep", "-f", "evals.mock_foundation"],
            capture_output=True, text=True, timeout=5,
        )
        mock_running = result.returncode == 0
        pids = result.stdout.strip().replace("\n", ", ")
        track(check("Process running", mock_running, f"PID {pids}" if mock_running else "not found"))
    except Exception:
        track(check("Process running", False, "pgrep failed"))

    # ── 6. OpenAI API ─────────────────────────────────────────
    print()
    print("6. OpenAI API")
    print("-" * 40)

    api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")

    if not api_key:
        track(check("API key set", False, "MX_OPENAI_API_KEY / OPENAI_API_KEY not set"))
        track(check("Chat completion", False, "skipped — no key"))
    else:
        masked = api_key[:8] + "..." + api_key[-4:]
        mode = "Azure" if azure_endpoint else "OpenAI (direct)"
        track(check("API key set", True, f"{mode} — {masked}"))

        try:
            if azure_endpoint:
                from openai import AzureOpenAI
                client = AzureOpenAI(
                    api_key=api_key,
                    api_version=os.getenv("MX_AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                    azure_endpoint=azure_endpoint,
                )
                model = os.getenv("MX_AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o")
            else:
                from openai import OpenAI
                client = OpenAI(api_key=api_key)
                model = os.getenv("MX_OPENAI_MODEL", "gpt-4o")

            resp = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Say 'ok'"}],
                max_tokens=5,
            )
            content = resp.choices[0].message.content
            track(check("Chat completion", True, f"model={model}, response=\"{content}\""))
        except Exception as e:
            track(check("Chat completion", False, str(e)[:120]))

    # ── Summary ───────────────────────────────────────────────
    total = passed + failed
    print()
    print("=" * 60)
    if failed == 0:
        print(f"  \033[32mAll {total} checks passed.\033[0m")
    else:
        print(f"  \033[32m{passed} passed\033[0m, \033[31m{failed} failed\033[0m out of {total} checks.")
    print("=" * 60)
    print()

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
