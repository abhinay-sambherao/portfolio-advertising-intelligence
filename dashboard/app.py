"""Programmatic Advertising Intelligence â€” Interactive Executive BI Dashboard (Gold-Only)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT_DIR / "data" / "gold"
SILVER_DIR = ROOT_DIR / "data" / "silver"
WAREHOUSE_DB = ROOT_DIR / "data" / "warehouse.duckdb"


def _read_table(con, table: str, parquet_path: Path) -> pd.DataFrame:
    if con is not None:
        return con.execute(f"SELECT * FROM {table}").df()
    return pd.read_parquet(parquet_path)


@st.cache_data
def load_gold_assets() -> dict:
    """Load pre-aggregated Gold tables from DuckDB warehouse (fallback: parquet)."""
    con = None
    if WAREHOUSE_DB.exists():
        import duckdb
        con = duckdb.connect(str(WAREHOUSE_DB), read_only=True)

    daily = _read_table(con, "gold.kpi_daily_performance", GOLD_DIR / "kpi_daily_performance.parquet")
    campaigns = _read_table(con, "gold.kpi_campaign_attribution", GOLD_DIR / "kpi_campaign_attribution.parquet")
    touchpoints = _read_table(con, "gold.kpi_touchpoint_funnel", GOLD_DIR / "kpi_touchpoint_funnel.parquet")
    ml_curve = _read_table(con, "gold.ml_threshold_curve", GOLD_DIR / "ml_threshold_curve.parquet")
    ml_fi = _read_table(con, "gold.ml_feature_importance", GOLD_DIR / "ml_feature_importance.parquet")
    ml_rec = _read_table(con, "gold.ml_campaign_recommendations", GOLD_DIR / "ml_campaign_recommendations.parquet")
    if con is not None:
        con.close()

    with open(GOLD_DIR / "ml_evaluation.json", "r", encoding="utf-8") as f:
        ml_eval = json.load(f)
    with open(SILVER_DIR / "quality_report.json", "r", encoding="utf-8") as f:
        quality = json.load(f)

    bench_path = GOLD_DIR / "engine_benchmark.json"
    bench = json.loads(bench_path.read_text(encoding="utf-8")) if bench_path.exists() else None

    return {
        "daily": daily,
        "campaigns": campaigns,
        "touchpoints": touchpoints,
        "ml_curve": ml_curve,
        "ml_fi": ml_fi,
        "ml_rec": ml_rec,
        "ml_eval": ml_eval,
        "quality": quality,
        "bench": bench,
    }


def main() -> None:
    st.set_page_config(
        page_title="Programmatic Ad Intelligence | Big Data & BI Portfolio",
        page_icon="ðŸ“Š",
        layout="wide",
    )

    if not (GOLD_DIR / "kpi_daily_performance.parquet").exists():
        st.error("Gold tables not found. Run `python -m src.pipeline.run` first.")
        st.stop()

    data = load_gold_assets()
    daily: pd.DataFrame = data["daily"]
    campaigns: pd.DataFrame = data["campaigns"]
    touchpoints: pd.DataFrame = data["touchpoints"]
    ml_curve: pd.DataFrame = data["ml_curve"]
    ml_fi: pd.DataFrame = data["ml_fi"]
    ml_rec: pd.DataFrame = data["ml_rec"]
    ml_eval: dict = data["ml_eval"]
    quality: dict = data["quality"]
    bench: dict | None = data["bench"]

    # Sidebar filters
    st.sidebar.header("Audience & Campaign Filters")
    day_min, day_max = int(daily["day_index"].min()), int(daily["day_index"].max())
    day_range = st.sidebar.slider("Traffic Day Window", day_min, day_max, (day_min, day_max))

    verticals = sorted(daily["vertical"].unique().tolist())
    sel_verticals = st.sidebar.multiselect("Vertical", verticals, default=verticals)

    channels = sorted(daily["channel"].unique().tolist())
    sel_channels = st.sidebar.multiselect("Channel", channels, default=channels)

    regions = sorted(daily["region"].unique().tolist())
    sel_regions = st.sidebar.multiselect("Region", regions, default=regions)

    st.sidebar.markdown("---")
    st.sidebar.caption(
        f"**Data Trust (Silver Audit):**\n"
        f"- Valid impressions: {quality['silver_rows']:,}\n"
        f"- Quarantined: {quality['quarantined_rows']:,}\n"
        f"- Campaign join coverage: {quality['campaign_row_coverage_pct']}%"
    )

    f_daily = daily[
        (daily["day_index"].between(day_range[0], day_range[1]))
        & (daily["vertical"].isin(sel_verticals))
        & (daily["channel"].isin(sel_channels))
        & (daily["region"].isin(sel_regions))
    ]
    f_cmp = campaigns[
        (campaigns["vertical"].isin(sel_verticals))
        & (campaigns["channel"].isin(sel_channels))
        & (campaigns["region"].isin(sel_regions))
    ]

    # Header
    st.title("Programmatic Advertising Intelligence: Multi-Touch Attribution & Bid Optimization")
    st.caption(
        "BST-CS4BD-08 Portfolio Â· 16.5M Criteo Ad Impressions (30-Day Live Traffic) Â· "
        "Medallion Lakehouse (DuckDB + Parquet) -> LightGBM Decision Engine -> Gold-Only BI"
    )

    # Top KPI Row (strict SUM / SUM semantic definitions)
    tot_imps = int(f_daily["impressions"].sum())
    tot_clicks = int(f_daily["clicks"].sum())
    tot_attr = int(f_daily["attributed_conversions"].sum())
    tot_cost = float(f_daily["total_cost"].sum())

    ctr_pct = (100.0 * tot_clicks / tot_imps) if tot_imps else 0.0
    attr_cvr_pct = (100.0 * tot_attr / tot_imps) if tot_imps else 0.0
    blended_cpa = (tot_cost / tot_attr) if tot_attr else 0.0
    opt = ml_eval["optimal_policy"]

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Impressions (Filtered)", f"{tot_imps:,}", f"CTR {ctr_pct:.2f}%")
    k2.metric("Attributed Conversions", f"{tot_attr:,}", f"CVR {attr_cvr_pct:.3f}%")
    k3.metric("Total Media Cost (Units)", f"{tot_cost:,.2f}")
    k4.metric("Blended CPA (SUM/SUM)", f"{blended_cpa:.4f}")
    k5.metric(
        "ML Selective Bidding Lift",
        f"-{opt['cpa_reduction_pct']}% CPA",
        f"ROAS {opt['baseline_all_roas']:.2f}x -> {opt['optimal_roas']:.2f}x",
    )

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Executive Overview",
            "2. Multi-Touch Attribution & Funnel",
            "3. ML Bid Policy & Action Plan",
            "4. Architecture, Quality & Benchmarks",
        ]
    )

    # --- TAB 1: EXECUTIVE OVERVIEW ---
    with tab1:
        by_day = (
            f_daily.groupby("day_index", as_index=False)[
                ["impressions", "clicks", "attributed_conversions", "total_cost"]
            ]
            .sum()
            .sort_values("day_index")
        )
        by_day["cpa"] = by_day["total_cost"] / by_day["attributed_conversions"].clip(lower=1)

        fig_trend = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.10,
            subplot_titles=(
                "Daily Attributed Conversions Across 30-Day Traffic Window",
                "Daily Blended CPA (Lower Is More Efficient)",
            ),
        )
        fig_trend.add_trace(
            go.Scatter(
                x=by_day["day_index"],
                y=by_day["attributed_conversions"],
                mode="lines+markers",
                name="Attributed Conversions",
                line=dict(color="#0f6e6e", width=2.5),
            ),
            row=1,
            col=1,
        )
        fig_trend.add_trace(
            go.Bar(
                x=by_day["day_index"],
                y=by_day["cpa"],
                name="Blended CPA",
                marker_color="#2b5a9e",
            ),
            row=2,
            col=1,
        )
        fig_trend.update_layout(height=470, showlegend=False, margin=dict(t=45, b=20))
        st.plotly_chart(fig_trend, use_container_width=True)

        c1, c2 = st.columns(2)
        with c1:
            by_ch = (
                f_daily.groupby("channel", as_index=False)[
                    ["impressions", "attributed_conversions", "total_cost"]
                ]
                .sum()
            )
            by_ch["cpa"] = by_ch["total_cost"] / by_ch["attributed_conversions"].clip(lower=1)
            by_ch = by_ch.sort_values("attributed_conversions", ascending=True)
            fig_ch = px.bar(
                by_ch,
                x="attributed_conversions",
                y="channel",
                orientation="h",
                color="cpa",
                color_continuous_scale="Teal_r",
                title="Channel Volume vs. CPA Efficiency",
                labels={"attributed_conversions": "Attributed Conversions", "channel": "", "cpa": "CPA"},
            )
            st.plotly_chart(fig_ch, use_container_width=True)

        with c2:
            by_vert = (
                f_daily.groupby("vertical", as_index=False)[
                    ["impressions", "clicks", "attributed_conversions", "total_cost"]
                ]
                .sum()
            )
            by_vert["ctr_pct"] = 100.0 * by_vert["clicks"] / by_vert["impressions"].clip(lower=1)
            by_vert["cpa"] = by_vert["total_cost"] / by_vert["attributed_conversions"].clip(lower=1)
            fig_vert = px.scatter(
                by_vert,
                x="ctr_pct",
                y="cpa",
                size="total_cost",
                color="vertical",
                title="Vertical Efficiency Matrix: CTR % vs. CPA (Bubble = Spend)",
                labels={"ctr_pct": "CTR (%)", "cpa": "Blended CPA (Lower = Better)"},
            )
            st.plotly_chart(fig_vert, use_container_width=True)

    # --- TAB 2: ATTRIBUTION & FUNNEL ---
    with tab2:
        st.subheader("Why Last-Click Misallocates Budget: Multi-Touch Attribution Comparison")
        attr_ch = (
            f_cmp.groupby("channel", as_index=False)[
                [
                    "first_touch_conversions",
                    "linear_touch_conversions",
                    "last_touch_conversions",
                    "criteo_attributed_conversions",
                ]
            ]
            .sum()
        )
        attr_melt = attr_ch.melt(
            id_vars="channel",
            var_name="attribution_model",
            value_name="credited_conversions",
        )
        model_labels = {
            "first_touch_conversions": "First-Touch",
            "linear_touch_conversions": "Linear Multi-Touch",
            "last_touch_conversions": "Last-Touch",
            "criteo_attributed_conversions": "Criteo Attributed",
        }
        attr_melt["attribution_model"] = attr_melt["attribution_model"].map(model_labels)
        fig_attr = px.bar(
            attr_melt,
            x="channel",
            y="credited_conversions",
            color="attribution_model",
            barmode="group",
            title="Conversion Credit Shifts Across Attribution Models by Channel",
            labels={"credited_conversions": "Credited Conversions", "channel": "Channel"},
        )
        st.plotly_chart(fig_attr, use_container_width=True)

        st.subheader("Touchpoint Depth & Click Recency Drive Conversion Rates")
        tp = touchpoints.groupby("touch_bucket", as_index=False)[
            ["impressions", "clicks", "attributed_conversions", "total_cost"]
        ].sum()
        tp["attr_cvr_pct"] = 100.0 * tp["attributed_conversions"] / tp["impressions"].clip(lower=1)
        tp["cpa"] = tp["total_cost"] / tp["attributed_conversions"].clip(lower=1)
        fig_tp = px.bar(
            tp.sort_values("touch_bucket"),
            x="touch_bucket",
            y="attr_cvr_pct",
            color="cpa",
            color_continuous_scale="Blues_r",
            title="Attributed Conversion Rate (%) by Prior Click Depth",
            labels={"touch_bucket": "Prior User Clicks", "attr_cvr_pct": "Attributed CVR (%)"},
        )
        st.plotly_chart(fig_tp, use_container_width=True)

    # --- TAB 3: ML BID OPTIMIZATION ---
    with tab3:
        m_base = ml_eval["baseline_lr"]
        m_lgb = ml_eval["lightgbm"]
        st.subheader("Out-of-Time Model Performance (Trained Days 0-20 -> Evaluated Days 21-29)")
        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("LightGBM ROC-AUC", f"{m_lgb['roc_auc']:.4f}", f"+{m_lgb['roc_auc'] - m_base['roc_auc']:.4f} vs LR")
        mc2.metric("LightGBM PR-AUC", f"{m_lgb['pr_auc']:.4f}", f"+{m_lgb['pr_auc'] - m_base['pr_auc']:.4f} vs LR")
        mc3.metric("Optimal Bid Share", f"Top {opt['bid_share_pct']}%", f"{opt['conversion_capture_pct']}% conversions kept")
        mc4.metric("Net Profit Lift", f"+{opt['net_profit_lift']:,.2f}", f"On {ml_eval['test_rows']:,} test impressions")

        c_left, c_right = st.columns(2)
        with c_left:
            fig_curve = make_subplots(
                rows=2,
                cols=1,
                shared_xaxes=True,
                vertical_spacing=0.12,
                subplot_titles=(
                    "Net Profit Across Selective Bid Coverage (%)",
                    "ROAS & Conversion Capture (%) Trade-Off",
                ),
            )
            fig_curve.add_trace(
                go.Scatter(
                    x=ml_curve["bid_share_pct"],
                    y=ml_curve["net_profit"],
                    mode="lines+markers",
                    name="Net Profit",
                    line=dict(color="#0f6e6e", width=2.5),
                ),
                row=1,
                col=1,
            )
            fig_curve.add_trace(
                go.Scatter(
                    x=ml_curve["bid_share_pct"],
                    y=ml_curve["conversion_capture_pct"],
                    mode="lines+markers",
                    name="Conversions Captured %",
                    line=dict(color="#2b5a9e", width=2.5),
                ),
                row=2,
                col=1,
            )
            fig_curve.update_xaxes(title_text="Top K% Highest Expected-ROAS Impressions Bid On", row=2, col=1)
            fig_curve.update_layout(height=460, margin=dict(t=45, b=30))
            st.plotly_chart(fig_curve, use_container_width=True)

        with c_right:
            top_fi = ml_fi.head(12).sort_values("importance", ascending=True)
            fig_fi = px.bar(
                top_fi,
                x="importance",
                y="feature",
                orientation="h",
                title="Top 12 LightGBM Conversion Drivers (Split Importance)",
                labels={"importance": "Importance", "feature": ""},
                color_discrete_sequence=["#0f6e6e"],
            )
            fig_fi.update_layout(height=460)
            st.plotly_chart(fig_fi, use_container_width=True)

        st.subheader("Automated Campaign Budget Recommendations (Out-of-Time Days 21-29)")
        rec_filtered = ml_rec[
            (ml_rec["vertical"].isin(sel_verticals))
            & (ml_rec["channel"].isin(sel_channels))
            & (ml_rec["region"].isin(sel_regions))
        ].sort_values("test_cost", ascending=False)
        st.dataframe(
            rec_filtered[
                [
                    "campaign_id",
                    "campaign_name",
                    "vertical",
                    "channel",
                    "tier",
                    "test_impressions",
                    "test_cost",
                    "actual_conversions",
                    "predicted_conversions",
                    "predicted_roas",
                    "recommended_action",
                ]
            ].head(100),
            use_container_width=True,
        )

    # --- TAB 4: ARCHITECTURE, QUALITY & BENCHMARKS ---
    with tab4:
        st.subheader("Medallion Quality Audit & Join-Key Coverage")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Rows Ingested", f"{quality['raw_rows']:,}")
        q2.metric("Quarantined Rows", f"{quality['quarantined_rows']:,}")
        q3.metric("Duplicates Removed", f"{quality['duplicate_rows_removed']:,}")
        q4.metric(
            "Campaign Join Coverage",
            f"{quality['campaign_row_coverage_pct']}% rows",
            f"{quality['campaign_keys_matched']}/{quality['campaign_keys_total']} keys",
        )

        st.json({"quarantine_by_reason": quality["quarantine_by_reason"], "top_unmatched_campaigns": quality["top_unmatched_campaigns"]})

        if bench:
            st.subheader("Storage Compression & Engine Query Benchmark (Same Aggregation Query)")
            b_df = pd.DataFrame(bench["timings"])
            fig_bench = px.bar(
                b_df.sort_values("seconds"),
                x="seconds",
                y="engine",
                orientation="h",
                text="seconds",
                title=(
                    f"Parquet ZSTD ({bench['storage']['silver_parquet_zstd_mb']} MB) vs. "
                    f"Raw TSV.gz ({bench['storage']['raw_tsv_gz_mb']} MB) Query Latency"
                ),
                labels={"seconds": "Execution Time (s)", "engine": ""},
                color_discrete_sequence=["#2b5a9e"],
            )
            st.plotly_chart(fig_bench, use_container_width=True)


if __name__ == "__main__":
    main()

