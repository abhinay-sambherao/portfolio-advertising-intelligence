# Technical & Business Report: Advertising Intelligence

**Course:** BST-CS4BD-08 Â· Big Data & Business Intelligence  
**Applied Domain:** Performance marketing advertising intelligence  

---

## 1. Executive Summary
Mid-market programmatic advertisers frequently waste media spend by bidding uniformly across all impressions and evaluating channels using last-click spreadsheets. Using **16,468,027** real ad-impression events across **6,142,256** users and **675** campaigns from Criteo's 30-day live traffic release, enriched with semi-structured JSONL campaign policies and placement metadata, this project implements a reproducible **Medallion Lakehouse (DuckDB + ZSTD Parquet)**, a **Gold-only Streamlit + Plotly BI dashboard**, and a **leak-free out-of-time LightGBM bidding engine**.

On an unbiased **500,000-impression** out-of-time test window (Days 21â€“29), selecting the top **50%** of impressions ranked by expected ROAS preserves **73.49%** of attributed conversions while using only **24.93%** of baseline media spendâ€”lifting ROAS from **1.15x to 3.39x** and reducing blended CPA by **66.08%**.

---

## 2. Data Engineering & Quality Findings
- **Multi-Source Integration:**
  - **Source A:** `criteo_attribution_dataset.tsv.gz` (653.02 MB compressed TSV, 16,468,027 impressions, 5,947,563 clicks, 806,196 conversions, 442,424 Criteo-attributed conversions, total cost `4,829.34` units).
  - **Source B:** `campaign_metadata.jsonl` (660 nested JSON records -> 658 clean after removing 1 duplicate and 1 corrupt record with `NULL` ID / negative `target_cpa`).
  - **Source C:** `placement_taxonomy.csv` (9 placement groups mapped on `cat1`).
- **Join-Key Coverage:** `99.9354%` of impressions (`658 / 675` campaigns = `97.48%` keys) matched Source B; `100.0%` matched Source C. Unmapped campaigns are retained under `'Unmapped'` in `dim_campaign`.
- **Storage & Engine Benchmark (`engine_benchmark.json`):**
  - ZSTD Parquet reduced storage to **480.46 MB** (from 653.02 MB gzipped TSV / >2.4 GB uncompressed).
  - Full 16.5M-row campaign aggregation latency:
    - **DuckDB (Parquet):** **0.317s**
    - **pandas (Parquet, 4 columns only):** **1.184s**
    - **DuckDB (raw `.tsv.gz`):** **12.662s** (**40x slower** than Parquet)
- **Silver-to-Gold Reconciliation:** Verified via `pytest` (`4/4` tests passing in `1.35s`) confirming exact equality of impression counts, clicks, attributions, and media cost across Silver and Gold tables.

---

## 3. BI & Multi-Touch Attribution Insights
- **Semantic Layer Discipline:** All Gold tables store additive numerators and denominators (`impressions`, `clicks`, `attributed_conversions`, `total_cost`) so `CTR`, `CVR`, `CPA`, and `ROAS` are computed strictly as `SUM / SUM`.
- **Multi-Touch Attribution:** Comparing **First-Touch**, **Linear (`1 / journey_length`)**, **Last-Touch**, and **Criteo Observed** credits across converting `(uid, conversion_id)` journeys shows how upper-funnel placements (`Native Feed`, `Programmatic Display`, `Video Companion`) contribute substantial assist volume that single-touch heuristics obscure.

---

## 4. Machine Learning & Decision Impact
- **Leakage Audit:** During verification, initial experiments caught that `click_pos` and `click_nb` are post-hoc Criteo journey annotations (`-1` on 100% of non-converting impressions and `>= 0` on 100% of converting impressions). Both columns and post-impression `click` were excluded so the model uses strictly pre-bid impression-time features (`hour_of_day`, `is_weekend`, `time_since_last_click`, `cost`, `cat1..cat9`, and Days 0â€“20 campaign priors).
- **Out-of-Time Evaluation (`train_rows=700,000` Days 0â€“20; `test_rows=500,000` Days 21â€“29, prior-shift calibrated):**
  - **Logistic Regression Baseline:** `ROC-AUC = 0.8200`, `PR-AUC = 0.1414`, `LogLoss = 0.1088`, `Brier = 0.02554`
  - **LightGBM Classifier:** `ROC-AUC = 0.8741`, `PR-AUC = 0.2324`, `LogLoss = 0.0921`, `Brier = 0.02272`
- **Business Decision Policy (Assumed conversion value = `0.013306` units, i.e., `1.15x` test blended CPA):**
  - **Bid All (100%):** `153.81` spend, `13,293` conversions, `ROAS = 1.15x`, `Net Profit = 23.07`, `CPA = 0.011571`.
  - **ML Top-50% Expected-ROAS Policy:** `38.35` spend (`24.93%`), `9,769` conversions (`73.49%`), `ROAS = 3.39x`, `Net Profit = 91.64` (`+68.57` lift), **`CPA = 0.003925` (-66.08%)**.

---

## 5. Governance & Limitations
- Pseudonymous `uid` is aggregated away before Gold so BI dashboards never expose user-level histories (GDPR data minimization).
- Production deployment should retain a 5â€“10% exploration floor to prevent feedback loops and audit `cat1..cat9` for proxy bias under the EU AI Act.
- Because `campaign_metadata.jsonl` and `placement_taxonomy.csv` are simulated configuration tables layered onto anonymized Criteo IDs, per-channel attribution differences reflect the deterministic metadata mapping rather than real Criteo publisher names.



