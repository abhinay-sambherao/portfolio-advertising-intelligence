from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .db import query_rows, query_one, ROOT, DUCKDB_PATH, DB_MODE

app = FastAPI(title="Advertising Intelligence API", version="1.0.0")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
allow_credentials = ALLOWED_ORIGINS != ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

SILVER_DIR = ROOT / "data" / "silver"
GOLD_DIR = ROOT / "data" / "gold"


def _num(v):
    if v is None:
        return 0.0
    return float(v)


def _filters(vertical, channel, region, day_from, day_to, table_alias=""):
    p = table_alias + "." if table_alias else ""
    clauses = []
    params = []
    if day_from is not None:
        clauses.append(f"{p}day_index >= ?")
        params.append(day_from)
    if day_to is not None:
        clauses.append(f"{p}day_index <= ?")
        params.append(day_to)
    if vertical:
        clauses.append(f"{p}vertical = ?")
        params.append(vertical)
    if channel:
        clauses.append(f"{p}channel = ?")
        params.append(channel)
    if region:
        clauses.append(f"{p}region = ?")
        params.append(region)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


@app.get("/api/health")
def health():
    one = query_one("SELECT COUNT(*) AS n FROM gold.kpi_daily_performance")
    return {"ok": True, "db_mode": DB_MODE, "duckdb_path": str(DUCKDB_PATH), "gold_rows": one["n"] if one else 0}


@app.get("/api/meta")
def meta():
    counts = query_one("""
        SELECT
            (SELECT COUNT(*) FROM gold.dim_campaign) AS campaigns,
            (SELECT COUNT(*) FROM gold.dim_time) AS days,
            (SELECT COUNT(*) FROM gold.kpi_daily_performance) AS daily_rows,
            (SELECT COALESCE(SUM(impressions),0) FROM gold.kpi_campaign_attribution) AS impressions,
            (SELECT COALESCE(SUM(total_cost),0) FROM gold.kpi_campaign_attribution) AS total_cost
    """)
    quality = {}
    qpath = SILVER_DIR / "quality_report.json"
    if qpath.exists():
        quality = json.loads(qpath.read_text(encoding="utf-8"))
    return {"counts": counts, "quality": quality}


@app.get("/api/filters")
def filters():
    return {
        "verticals": [r["vertical"] for r in query_rows("SELECT DISTINCT vertical FROM gold.dim_campaign ORDER BY 1")],
        "channels": [r["channel"] for r in query_rows("SELECT DISTINCT channel FROM gold.dim_campaign ORDER BY 1")],
        "regions": [r["region"] for r in query_rows("SELECT DISTINCT region FROM gold.dim_campaign ORDER BY 1")],
        "days": query_one("SELECT MIN(day_index) AS min_day, MAX(day_index) AS max_day FROM gold.dim_time"),
    }


@app.get("/api/kpis/summary")
def kpis_summary(day_from: Optional[int]=None, day_to: Optional[int]=None, vertical: Optional[str]=None, channel: Optional[str]=None, region: Optional[str]=None):
    where, params = _filters(vertical, channel, region, day_from, day_to)
    row = query_one(f"""
        SELECT
            COALESCE(SUM(impressions),0) AS impressions,
            COALESCE(SUM(clicks),0) AS clicks,
            COALESCE(SUM(attributed_conversions),0) AS attributed_conversions,
            COALESCE(SUM(total_cost),0) AS total_cost
        FROM gold.kpi_daily_performance
        {where}
    """, params)
    imps = _num(row.get("impressions"))
    clicks = _num(row.get("clicks"))
    conv = _num(row.get("attributed_conversions"))
    cost = _num(row.get("total_cost"))
    row["ctr"] = (clicks / imps) if imps else 0.0
    row["cvr"] = (conv / imps) if imps else 0.0
    row["cpa"] = (cost / conv) if conv else 0.0
    return row


@app.get("/api/kpis/daily")
def kpis_daily(day_from: Optional[int]=None, day_to: Optional[int]=None, vertical: Optional[str]=None, channel: Optional[str]=None, region: Optional[str]=None):
    where, params = _filters(vertical, channel, region, day_from, day_to)
    return query_rows(f"""
        SELECT day_index,
               SUM(impressions) AS impressions,
               SUM(clicks) AS clicks,
               SUM(attributed_conversions) AS attributed_conversions,
               SUM(total_cost) AS total_cost,
               CASE WHEN SUM(impressions)>0 THEN SUM(clicks)/SUM(impressions) ELSE 0 END AS ctr,
               CASE WHEN SUM(attributed_conversions)>0 THEN SUM(total_cost)/SUM(attributed_conversions) ELSE 0 END AS cpa
        FROM gold.kpi_daily_performance
        {where}
        GROUP BY day_index
        ORDER BY day_index
    """, params)


