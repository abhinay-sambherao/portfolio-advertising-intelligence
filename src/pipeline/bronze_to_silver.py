"""Bronze -> Silver ingestion, validation, deduplication, quarantine, and quality audit."""

from __future__ import annotations

import json
import time
from pathlib import Path

import duckdb

from .config import (
    CAMPAIGN_JSONL_FILE,
    CRITEO_RAW_FILE,
    GOLD_DIR,
    PLACEMENT_CSV_FILE,
    QUALITY_REPORT_FILE,
    QUARANTINE_DIR,
    QUARANTINE_IMPRESSIONS,
    SILVER_DIR,
    SILVER_IMPRESSIONS,
)


def run_bronze_to_silver(raw_file: Path = CRITEO_RAW_FILE) -> dict:
    """Validate, deduplicate, and type Bronze sources into Silver & Quarantine Parquet."""
    t0 = time.perf_counter()
    SILVER_DIR.mkdir(parents=True, exist_ok=True)
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)

    temp_dir = SILVER_DIR / "_duckdb_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{temp_dir.as_posix()}'")

    # 1. Load raw Bronze impression stream
    con.execute(
        f"""
        CREATE OR REPLACE VIEW bronze_raw AS
        SELECT
            timestamp::BIGINT AS ts_sec,
            uid::BIGINT AS uid,
            campaign::BIGINT AS campaign_id,
            conversion::TINYINT AS conversion,
            conversion_timestamp::BIGINT AS conversion_ts_sec,
            conversion_id::BIGINT AS conversion_id,
            attribution::TINYINT AS attribution,
            click::TINYINT AS click,
            click_pos::INTEGER AS click_pos,
            click_nb::INTEGER AS click_nb,
            cost::DOUBLE AS cost,
            cpo::DOUBLE AS cpo,
            time_since_last_click::BIGINT AS time_since_last_click,
            cat1::BIGINT AS cat1,
            cat2::BIGINT AS cat2,
            cat3::BIGINT AS cat3,
            cat4::BIGINT AS cat4,
            cat5::BIGINT AS cat5,
            cat6::BIGINT AS cat6,
            cat7::BIGINT AS cat7,
            cat8::BIGINT AS cat8,
            cat9::BIGINT AS cat9
        FROM read_csv(
            '{raw_file.as_posix()}',
            delim='\\t',
            header=true,
            compression='gzip',
            auto_detect=true
        )
        """
    )

    raw_stats = con.execute(
        """
        SELECT
            COUNT(*) AS raw_rows,
            COALESCE(SUM(cost), 0.0) AS raw_cost_sum,
            COALESCE(SUM(click), 0) AS raw_clicks,
            COALESCE(SUM(conversion), 0) AS raw_conversions,
            COALESCE(SUM(attribution), 0) AS raw_attributions
        FROM bronze_raw
        """
    ).fetchone()

    # 2. Apply explicit quality checks -> quarantine vs valid
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE checked_impressions AS
        SELECT
            *,
            (ts_sec // 86400)::INTEGER AS day_index,
            ((ts_sec % 86400) // 3600)::INTEGER AS hour_of_day,
            CASE
                WHEN uid IS NULL OR campaign_id IS NULL OR ts_sec IS NULL THEN 'MISSING_KEY'
                WHEN ts_sec < 0 THEN 'NEGATIVE_TIMESTAMP'
                WHEN cost < 0 OR cpo < 0 THEN 'NEGATIVE_COST'
                WHEN conversion = 1 AND conversion_ts_sec >= 0 AND conversion_ts_sec < ts_sec
                    THEN 'CONVERSION_BEFORE_IMPRESSION'
                WHEN click NOT IN (0, 1) OR conversion NOT IN (0, 1) OR attribution NOT IN (0, 1)
                    THEN 'INVALID_BINARY_FLAG'
                ELSE NULL
            END AS quarantine_reason
        FROM bronze_raw
        """
    )

    con.execute(
        f"""
        COPY (
            SELECT * FROM checked_impressions WHERE quarantine_reason IS NOT NULL
        ) TO '{QUARANTINE_IMPRESSIONS.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    quarantine_breakdown = dict(
        con.execute(
            """
            SELECT quarantine_reason, COUNT(*) AS cnt
            FROM checked_impressions
            WHERE quarantine_reason IS NOT NULL
            GROUP BY 1
            ORDER BY 2 DESC
            """
        ).fetchall()
    )
    quarantined_rows = sum(quarantine_breakdown.values())

    # 3. Deduplicate valid records on composite impression signature and write Silver Parquet
    valid_count_before_dedup = con.execute(
        "SELECT COUNT(*) FROM checked_impressions WHERE quarantine_reason IS NULL"
    ).fetchone()[0]

    con.execute(
        f"""
        COPY (
            SELECT
                ts_sec,
                day_index,
                hour_of_day,
                uid,
                campaign_id,
                conversion,
                conversion_ts_sec,
                conversion_id,
                attribution,
                click,
                click_pos,
                click_nb,
                cost,
                cpo,
                time_since_last_click,
                cat1,
                cat2,
                cat3,
                cat4,
                cat5,
                cat6,
                cat7,
                cat8,
                cat9
            FROM checked_impressions
            WHERE quarantine_reason IS NULL
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY uid, campaign_id, ts_sec, cat1, cat2, cat3
                ORDER BY conversion DESC, click DESC, cost DESC
            ) = 1
        ) TO '{SILVER_IMPRESSIONS.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    silver_stats = con.execute(
        f"""
        SELECT
            COUNT(*) AS silver_rows,
            COALESCE(SUM(cost), 0.0) AS silver_cost_sum,
            COALESCE(SUM(click), 0) AS silver_clicks,
            COALESCE(SUM(conversion), 0) AS silver_conversions,
            COALESCE(SUM(attribution), 0) AS silver_attributions,
            COUNT(DISTINCT uid) AS distinct_users,
            COUNT(DISTINCT campaign_id) AS distinct_campaigns
        FROM read_parquet('{SILVER_IMPRESSIONS.as_posix()}')
        """
    ).fetchone()
    duplicate_rows_removed = valid_count_before_dedup - silver_stats[0]

    # 4. Validate & flatten Source B (semi-structured JSONL) + Source C (CSV lookup)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE bronze_campaigns AS
        SELECT
            campaign_id::BIGINT AS campaign_id,
            campaign_name::VARCHAR AS campaign_name,
            meta.vertical::VARCHAR AS vertical,
            meta.channel::VARCHAR AS channel,
            meta.region::VARCHAR AS region,
            bidding_policy.objective::VARCHAR AS objective,
            bidding_policy.target_cpa::DOUBLE AS target_cpa,
            bidding_policy.daily_budget_cap::DOUBLE AS daily_budget_cap,
            bidding_policy.tier::VARCHAR AS tier,
            is_active::BOOLEAN AS is_active
        FROM read_json_auto('{CAMPAIGN_JSONL_FILE.as_posix()}')
        """
    )

    campaign_raw_count = con.execute("SELECT COUNT(*) FROM bronze_campaigns").fetchone()[0]
    con.execute(
        f"""
        COPY (
            SELECT
                campaign_id,
                campaign_name,
                vertical,
                channel,
                region,
                objective,
                target_cpa,
                daily_budget_cap,
                tier,
                is_active
            FROM bronze_campaigns
            WHERE campaign_id IS NOT NULL AND target_cpa > 0
            QUALIFY ROW_NUMBER() OVER (PARTITION BY campaign_id ORDER BY is_active DESC) = 1
        ) TO '{(SILVER_DIR / "campaigns_clean.parquet").as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    campaign_clean_count = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{(SILVER_DIR / 'campaigns_clean.parquet').as_posix()}')"
    ).fetchone()[0]

    # 5. Join-key coverage audit (Source A -> Source B and Source A -> Source C)
    cov_cmp = con.execute(
        f"""
        SELECT
            COUNT(*) AS total_rows,
            SUM(CASE WHEN c.campaign_id IS NOT NULL THEN 1 ELSE 0 END) AS matched_rows,
            COUNT(DISTINCT s.campaign_id) AS total_keys,
            COUNT(DISTINCT CASE WHEN c.campaign_id IS NOT NULL THEN s.campaign_id END) AS matched_keys
        FROM read_parquet('{SILVER_IMPRESSIONS.as_posix()}') s
        LEFT JOIN read_parquet('{(SILVER_DIR / "campaigns_clean.parquet").as_posix()}') c
            ON s.campaign_id = c.campaign_id
        """
    ).fetchone()

    top_unmatched_campaigns = con.execute(
        f"""
        SELECT s.campaign_id, COUNT(*) AS imp_cnt
        FROM read_parquet('{SILVER_IMPRESSIONS.as_posix()}') s
        LEFT JOIN read_parquet('{(SILVER_DIR / "campaigns_clean.parquet").as_posix()}') c
            ON s.campaign_id = c.campaign_id
        WHERE c.campaign_id IS NULL
        GROUP BY 1
        ORDER BY 2 DESC
        LIMIT 5
        """
    ).fetchall()

    cov_plc = con.execute(
        f"""
        SELECT
            COUNT(*) AS total_rows,
            SUM(CASE WHEN p.cat1_id IS NOT NULL THEN 1 ELSE 0 END) AS matched_rows
        FROM read_parquet('{SILVER_IMPRESSIONS.as_posix()}') s
        LEFT JOIN read_csv_auto('{PLACEMENT_CSV_FILE.as_posix()}') p
            ON s.cat1 = p.cat1_id
        """
    ).fetchone()

    con.close()

    report = {
        "raw_rows": int(raw_stats[0]),
        "raw_cost_sum": float(raw_stats[1]),
        "raw_clicks": int(raw_stats[2]),
        "raw_conversions": int(raw_stats[3]),
        "raw_attributions": int(raw_stats[4]),
        "quarantined_rows": int(quarantined_rows),
        "quarantine_by_reason": {k: int(v) for k, v in quarantine_breakdown.items()},
        "duplicate_rows_removed": int(duplicate_rows_removed),
        "silver_rows": int(silver_stats[0]),
        "silver_cost_sum": float(silver_stats[1]),
        "silver_clicks": int(silver_stats[2]),
        "silver_conversions": int(silver_stats[3]),
        "silver_attributions": int(silver_stats[4]),
        "distinct_users": int(silver_stats[5]),
        "distinct_campaigns": int(silver_stats[6]),
        "campaign_meta_raw_rows": int(campaign_raw_count),
        "campaign_meta_clean_rows": int(campaign_clean_count),
        "campaign_row_coverage_pct": round(100.0 * cov_cmp[1] / max(1, cov_cmp[0]), 4),
        "campaign_key_coverage_pct": round(100.0 * cov_cmp[3] / max(1, cov_cmp[2]), 2),
        "campaign_keys_matched": int(cov_cmp[3]),
        "campaign_keys_total": int(cov_cmp[2]),
        "top_unmatched_campaigns": [
            {"campaign_id": int(cid), "impressions": int(cnt)}
            for cid, cnt in top_unmatched_campaigns
        ],
        "placement_row_coverage_pct": round(100.0 * cov_plc[1] / max(1, cov_plc[0]), 4),
        "raw_size_mb": round(raw_file.stat().st_size / 1e6, 2),
        "silver_parquet_mb": round(SILVER_IMPRESSIONS.stat().st_size / 1e6, 2),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }

    with open(QUALITY_REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(
        f"[silver] {report['raw_rows']:,} raw -> {report['silver_rows']:,} silver "
        f"({report['quarantined_rows']:,} quarantined, {report['duplicate_rows_removed']:,} deduped) "
        f"| campaign coverage: {report['campaign_row_coverage_pct']}% rows / {report['campaign_key_coverage_pct']}% keys "
        f"| {report['elapsed_sec']}s"
    )
    return report


if __name__ == "__main__":
    run_bronze_to_silver()
