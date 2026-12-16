from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
BRONZE_DIR = DATA_DIR / "bronze"
SILVER_DIR = DATA_DIR / "silver"
QUARANTINE_DIR = DATA_DIR / "quarantine"
GOLD_DIR = DATA_DIR / "gold"
DOCS_DIR = ROOT_DIR / "docs"

CRITEO_URL = (
    "https://huggingface.co/datasets/criteo/criteo-attribution-dataset/"
    "resolve/main/criteo_attribution_dataset.tsv.gz"
)
CRITEO_RAW_FILE = BRONZE_DIR / "criteo_attribution_dataset.tsv.gz"
CAMPAIGN_JSONL_FILE = BRONZE_DIR / "campaign_metadata.jsonl"
PLACEMENT_CSV_FILE = BRONZE_DIR / "placement_taxonomy.csv"

SILVER_IMPRESSIONS = SILVER_DIR / "impressions.parquet"
QUARANTINE_IMPRESSIONS = QUARANTINE_DIR / "impressions_quarantine.parquet"
QUALITY_REPORT_FILE = SILVER_DIR / "quality_report.json"

GOLD_DIM_CAMPAIGN = GOLD_DIR / "dim_campaign.parquet"
GOLD_DIM_TIME = GOLD_DIR / "dim_time.parquet"
GOLD_KPI_DAILY = GOLD_DIR / "kpi_daily_performance.parquet"
GOLD_KPI_CAMPAIGN = GOLD_DIR / "kpi_campaign_attribution.parquet"
GOLD_KPI_TOUCHPOINT = GOLD_DIR / "kpi_touchpoint_funnel.parquet"
GOLD_ML_METRICS = GOLD_DIR / "ml_evaluation.json"
GOLD_ML_THRESHOLDS = GOLD_DIR / "ml_threshold_curve.parquet"
GOLD_ML_FEATURE_IMPORTANCE = GOLD_DIR / "ml_feature_importance.parquet"
GOLD_ML_CAMPAIGN_SCORES = GOLD_DIR / "ml_campaign_recommendations.parquet"
GOLD_BENCHMARK_FILE = GOLD_DIR / "engine_benchmark.json"

# Local analytical database (DuckDB) - primary serving layer
WAREHOUSE_DB = DATA_DIR / "warehouse.duckdb"
SILVER_SCHEMA = "silver"
GOLD_SCHEMA = "gold"

# Simulated business value per attributed conversion in normalized ad-spend units
# (Criteo cost/cpo are anonymized/transformed units; we model unit economics transparently)
DEFAULT_ORDER_VALUE = 1.0  # normalized relative to Criteo transformed cost/cpo scale
DEFAULT_MIN_CAMPAIGN_IMPRESSIONS = 500
