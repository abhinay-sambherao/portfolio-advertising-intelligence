# Dashboard Guide

## Run
```powershell
python -m src.pipeline.run          # ensure Gold artifacts exist
python -m streamlit run dashboard/app.py
```
The dashboard is **Gold-only**: it reads `data/gold/*.parquet` and JSON evaluation/quality artifacts. It does not query Bronze/Silver/raw data.

## Data Sources (loaded at startup)
- `kpi_daily_performance.parquet`, `kpi_campaign_attribution.parquet`, `kpi_touchpoint_funnel.parquet`
- `ml_threshold_curve.parquet`, `ml_feature_importance.parquet`, `ml_campaign_recommendations.parquet`
- `ml_evaluation.json`, `engine_benchmark.json` (optional), `../silver/quality_report.json`

## Filters (sidebar)
- **Traffic Day Window** (`day_index` 0-29)
- **Vertical / Channel / Region** multi-select
- **Data Trust panel**: valid impressions, quarantined rows, campaign join coverage (from quality report)

## KPI Cards (top row)
Computed with strict `SUM/SUM` semantics over the filtered daily table:
- Impressions (and CTR)
- Attributed Conversions (and CVR)
- Total Media Cost (units)
- Blended CPA (`SUM(cost)/SUM(attributed_conversions)`)
- ML Selective Bidding Lift (CPA reduction and ROAS baseline -> optimal, from ML evaluation)

## Tabs

### 1. Executive Overview
- Daily trend: attributed conversions (line) + blended CPA (bar), two aligned panels (separate axes).
- Channel volume vs CPA efficiency (horizontal bar, colored by CPA).
- Vertical efficiency matrix: CTR% vs CPA (bubble size = spend).

### 2. Multi-Touch Attribution & Funnel
- Grouped bar comparing **First-Touch / Linear / Last-Touch / Criteo Attributed** credited conversions by channel.
- Attributed conversion rate by prior click-depth bucket (`touch_bucket`), colored by CPA.

### 3. ML Bid Policy & Action Plan
- Model metrics: LightGBM vs Logistic Regression (ROC-AUC, PR-AUC) and optimal policy summary.
- Threshold trade-off: net profit by bid-share and conversion-capture curve (aligned panels).
- Top-12 LightGBM feature importances.
- Campaign recommendation table (filtered): actual vs predicted conversions/ROAS and recommended action (`Scale Budget +20%`, `Hold & Optimize`, `Trim Waste -30%`).

### 4. Architecture, Quality & Benchmarks
- Medallion architecture description.
- Data quality & lineage metrics (raw->silver, quarantine, dedupe, coverage, storage sizes).
- Engine benchmark table + latency chart (from `engine_benchmark.json`).
- Governance notes (pseudonymous ID handling, GDPR/AI Act, reproducibility).

## Reading Notes
- Criteo `cost/cpo` are anonymized/transformed units; ROAS/net-profit use the transparent assumed conversion value recorded in `ml_evaluation.json`.
- Campaign metadata and placement taxonomy are deterministic simulated config tables layered on real Criteo IDs (documented in proposal/report) to demonstrate multi-source join/quality handling.
