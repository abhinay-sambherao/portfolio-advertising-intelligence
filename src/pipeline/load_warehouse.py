"""Load Silver/Gold artifacts into a local DuckDB warehouse database."""

from __future__ import annotations

import duckdb

from .config import (
    GOLD_DIR,
    GOLD_DIM_CAMPAIGN,
    GOLD_DIM_TIME,
    GOLD_KPI_CAMPAIGN,
    GOLD_KPI_DAILY,
    GOLD_KPI_TOUCHPOINT,
    GOLD_ML_CAMPAIGN_SCORES,
    GOLD_ML_FEATURE_IMPORTANCE,
    GOLD_ML_THRESHOLDS,
    QUARANTINE_IMPRESSIONS,
    SILVER_DIR,
    SILVER_IMPRESSIONS,
    WAREHOUSE_DB,
)


TABLE_MAP = {
    "silver.impressions": SILVER_IMPRESSIONS,
    "silver.campaigns_clean": SILVER_DIR / "campaigns_clean.parquet",
    "silver.impressions_quarantine": QUARANTINE_IMPRESSIONS,
    "gold.dim_campaign": GOLD_DIM_CAMPAIGN,
    "gold.dim_time": GOLD_DIM_TIME,
    "gold.kpi_daily_performance": GOLD_KPI_DAILY,
    "gold.kpi_campaign_attribution": GOLD_KPI_CAMPAIGN,
    "gold.kpi_touchpoint_funnel": GOLD_KPI_TOUCHPOINT,
    "gold.ml_threshold_curve": GOLD_ML_THRESHOLDS,
    "gold.ml_feature_importance": GOLD_ML_FEATURE_IMPORTANCE,
    "gold.ml_campaign_recommendations": GOLD_ML_CAMPAIGN_SCORES,
}


def run_load_warehouse(db_path=WAREHOUSE_DB) -> dict:
    """Create/update local DuckDB warehouse tables from pipeline artifacts."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS silver")
    con.execute("CREATE SCHEMA IF NOT EXISTS gold")
    loaded = {}
    for table, path in TABLE_MAP.items():
        if not path.exists():
            continue
        con.execute(
            f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_parquet('{path.as_posix()}')"
        )
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        loaded[table] = int(count)
    con.close()
    print(f"[warehouse] Loaded {len(loaded)} tables into {db_path.name}")
    return loaded


if __name__ == "__main__":
    run_load_warehouse()