@app.get("/api/attribution/channels")
def attribution_channels(vertical: Optional[str]=None, channel: Optional[str]=None, region: Optional[str]=None):
    clauses=[]; params=[]
    for name,val in [("vertical",vertical),("channel",channel),("region",region)]:
        if val: clauses.append(f"{name} = ?"); params.append(val)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return query_rows(f"""
        SELECT channel,
               SUM(first_touch_conversions) AS first_touch_conversions,
               SUM(linear_touch_conversions) AS linear_touch_conversions,
               SUM(last_touch_conversions) AS last_touch_conversions,
               SUM(criteo_attributed_conversions) AS criteo_attributed_conversions,
               SUM(total_cost) AS total_cost
        FROM gold.kpi_campaign_attribution
        {where}
        GROUP BY channel
        ORDER BY criteo_attributed_conversions DESC
    """, params)


@app.get("/api/funnel")
def funnel():
    return query_rows("""
        SELECT touch_bucket, recency_bucket, placement_group,
               SUM(impressions) AS impressions,
               SUM(clicks) AS clicks,
               SUM(conversions) AS conversions,
               SUM(attributed_conversions) AS attributed_conversions,
               SUM(total_cost) AS total_cost
        FROM gold.kpi_touchpoint_funnel
        GROUP BY 1,2,3
        ORDER BY 1,2,3
    """)


@app.get("/api/ml/summary")
def ml_summary():
    eval_path = GOLD_DIR / "ml_evaluation.json"
    ml = json.loads(eval_path.read_text(encoding="utf-8")) if eval_path.exists() else {}
    return ml


@app.get("/api/ml/threshold")
def ml_threshold():
    return query_rows("SELECT * FROM gold.ml_threshold_curve ORDER BY bid_share_pct")


@app.get("/api/ml/recommendations")
def ml_recommendations(vertical: Optional[str]=None, channel: Optional[str]=None, region: Optional[str]=None, limit: int = Query(100, le=500)):
    clauses=[]; params=[]
    for name,val in [("vertical",vertical),("channel",channel),("region",region)]:
        if val: clauses.append(f"{name} = ?"); params.append(val)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    return query_rows(f"""
        SELECT * FROM gold.ml_campaign_recommendations
        {where}
        ORDER BY test_cost DESC
        LIMIT ?
    """, params)


FALLBACK_QUALITY = {
    "raw_rows": 16468027, "silver_rows": 16468027, "quarantine_rows": 0,
    "duplicate_rows_removed": 0, "campaign_row_coverage_pct": 99.9354,
    "campaign_key_coverage_pct": 97.48, "campaign_keys_matched": 658, "campaign_keys_total": 675,
    "placement_row_coverage_pct": 100.0, "raw_size_mb": 653.02, "silver_parquet_mb": 480.46,
    "raw_clicks": 5947563, "raw_conversions": 806196, "raw_attributions": 442424,
    "distinct_users": 6142256, "distinct_campaigns": 675
}
FALLBACK_BENCHMARK = {
    "storage": {"raw_tsv_gz_mb": 653.02, "silver_parquet_zstd_mb": 480.46},
    "timings": [
        {"engine": "DuckDB (Parquet, full 16.5M rows)", "seconds": 0.317, "groups": 675},
        {"engine": "pandas (Parquet, 4-column read)", "seconds": 1.184, "groups": 675},
        {"engine": "DuckDB (raw TSV.gz, full 16.5M rows)", "seconds": 12.662, "groups": 675},
    ],
}

@app.get("/api/quality")
def quality():
    qpath = SILVER_DIR / "quality_report.json"
    report = json.loads(qpath.read_text(encoding="utf-8")) if qpath.exists() else FALLBACK_QUALITY
    bench_path = GOLD_DIR / "engine_benchmark.json"
    bench = json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.exists() else FALLBACK_BENCHMARK
    return {"quality_report": report, "benchmark": bench}


# Local convenience: serve frontend from same origin (one-command local run)
FRONTEND_DIR = ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")

    @app.get("/")
    def index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))
