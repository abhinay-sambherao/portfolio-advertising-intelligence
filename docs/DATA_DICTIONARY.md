# Data Dictionary

## Source A - Criteo Attribution Impressions (Bronze TSV.gz)
File: `data/bronze/criteo_attribution_dataset.tsv.gz` (gzipped TSV, headered)

| Column | Type (Silver) | Description |
|---|---|---|
| `timestamp` -> `ts_sec` | BIGINT | Impression timestamp (seconds). |
| `uid` | BIGINT | Pseudonymous user identifier (hashed). |
| `campaign` -> `campaign_id` | BIGINT | Campaign identifier. |
| `conversion` | TINYINT | 1 if a conversion occurred in the user journey context for this impression row. |
| `conversion_timestamp` -> `conversion_ts_sec` | BIGINT | Conversion timestamp (seconds); -1/invalid when not applicable. |
| `conversion_id` | BIGINT | Conversion/journey identifier used for multi-touch grouping. |
| `attribution` | TINYINT | 1 if Criteo attributed the conversion to this impression (target label for ML). |
| `click` | TINYINT | 1 if the impression was clicked (post-impression signal; excluded from ML features). |
| `click_pos` | INT | Click position in journey (post-hoc; excluded from ML). |
| `click_nb` | INT | Number of clicks in journey (post-hoc; excluded from ML). |
| `cost` | DOUBLE | Display cost (anonymized/transformed units). |
| `cpo` | DOUBLE | Cost-per-order / value signal (anonymized/transformed units). |
| `time_since_last_click` | BIGINT | Seconds since last click; negative when none. |
| `cat1..cat9` | BIGINT | Anonymized categorical/context features. |

## Source B - Campaign Policy Config (Bronze JSONL)
File: `data/bronze/campaign_metadata.jsonl` (one JSON object per line)

| Field | Type | Description |
|---|---|---|
| `campaign_id` | BIGINT | Campaign key (join to Source A). |
| `campaign_name` | VARCHAR | Human-readable campaign label. |
| `meta.vertical` | VARCHAR | Business vertical. |
| `meta.channel` | VARCHAR | Channel grouping. |
| `meta.region` | VARCHAR | Region grouping. |
| `bidding_policy.objective` | VARCHAR | Bidding objective. |
| `bidding_policy.target_cpa` | DOUBLE | Target CPA. |
| `bidding_policy.daily_budget_cap` | DOUBLE | Daily budget cap. |
| `bidding_policy.tier` | VARCHAR | Campaign tier. |
| `is_active` | BOOLEAN | Active flag. |

## Source C - Placement Taxonomy (Bronze CSV)
File: `data/bronze/placement_taxonomy.csv`

| Column | Type | Description |
|---|---|---|
| `cat1_id` | BIGINT | Join key to `cat1`. |
| `placement_group` | VARCHAR | Placement grouping (e.g., Web Desktop, In-App). |
| `inventory_quality` | VARCHAR | Inventory quality tier. |

## Silver Layer (`data/silver/`)

### `impressions.parquet` (clean fact grain: 1 row per valid impression)
All Source A columns typed/cleaned plus:
| Column | Type | Description |
|---|---|---|
| `day_index` | INT | `ts_sec // 86400` (0-29). |
| `hour_of_day` | INT | Hour of day (0-23). |

### `campaigns_clean.parquet`
Flattened/validated Source B: `campaign_id, campaign_name, vertical, channel, region, objective, target_cpa, daily_budget_cap, tier, is_active`.

### `quality_report.json`
Audit metrics: raw/silver/quarantine/dedupe counts, cost/click/conversion/attribution totals, distinct users/campaigns, campaign/placement join coverage, top unmatched campaigns, file sizes, elapsed time.

## Quarantine (`data/quarantine/impressions_quarantine.parquet`)
Same schema as bronze-checked rows plus `quarantine_reason`.

## Gold Layer (`data/gold/`)

### `dim_campaign.parquet`
| Column | Type | Description |
|---|---|---|
| `campaign_id` | BIGINT | Campaign key. |
| `campaign_name` | VARCHAR | Name or `UNMAPPED_<id>`. |
| `vertical/channel/region/objective/tier` | VARCHAR | Descriptive attributes (fallback `Unmapped`/`Unknown`). |
| `target_cpa`, `daily_budget_cap` | DOUBLE | Policy values (0 for unmapped). |
| `is_mapped` | BOOLEAN | True when Source B metadata matched. |

### `dim_time.parquet`
`day_index (INT), week_index (INT), day_of_week (INT), is_weekend (BOOLEAN)`.

### `kpi_daily_performance.parquet` (grain: day x vertical x channel x region x placement)
Additive measures: `impressions, clicks, conversions, attributed_conversions, total_cost, single_touch_impressions, multi_touch_impressions`.

### `kpi_campaign_attribution.parquet` (grain: campaign)
Dimensions: campaign attributes. Measures: `impressions, clicks, raw_conv_touches, criteo_attributed_conversions, first_touch_conversions, last_touch_conversions, linear_touch_conversions, avg_converting_journey_len, total_cost, attr_cpo_sum`.

### `kpi_touchpoint_funnel.parquet` (grain: touch_bucket x recency_bucket x placement_group)
Measures: `impressions, clicks, conversions, attributed_conversions, total_cost`.

### ML Artifacts
- `ml_evaluation.json` - train/test sizes, rates, baseline/LGBM metrics, optimal policy summary.
- `ml_threshold_curve.parquet` - per bid-share threshold: spend/conversions captured/revenue/net profit/ROAS/CPA.
- `ml_feature_importance.parquet` - LightGBM split importance by feature.
- `ml_campaign_recommendations.parquet` - per-campaign test-window actual vs predicted, ROAS, action (`Scale Budget +20%` / `Hold & Optimize` / `Trim Waste -30%`).

## KPI Definitions (Semantic Layer)
All rates are computed from additive sums (never average-of-ratios):
- `CTR = SUM(clicks) / SUM(impressions)`
- `CVR = SUM(attributed_conversions) / SUM(impressions)` (dashboard uses attributed CVR)
- `CPA = SUM(total_cost) / SUM(attributed_conversions)`
- `ROAS = (SUM(conversions_or_attributed) * assumed_conversion_value_unit) / SUM(total_cost)`
- `Net Profit = revenue - spend`

Attribution models (converting journeys grouped by `(uid, conversion_id)`, `conversion=1`, `conversion_id>=0`):
- **First-Touch:** 100% credit to earliest impression in journey.
- **Last-Touch:** 100% credit to latest impression.
- **Linear:** `1 / journey_length` credit to each impression.
- **Criteo Attributed:** uses source `attribution` flag as observed.
