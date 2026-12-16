"""
Load Gold/Silver tables from local DuckDB warehouse into PostgreSQL (RDS/Supabase).

Usage (PowerShell):
  $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/postgres"
  python scripts/load_duckdb_to_postgres.py

What it does:
- Applies db/schema.sql (creates schemas/tables if missing)
- Copies Gold serving tables + small silver tables from data/warehouse.duckdb
- Skips silver.impressions by default (16.5M rows; not needed for dashboard API)

Prereqs:
  pip install duckdb psycopg[binary]
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb
import psycopg

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = Path(os.getenv("DUCKDB_PATH", ROOT / "data" / "warehouse.duckdb"))
SCHEMA_SQL = ROOT / "db" / "schema.sql"
DB_URL = os.getenv("DATABASE_URL", "").strip()
INCLUDE_BIG = os.getenv("INCLUDE_SILVER_IMPRESSIONS", "0") == "1"

TABLES = [
    "gold.dim_campaign",
    "gold.dim_time",
    "gold.kpi_daily_performance",
    "gold.kpi_campaign_attribution",
    "gold.kpi_touchpoint_funnel",
    "gold.ml_threshold_curve",
    "gold.ml_feature_importance",
    "gold.ml_campaign_recommendations",
    "silver.campaigns_clean",
    "silver.impressions_quarantine",
]
if INCLUDE_BIG:
    TABLES.append("silver.impressions")


def main() -> None:
    if not DB_URL:
        raise SystemExit("Set DATABASE_URL env var (do not paste secrets in chat).")
    if not WAREHOUSE.exists():
        raise SystemExit(f"Warehouse not found: {WAREHOUSE}. Run: python -m src.pipeline.run")

    # 1) Apply schema in Postgres
    schema_sql = SCHEMA_SQL.read_text(encoding="utf-8")
    with psycopg.connect(DB_URL, autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(schema_sql)
    print("schema applied")

    # 2) Copy tables via DuckDB postgres extension
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    con.execute("INSTALL postgres;")
    con.execute("LOAD postgres;")
    safe_url = DB_URL.replace("'", "''")
    con.execute(f"ATTACH '{safe_url}' AS pg (TYPE postgres, READ_WRITE)")

    for table in TABLES:
        schema, name = table.split(".")
        exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=? AND table_name=?",
            [schema, name],
        ).fetchone()[0]
        if not exists:
            print(f"skip missing: {table}")
            continue
        con.execute(f"CALL postgres_execute('pg', 'CREATE SCHEMA IF NOT EXISTS {schema}')")
        con.execute(f"DROP TABLE IF EXISTS pg.{schema}.{name}")
        con.execute(f"CREATE TABLE pg.{schema}.{name} AS SELECT * FROM {table}")
        n = con.execute(f"SELECT COUNT(*) FROM pg.{schema}.{name}").fetchone()[0]
        print(f"loaded {table}: {n}")

    con.close()
    print("done")


if __name__ == "__main__":
    main()
