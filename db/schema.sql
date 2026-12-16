-- Serving schema (PostgreSQL-ready star schema / Gold mart)
-- Local dev: loaded into DuckDB from warehouse.duckdb by backend/start.py
-- Prod: same tables in AWS RDS PostgreSQL (or Supabase/Neon)

CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS gold.dim_campaign (
    campaign_key BIGINT PRIMARY KEY,
    campaign_id BIGINT UNIQUE NOT NULL,
    campaign_name TEXT,
    vertical TEXT,
    channel TEXT,
    region TEXT,
    objective TEXT,
    target_cpa DOUBLE PRECISION,
    daily_budget_cap DOUBLE PRECISION,
    tier TEXT,
    is_mapped BOOLEAN
);

CREATE TABLE IF NOT EXISTS gold.dim_time (
    date_key INTEGER PRIMARY KEY,
    day_index INTEGER NOT NULL,
    week_index INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS gold.kpi_daily_performance (
    day_index INTEGER NOT NULL,
    week_index INTEGER,
    is_weekend BOOLEAN,
    vertical TEXT,
    channel TEXT,
    region TEXT,
    placement_group TEXT,
    impressions BIGINT,
    clicks DOUBLE PRECISION,
    conversions DOUBLE PRECISION,
    attributed_conversions DOUBLE PRECISION,
    total_cost DOUBLE PRECISION,
    single_touch_impressions DOUBLE PRECISION,
    multi_touch_impressions DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS gold.kpi_campaign_attribution (
    campaign_id BIGINT PRIMARY KEY,
    campaign_name TEXT,
    vertical TEXT,
    channel TEXT,
    region TEXT,
    objective TEXT,
    target_cpa DOUBLE PRECISION,
    daily_budget_cap DOUBLE PRECISION,
    tier TEXT,
    is_mapped BOOLEAN,
    impressions BIGINT,
    clicks DOUBLE PRECISION,
    raw_conv_touches DOUBLE PRECISION,
    criteo_attributed_conversions DOUBLE PRECISION,
    first_touch_conversions DOUBLE PRECISION,
    last_touch_conversions DOUBLE PRECISION,
    linear_touch_conversions DOUBLE PRECISION,
    avg_converting_journey_len DOUBLE PRECISION,
    total_cost DOUBLE PRECISION,
    attr_cpo_sum DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS gold.kpi_touchpoint_funnel (
    touch_bucket TEXT,
    recency_bucket TEXT,
    placement_group TEXT,
    impressions BIGINT,
    clicks DOUBLE PRECISION,
    conversions DOUBLE PRECISION,
    attributed_conversions DOUBLE PRECISION,
    total_cost DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS gold.ml_threshold_curve (
    bid_share_pct BIGINT PRIMARY KEY,
    impressions_kept BIGINT,
    spend DOUBLE PRECISION,
    spend_share_pct DOUBLE PRECISION,
    conversions_captured BIGINT,
    conversion_capture_pct DOUBLE PRECISION,
    revenue DOUBLE PRECISION,
    net_profit DOUBLE PRECISION,
    roas DOUBLE PRECISION,
    cpa DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS gold.ml_feature_importance (
    feature TEXT PRIMARY KEY,
    importance DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS gold.ml_campaign_recommendations (
    campaign_id BIGINT PRIMARY KEY,
    test_impressions BIGINT,
    test_cost DOUBLE PRECISION,
    actual_conversions DOUBLE PRECISION,
    predicted_conversions DOUBLE PRECISION,
    avg_pred_roas DOUBLE PRECISION,
    positive_ev_share DOUBLE PRECISION,
    actual_roas DOUBLE PRECISION,
    predicted_roas DOUBLE PRECISION,
    recommended_action TEXT,
    campaign_name TEXT,
    vertical TEXT,
    channel TEXT,
    region TEXT,
    tier TEXT
);

CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id TEXT PRIMARY KEY,
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    status TEXT,
    raw_rows BIGINT,
    silver_rows BIGINT,
    quarantined_rows BIGINT,
    notes TEXT
);


CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.campaigns_clean (
    campaign_id BIGINT PRIMARY KEY,
    campaign_name TEXT,
    vertical TEXT,
    channel TEXT,
    region TEXT,
    objective TEXT,
    target_cpa DOUBLE PRECISION,
    daily_budget_cap DOUBLE PRECISION,
    tier TEXT,
    is_active BOOLEAN
);

CREATE TABLE IF NOT EXISTS silver.impressions_quarantine (
    ts_sec BIGINT,
    uid BIGINT,
    campaign_id BIGINT,
    conversion SMALLINT,
    conversion_ts_sec BIGINT,
    conversion_id BIGINT,
    attribution SMALLINT,
    click SMALLINT,
    click_pos INTEGER,
    click_nb INTEGER,
    cost DOUBLE PRECISION,
    cpo DOUBLE PRECISION,
    time_since_last_click BIGINT,
    cat1 BIGINT, cat2 BIGINT, cat3 BIGINT, cat4 BIGINT, cat5 BIGINT, cat6 BIGINT, cat7 BIGINT, cat8 BIGINT, cat9 BIGINT,
    day_index INTEGER,
    hour_of_day INTEGER,
    quarantine_reason TEXT
);
