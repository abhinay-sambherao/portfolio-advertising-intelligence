# Pipeline & Architecture

## Overview
The project implements a local medallion lakehouse for advertising attribution and bidding intelligence.

`Bronze (TSV.gz + JSONL + CSV) -> Silver/Quarantine (DuckDB + ZSTD Parquet) -> Gold (star schema + KPIs + ML artifacts) -> Streamlit/Plotly dashboard`

Primary engine: **DuckDB** over **Apache Parquet (ZSTD)** (see [ADR 0001](adr/0001-storage-and-engine.md)).

## Module Map
| Module | Purpose |
|---|---|
| `src/pipeline/config.py` | Central paths, source URL, output file locations, model constants. |
| `src/pipeline/download_data.py` | Downloads Criteo dataset (Source A) and generates synthetic-but-deterministic campaign config JSONL (Source B) and placement taxonomy CSV (Source C). |
| `src/pipeline/bronze_to_silver.py` | Validates/cleans impressions, quarantines bad rows, dedupes, flattens JSONL, computes join coverage, writes quality report. |
| `src/pipeline/silver_to_gold.py` | Builds `dim_campaign`, `dim_time`, daily/campaign/touchpoint KPI Gold tables and multi-touch attribution aggregates. |
| `src/pipeline/train_ml.py` | Leak-free out-of-time LightGBM + Logistic Regression baseline, threshold/ROI curve, campaign action recommendations. |
| `src/pipeline/benchmark_engines.py` | Measures storage footprint and aggregation latency (DuckDB Parquet vs raw TSV.gz vs pandas; optional PySpark if installed). |
| `src/pipeline/run.py` | Orchestrates the full end-to-end run. |
| `dashboard/app.py` | Gold-only interactive BI dashboard. |
| `tests/test_pipeline.py` | Automated quality and reconciliation tests. |

## End-to-End Execution
```powershell
pip install -r requirements.txt
python -m src.pipeline.run           # full run
python -m src.pipeline.run --skip-benchmark  # skip benchmark step
python -m pytest -v                   # tests
python -m streamlit run dashboard/app.py
```

## Stage Details

### 1) Bronze (`download_data.py`)
- **Source A (real):** Criteo Attribution Modeling for Bidding dataset (`criteo_attribution_dataset.tsv.gz`, ~653 MB) downloaded from Hugging Face.
- **Source B (semi-structured):** `campaign_metadata.jsonl` generated from real campaign IDs observed in Source A (nested `meta` and `bidding_policy` objects). Smallest ~2.5% campaigns intentionally left unmapped to test coverage handling; 2 malformed/duplicate rows injected to validate cleaning.
- **Source C (lookup):** `placement_taxonomy.csv` mapped from observed `cat1` values.
- Download is atomic (`.part` then replace) and reuses cached file when present.

### 2) Silver + Quarantine (`bronze_to_silver.py`)
- Reads raw TSV.gz via DuckDB (`read_csv`, gzip) with explicit typing.
- Adds derived fields: `day_index = ts_sec // 86400`, `hour_of_day = (ts_sec % 86400) // 3600`.
- **Quarantine rules** (rows written to `data/quarantine/impressions_quarantine.parquet` with `quarantine_reason`):
  - `MISSING_KEY` (`uid`/`campaign_id`/`ts_sec` null)
  - `NEGATIVE_TIMESTAMP` (`ts_sec < 0`)
  - `NEGATIVE_COST` (`cost < 0` or `cpo < 0`)
  - `CONVERSION_BEFORE_IMPRESSION`
  - `INVALID_BINARY_FLAG` (`click/conversion/attribution` not in {0,1})
- **Deduplication:** composite key `(uid, campaign_id, ts_sec, cat1, cat2, cat3)` keeping highest-signal row (`ORDER BY conversion DESC, click DESC, cost DESC`).
- **Campaign JSONL cleaning:** drops null IDs / non-positive `target_cpa`, dedupes by `campaign_id` (prefers active).
- **Outputs:** `impressions.parquet`, `campaigns_clean.parquet`, `quality_report.json`, quarantine parquet.
- **Observed (current run):** 16,468,027 raw -> 16,468,027 silver (0 quarantined, 0 deduped), 658/660 campaign rows clean, 99.9354% impression coverage / 97.48% campaign-key coverage, 100% placement coverage.

### 3) Gold (`silver_to_gold.py`)
Builds star-schema dimensions and KPI fact tables (see [Data Dictionary](DATA_DICTIONARY.md)):
- `dim_campaign` (enriched; unmapped campaigns retained with `is_mapped=false`).
- `dim_time` (day/week/weekend).
- `kpi_daily_performance` (daily by vertical/channel/region/placement; additive measures).
- `kpi_campaign_attribution` (campaign aggregates + multi-touch First/Linear/Last/Criteo attribution).
- `kpi_touchpoint_funnel` (touch-depth x recency x placement diagnostics).
All rates are computed downstream as `SUM/SUM` (see [ADR 0002](adr/0002-attribution-and-kpis.md)).

### 4) ML (`train_ml.py`)
- **Task:** predict impression-level attribution probability (proxy for conversion value) for selective bidding.
- **Leakage controls:** excludes post-hoc `click_pos`, `click_nb`, and post-impression `click`; uses only impression-time/context/cost/categorical + train-window campaign priors.
- **Split:** temporal out-of-time ? train `day_index < 21`, test `day_index >= 21`; campaign priors computed on train window only.
- **Sampling:** balanced reservoir sample for training (250k positive + 450k negative, seeded) and 500k reservoir test sample.
- **Models:** Logistic Regression (scaled baseline) vs LightGBM.
- **Calibration:** prior-shift log-odds correction for balanced training sampling.
- **Business layer:** expected-ROAS threshold sweep; selects max-net-profit policy (with >10% conversion-capture guardrail) and emits per-campaign action (`Scale / Hold / Trim`).
- **Artifacts:** `ml_evaluation.json`, `ml_threshold_curve.parquet`, `ml_feature_importance.parquet`, `ml_campaign_recommendations.parquet`.

### 5) Benchmark (`benchmark_engines.py`)
- Same campaign aggregation measured across DuckDB-on-Parquet, DuckDB-on-raw-TSV.gz, and pandas (4-column Parquet read). Optionally includes PySpark local mode if installed.
- **Observed:** DuckDB Parquet 0.317s vs DuckDB raw TSV.gz 12.662s vs pandas 1.184s (675 groups, full 16.5M rows).

## Outputs (key)
- `data/silver/impressions.parquet`, `data/silver/campaigns_clean.parquet`, `data/silver/quality_report.json`
- `data/quarantine/impressions_quarantine.parquet`
- `data/gold/dim_*.parquet`, `data/gold/kpi_*.parquet`
- `data/gold/ml_*.json|parquet`, `data/gold/engine_benchmark.json`

## Operational Notes
- Pipeline uses DuckDB temp spill directories under `data/silver/_duckdb_tmp` and `data/gold/_duckdb_tmp` for out-of-core safety.
- Raw source data is large and ignored by git (`data/.gitignore` keeps the data directory structure but not payloads).
- The pipeline is deterministic for generated Source B/C and ML sampling (fixed seeds).
