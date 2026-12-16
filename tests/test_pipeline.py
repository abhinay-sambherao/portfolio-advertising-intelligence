"""Automated data-quality, schema, coverage, and Silver-to-Gold reconciliation tests."""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
SILVER_DIR = ROOT_DIR / "data" / "silver"
GOLD_DIR = ROOT_DIR / "data" / "gold"
WAREHOUSE_DB = ROOT_DIR / "data" / "warehouse.duckdb"


def _con():
    return duckdb.connect(str(WAREHOUSE_DB), read_only=True)


def test_quality_report_exists_and_clean() -> None:
    report_path = SILVER_DIR / "quality_report.json"
    assert report_path.exists(), "quality_report.json missing; run pipeline first"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["raw_rows"] > 1_000_000, "Expected full-scale multi-million row dataset"
    assert report["silver_rows"] > 0
    assert (
        report["silver_rows"] + report["quarantined_rows"] + report["duplicate_rows_removed"]
        == report["raw_rows"]
    )
    assert 90.0 <= report["campaign_row_coverage_pct"] <= 100.0
    assert report["placement_row_coverage_pct"] == 100.0


def test_silver_has_no_negative_costs_or_null_keys() -> None:
    con = _con()
    bad = con.execute(
        """
        SELECT COUNT(*) FROM silver.impressions
        WHERE uid IS NULL OR campaign_id IS NULL OR ts_sec < 0 OR cost < 0 OR cpo < 0
        """
    ).fetchone()[0]
    con.close()
    assert bad == 0


def test_silver_to_gold_reconciliation() -> None:
    con = _con()
    silver_totals = con.execute(
        """
        SELECT COUNT(*), SUM(click), SUM(attribution), SUM(cost)
        FROM silver.impressions
        """
    ).fetchone()
    gold_daily_totals = con.execute(
        """
        SELECT SUM(impressions), SUM(clicks), SUM(attributed_conversions), SUM(total_cost)
        FROM gold.kpi_daily_performance
        """
    ).fetchone()
    gold_cmp_totals = con.execute(
        """
        SELECT SUM(impressions), SUM(clicks), SUM(criteo_attributed_conversions), SUM(total_cost)
        FROM gold.kpi_campaign_attribution
        """
    ).fetchone()
    con.close()

    for idx in range(3):
        assert silver_totals[idx] == gold_daily_totals[idx] == gold_cmp_totals[idx]
    assert math.isclose(silver_totals[3], gold_daily_totals[3], rel_tol=1e-6)
    assert math.isclose(silver_totals[3], gold_cmp_totals[3], rel_tol=1e-6)


def test_ml_artifacts_valid_and_beats_baseline() -> None:
    eval_path = GOLD_DIR / "ml_evaluation.json"
    assert eval_path.exists()
    ml_eval = json.loads(eval_path.read_text(encoding="utf-8"))
    assert ml_eval["lightgbm"]["roc_auc"] > ml_eval["baseline_lr"]["roc_auc"]
    assert ml_eval["optimal_policy"]["cpa_reduction_pct"] > 0

    con = _con()
    curve = con.execute("SELECT * FROM gold.ml_threshold_curve").df()
    con.close()
    assert len(curve) > 5
    assert (curve["bid_share_pct"] == 100).any()
