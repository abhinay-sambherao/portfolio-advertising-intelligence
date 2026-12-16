# Project Proposal: Advertising Intelligence â€” Multi-Touch Attribution & ML Bid Optimization

**Module:** BST-CS4BD-08 Â· Big Data & Business Intelligence (Individual Portfolio)  
**Target Stakeholder:** Performance Marketing & Growth Lead (Advertising Intelligence)  

---

## 1. Business Question
> *"To help a performance marketing lead decide **how to reallocate campaign budgets and set selective impression-bidding thresholds**, we measure **blended CPA, multi-touch attributed conversions (First-Touch, Linear, Last-Touch, Criteo Observed), and expected-ROAS net profit** by **campaign, vertical, channel, and touchpoint depth** over a **30-day live ad-traffic window**, using **Criteo ad impression logs, semi-structured campaign bidding policies (JSONL), and placement taxonomy lookups**."*

### Heilmeier Check
1. **What are we trying to do?** Build a reproducible Big Data medallion lakehouse, interactive BI dashboard, and out-of-time ML bidding engine over 16.5M ad impressions.
2. **How is it done today & limits?** Most mid-market ad teams evaluate channels via spreadsheet exports and last-click attribution, causing row-limit bottlenecks and systematic under-investment in upper-funnel assist channels.
3. **What is new in our approach?** Out-of-core columnar Parquet + DuckDB processing paired with multi-touch attribution comparison and cost-aware LightGBM bid thresholding.
4. **Who cares?** Performance marketing leads and Advertising Intelligence clients seeking lower CPA without sacrificing conversion volume.
5. **What are the risks?** Unmapped campaign metadata, temporal leakage in campaign priors, proxy bias in anonymized `cat1..cat9` features, and memory pressure if loaded raw into pandas.
6. **Cost & time?** Runs locally in ~1â€“2 minutes end-to-end on a standard laptop with zero cloud spend; scales to PySpark/Delta if volume exceeds 200 GB.
7. **Success checks?** Automated `pytest` Silver-to-Gold reconciliation, Gold-only Plotly dashboard, and out-of-time ML CPA reduction vs. bid-all baseline.

---

## 2. Data Sources & Join-Key Assessment

| Source | Format & Access | Volume (Observed) | Grain & Keys | Licence / Governance |
| :--- | :--- | :--- | :--- | :--- |
| **Source A: Criteo Attribution Traffic** | Gzipped TSV (`criteo_attribution_dataset.tsv.gz`) | **16,468,027 rows**, 22 cols, **653.02 MB** compressed | 1 row per ad impression (`uid`, `campaign`, `ts_sec`, `cat1..cat9`) | CC-BY-NC-SA-4.0 (anonymized research traffic) |
| **Source B: Campaign Policy & Vertical Config** | Semi-structured JSON Lines (`campaign_metadata.jsonl`) | **660 raw -> 658 clean** nested JSON records | 1 row per `campaign_id` (`meta.*`, `bidding_policy.*`) | Simulated ad-platform campaign configuration |
| **Source C: Placement Taxonomy** | CSV (`placement_taxonomy.csv`) | **9 rows** | 1 row per `cat1_id` (`placement_group`, `inventory_quality`) | Derived lookup table |

### Observed Join-Key Coverage (`quality_report.json`)
- **Campaign Metadata (`Source A -> Source B`):** **99.9354% of impressions** matched (`658 / 675` distinct campaign keys = **97.48%**). The remaining 17 unmapped long-tail campaigns are preserved via `'Unmapped'` fallback in `dim_campaign`.
- **Placement Lookup (`Source A -> Source C`):** **100.0% of impressions** matched on `cat1`.

---

## 3. Planned Medallion Architecture

```
[Source A: TSV.gz] â”€â”
[Source B: JSONL]  â”€â”¼â”€> [DuckDB Ingestion & Validation] â”€â”¬â”€> [Silver Parquet (ZSTD)] â”€> [Gold Star Schema & KPIs] â”€> [Streamlit + Plotly BI]
[Source C: CSV]    â”€â”˜                                    â””â”€> [Quarantine Parquet]              â””â”€> [LightGBM Out-of-Time Bidding Policy]
```

- **Bronze:** Immutable raw `.tsv.gz`, nested `.jsonl`, and `.csv`.
- **Silver + Quarantine:** Type casting, composite-key deduplication `(uid, campaign_id, ts_sec, cat1, cat2, cat3)`, negative-cost/timestamp/flag checks, JSON flattening, and quality audit (`quality_report.json`).
- **Gold:** `dim_campaign`, `dim_time`, `kpi_daily_performance`, `kpi_campaign_attribution`, `kpi_touchpoint_funnel`, plus ML evaluation & campaign action tables.
- **Tool Rationale:** Recorded in [ADR 0001](adr/0001-storage-and-engine.md) and [ADR 0002](adr/0002-attribution-and-kpis.md).

---

## 4. Data Quality & Project Risk Register

| Risk | Likelihood | Impact | Early Warning | Mitigation |
| :--- | :--- | :--- | :--- | :--- |
| Unmapped campaign IDs in JSONL config | High | Medium | Key coverage < 100% in `quality_report.json` | Left join + `'Unmapped'` dimension fallback so zero spend is dropped |
| Duplicate or corrupt JSONL metadata rows | Medium | Medium | `campaign_meta_raw_rows > clean_rows` | Quarantine `NULL` IDs / negative `target_cpa`; deduplicate on `campaign_id` |
| Target leakage in campaign ML features | Medium | High | Unrealistically high offline AUC | Strict temporal split (`day_index < 21` train, `>= 21` test) & train-only priors |
| Ratio distortion (`AVG` of `CPA` / `CTR`) | High | High | Mismatched totals between tables and charts | Store additive counts/costs in Gold; compute `SUM / SUM` dynamically |
| Raw `.tsv.gz` OOM in pandas | High | Medium | RAM spikes on 16.5M rows | DuckDB out-of-core spill + ZSTD Parquet (`480.46 MB`) |

---

## 5. MoSCoW Scope & Milestones
- **Must:** End-to-end runnable pipeline (`python -m src.pipeline.run`), Gold star schema, `pytest` reconciliation, Gold-only Plotly dashboard.
- **Should:** Multi-source JSONL + CSV enrichment with key coverage report, multi-touch attribution comparison, engine benchmark.
- **Could:** Out-of-time LightGBM selective bidding policy with CPA/ROAS lift curve and campaign action table (included).
- **Won't (this cycle):** Live Kafka streaming / real-time RTB bidder deployment.


