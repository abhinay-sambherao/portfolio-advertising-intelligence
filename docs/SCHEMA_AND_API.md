# Schema & API

This page explains the database schema, why it is structured this way, and how backend calls map to the UI.

## 1) Why a schema at all?
- Raw CSV/TSV/JSONL is good for ingestion, bad for serving BI.
- We need: clear grain, trusted metrics, fast filters, and stable contracts for frontend.
- So we model **Gold** as a star schema (dimensions + fact KPI tables) and serve it via API.

## 2) Serving model (current local)
- **Database:** DuckDB file `data/warehouse.duckdb` (local). Same model can be hosted in PostgreSQL (AWS RDS/Supabase) for cloud serving.
- **Schemas:** `silver` (cleaned/auditable), `gold` (BI serving), `ops` (run metadata).
- **Frontend never reads raw files**; it calls FastAPI `/api/*`.

## 3) Tables, grain, why

### `gold.dim_campaign` (dimension)
- **PK:** `campaign_key` (surrogate) / `campaign_id` (natural unique).
- **Purpose:** campaign context for slicing metrics.
- **Columns:** campaign_name, vertical, channel, region, objective, target_cpa, daily_budget_cap, tier, is_mapped.

### `gold.dim_time` (dimension)
- **PK:** `date_key` (=day_index). 
- **Purpose:** consistent time slicing, weekend/week analysis.

### `gold.kpi_daily_performance` (fact)
- **Grain:** one row per `day_index x vertical x channel x region x placement_group`.
- **Measures (additive):** impressions, clicks, conversions, attributed_conversions, total_cost, single/multi_touch_impressions.
- **Why this grain:** matches dashboard filters and trend charts; additive so SUM/SUM works.

### `gold.kpi_campaign_attribution` (fact/mart)
- **Grain:** one row per `campaign_id`.
- **Measures:** first/linear/last/criteo conversions, clicks, impressions, cost.
- **Why:** attribution comparison and campaign decisions.

### `gold.kpi_touchpoint_funnel` (fact/mart)
- **Grain:** `touch_bucket x recency_bucket x placement_group`.
- **Why:** funnel/recency diagnostics.

### `gold.ml_*`
- `ml_threshold_curve` (grain: bid_share_pct)
- `ml_feature_importance` (grain: feature)
- `ml_campaign_recommendations` (grain: campaign_id)
- **Why separate:** model outputs have different grain/lifecycle than BI facts.

## 4) Metric definitions (do not use averages of ratios)
- `CTR = SUM(clicks) / SUM(impressions)`
- `CVR = SUM(attributed_conversions) / SUM(impressions)`
- `CPA = SUM(total_cost) / SUM(attributed_conversions)` (lower better)
- `ROAS = (value) / SUM(total_cost)`
- `Net Profit = revenue - spend`

## 5) API contract

| Endpoint | Method | Params | Returns | Used by |
|---|---|---|---|---|
| `/api/health` | GET | - | db mode/path, row count | landing status |
| `/api/meta` | GET | - | counts + quality report | about panel |
| `/api/filters` | GET | - | vertical/channel/region/day range | filter dropdowns |
| `/api/kpis/summary` | GET | day_from,to,vertical,channel,region | totals + CTR/CVR/CPA | KPI cards |
| `/api/kpis/daily` | GET | same | daily rows | trend chart |
| `/api/attribution/channels` | GET | vertical,channel,region | touch model totals by channel | attribution chart |
| `/api/funnel` | GET | - | touch/recency rows | funnel analysis |
| `/api/ml/summary` | GET | - | ml_evaluation.json | model KPI |
| `/api/ml/threshold` | GET | - | threshold curve | profit chart |
| `/api/ml/recommendations` | GET | vertical,channel,region,limit | campaign actions | table |
| `/api/quality` | GET | - | quality report + benchmark | trust panel |

Example:
```bash
curl "http://127.0.0.1:8000/api/kpis/summary?vertical=E-Commerce&channel=Retargeting"
```
Response:
```json
{"impressions":123,"clicks":45,"attributed_conversions":6,"total_cost":1.23,"ctr":0.36,"cvr":0.04,"cpa":0.205}
```

## 6) How a frontend call flows
1. User selects filter -> JS builds query string.
2. Browser `fetch('/api/kpis/summary?...')`.
3. FastAPI validates params (`day_from: Optional[int]` etc.).
4. Backend builds parameterized SQL (`?` params) and queries DuckDB/Postgres.
5. DB aggregates from Gold table -> JSON response.
6. Frontend renders KPI cards/charts.

## 7) Harsh Q&A (be ready)

**Q: Why not query raw CSV/TSV directly?**  
A: Slow, untyped, no constraints, no stable contract, repeats cleaning. Raw stays Bronze; serving uses validated DB tables.

**Q: Why DuckDB locally, not only Postgres?**  
A: DuckDB is zero-ops local analytics DB and reads fast for this size; schema is Postgres-compatible for RDS/Supabase migration.

**Q: Why star schema?**  
A: Simple BI joins, predictable grain, additive facts, easy slicing by campaign/time. Fits KPI workloads.

**Q: Grain?**  
A: `kpi_daily_performance`: day x vertical x channel x region x placement. Fact rows represent aggregated performance at that level.

**Q: Why SUM/SUM?**  
A: Averaging campaign ratios weights small and big campaigns wrongly. Additive numerators/denominators preserve correctness.

**Q: How do you prevent SQL injection?**  
A: Parameterized queries (`?` placeholders) + typed FastAPI params; no string-concatenated user input.

**Q: What about CORS?**  
A: Currently `*` for local dev. In prod restrict to Netlify domain.

**Q: Why separate ML tables?**  
A: Different grain and refresh cycle; keeps BI facts clean.

**Q: How would you scale?**  
A: S3 for data lake, Glue/Spark for heavy transforms, RDS/Snowflake for serving mart, API cache/CDN, pre-aggregated Gold only.

**Q: Data quality proof?**  
A: quarantine reasons, dedupe key, coverage %, pytest reconciliation Silver==Gold.
