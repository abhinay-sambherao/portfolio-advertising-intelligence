"""Silver -> Gold star schema & multi-touch attribution KPI aggregation."""

from __future__ import annotations

import time

import duckdb

from .config import (
    GOLD_DIM_CAMPAIGN,
    GOLD_DIM_TIME,
    GOLD_DIR,
    GOLD_KPI_CAMPAIGN,
    GOLD_KPI_DAILY,
    GOLD_KPI_TOUCHPOINT,
    PLACEMENT_CSV_FILE,
    SILVER_DIR,
    SILVER_IMPRESSIONS,
)


def run_silver_to_gold() -> dict:
    """Build Star Schema dimensions and Gold KPI tables from Silver Parquet."""
    t0 = time.perf_counter()
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    temp_dir = GOLD_DIR / "_duckdb_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{temp_dir.as_posix()}'")

    silver_imp = SILVER_IMPRESSIONS.as_posix()
    silver_cmp = (SILVER_DIR / "campaigns_clean.parquet").as_posix()
    plc_csv = PLACEMENT_CSV_FILE.as_posix()

    # 1. Dimension: dim_campaign (all campaigns observed in Silver, enriched with JSONL metadata)
    con.execute(
        f"""
        COPY (
            SELECT
                s.campaign_id,
                COALESCE(c.campaign_name, 'UNMAPPED_' || s.campaign_id::VARCHAR) AS campaign_name,
                COALESCE(c.vertical, 'Unmapped') AS vertical,
                COALESCE(c.channel, 'Unmapped') AS channel,
                COALESCE(c.region, 'Unmapped') AS region,
                COALESCE(c.objective, 'Unknown') AS objective,
                COALESCE(c.target_cpa, 0.0) AS target_cpa,
                COALESCE(c.daily_budget_cap, 0.0) AS daily_budget_cap,
                COALESCE(c.tier, 'Unmapped') AS tier,
                (c.campaign_id IS NOT NULL) AS is_mapped
            FROM (SELECT DISTINCT campaign_id FROM read_parquet('{silver_imp}')) s
            LEFT JOIN read_parquet('{silver_cmp}') c
                ON s.campaign_id = c.campaign_id
        ) TO '{GOLD_DIM_CAMPAIGN.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # 2. Dimension: dim_time (day_index 0..29 from 30-day traffic window)
    con.execute(
        f"""
        COPY (
            SELECT DISTINCT
                day_index,
                (day_index // 7) + 1 AS week_index,
                (day_index % 7) + 1 AS day_of_week,
                ((day_index % 7) IN (5, 6)) AS is_weekend
            FROM read_parquet('{silver_imp}')
            ORDER BY day_index
        ) TO '{GOLD_DIM_TIME.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # 3. Gold KPI Table 1: Daily performance by vertical, channel, region, placement
    con.execute(
        f"""
        COPY (
            SELECT
                s.day_index,
                t.week_index,
                t.is_weekend,
                dc.vertical,
                dc.channel,
                dc.region,
                COALESCE(p.placement_group, 'Other') AS placement_group,
                COUNT(*) AS impressions,
                SUM(s.click) AS clicks,
                SUM(s.conversion) AS conversions,
                SUM(s.attribution) AS attributed_conversions,
                SUM(s.cost) AS total_cost,
                SUM(CASE WHEN s.click_nb <= 1 THEN 1 ELSE 0 END) AS single_touch_impressions,
                SUM(CASE WHEN s.click_nb > 1 THEN 1 ELSE 0 END) AS multi_touch_impressions
            FROM read_parquet('{silver_imp}') s
            JOIN read_parquet('{GOLD_DIM_CAMPAIGN.as_posix()}') dc
                ON s.campaign_id = dc.campaign_id
            JOIN read_parquet('{GOLD_DIM_TIME.as_posix()}') t
                ON s.day_index = t.day_index
            LEFT JOIN read_csv_auto('{plc_csv}') p
                ON s.cat1 = p.cat1_id
            GROUP BY 1, 2, 3, 4, 5, 6, 7
        ) TO '{GOLD_KPI_DAILY.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # 4. Gold KPI Table 2: Campaign-level Multi-Touch Attribution comparison
    # For converting journeys (conversion = 1 AND conversion_id >= 0), compute:
    # - first_touch_conv: impression with earliest ts_sec in (uid, conversion_id)
    # - last_touch_conv: impression with latest ts_sec in (uid, conversion_id)
    # - linear_touch_conv: 1.0 / journey_impressions across (uid, conversion_id)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE journey_credits AS
        WITH conv_journeys AS (
            SELECT
                uid,
                conversion_id,
                campaign_id,
                ts_sec,
                ROW_NUMBER() OVER (PARTITION BY uid, conversion_id ORDER BY ts_sec ASC, campaign_id ASC) AS rn_asc,
                ROW_NUMBER() OVER (PARTITION BY uid, conversion_id ORDER BY ts_sec DESC, campaign_id DESC) AS rn_desc,
                COUNT(*) OVER (PARTITION BY uid, conversion_id) AS journey_len
            FROM read_parquet('{silver_imp}')
            WHERE conversion = 1 AND conversion_id >= 0
        )
        SELECT
            campaign_id,
            SUM(CASE WHEN rn_asc = 1 THEN 1.0 ELSE 0.0 END) AS first_touch_conversions,
            SUM(CASE WHEN rn_desc = 1 THEN 1.0 ELSE 0.0 END) AS last_touch_conversions,
            SUM(1.0 / journey_len) AS linear_touch_conversions,
            AVG(journey_len) AS avg_converting_journey_len
        FROM conv_journeys
        GROUP BY campaign_id
        """
    )

    con.execute(
        f"""
        COPY (
            WITH base AS (
                SELECT
                    campaign_id,
                    COUNT(*) AS impressions,
                    SUM(click) AS clicks,
                    SUM(conversion) AS raw_conv_touches,
                    SUM(attribution) AS criteo_attributed_conversions,
                    SUM(cost) AS total_cost,
                    SUM(CASE WHEN attribution = 1 THEN cpo ELSE 0.0 END) AS attr_cpo_sum
                FROM read_parquet('{silver_imp}')
                GROUP BY campaign_id
            )
            SELECT
                b.campaign_id,
                dc.campaign_name,
                dc.vertical,
                dc.channel,
                dc.region,
                dc.objective,
                dc.target_cpa,
                dc.daily_budget_cap,
                dc.tier,
                dc.is_mapped,
                b.impressions,
                b.clicks,
                b.raw_conv_touches,
                b.criteo_attributed_conversions,
                COALESCE(j.first_touch_conversions, 0.0) AS first_touch_conversions,
                COALESCE(j.last_touch_conversions, 0.0) AS last_touch_conversions,
                COALESCE(j.linear_touch_conversions, 0.0) AS linear_touch_conversions,
                COALESCE(j.avg_converting_journey_len, 0.0) AS avg_converting_journey_len,
                b.total_cost,
                b.attr_cpo_sum
            FROM base b
            JOIN read_parquet('{GOLD_DIM_CAMPAIGN.as_posix()}') dc
                ON b.campaign_id = dc.campaign_id
            LEFT JOIN journey_credits j
                ON b.campaign_id = j.campaign_id
        ) TO '{GOLD_KPI_CAMPAIGN.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # 5. Gold KPI Table 3: Touchpoint Funnel & Recency Diagnostics
    con.execute(
        f"""
        COPY (
            SELECT
                CASE
                    WHEN click_nb <= 0 THEN '0_no_prior_click'
                    WHEN click_nb = 1 THEN '1_single_click'
                    WHEN click_nb BETWEEN 2 AND 3 THEN '2_3_clicks'
                    WHEN click_nb BETWEEN 4 AND 7 THEN '4_7_clicks'
                    ELSE '8plus_clicks'
                END AS touch_bucket,
                CASE
                    WHEN time_since_last_click < 0 THEN 'no_prior_click'
                    WHEN time_since_last_click < 3600 THEN '<1h'
                    WHEN time_since_last_click < 86400 THEN '1h_24h'
                    WHEN time_since_last_click < 604800 THEN '1d_7d'
                    ELSE '>7d'
                END AS recency_bucket,
                COALESCE(p.placement_group, 'Other') AS placement_group,
                COUNT(*) AS impressions,
                SUM(s.click) AS clicks,
                SUM(s.conversion) AS conversions,
                SUM(s.attribution) AS attributed_conversions,
                SUM(s.cost) AS total_cost
            FROM read_parquet('{silver_imp}') s
            LEFT JOIN read_csv_auto('{plc_csv}') p
                ON s.cat1 = p.cat1_id
            GROUP BY 1, 2, 3
        ) TO '{GOLD_KPI_TOUCHPOINT.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    summary = con.execute(
        f"""
        SELECT
            (SELECT COUNT(*) FROM read_parquet('{GOLD_DIM_CAMPAIGN.as_posix()}')) AS dim_campaigns,
            (SELECT COUNT(*) FROM read_parquet('{GOLD_KPI_DAILY.as_posix()}')) AS daily_rows,
            (SELECT COUNT(*) FROM read_parquet('{GOLD_KPI_CAMPAIGN.as_posix()}')) AS campaign_rows,
            (SELECT SUM(impressions) FROM read_parquet('{GOLD_KPI_DAILY.as_posix()}')) AS daily_imp_sum,
            (SELECT SUM(total_cost) FROM read_parquet('{GOLD_KPI_CAMPAIGN.as_posix()}')) AS cmp_cost_sum
        """
    ).fetchone()
    con.close()

    res = {
        "dim_campaigns": int(summary[0]),
        "daily_rows": int(summary[1]),
        "campaign_rows": int(summary[2]),
        "gold_impressions_sum": int(summary[3]),
        "gold_cost_sum": float(summary[4]),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }
    print(
        f"[gold] Built star schema ({res['dim_campaigns']} campaigns, "
        f"{res['gold_impressions_sum']:,} impressions) in {res['elapsed_sec']}s"
    )
    return res


if __name__ == "__main__":
    run_silver_to_gold()
