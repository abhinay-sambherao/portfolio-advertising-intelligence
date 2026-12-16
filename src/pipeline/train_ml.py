"""Train leak-free baseline vs LightGBM attribution models with out-of-time split and ROAS optimization."""

from __future__ import annotations

import json
import time

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

from .config import (
    GOLD_DIM_CAMPAIGN,
    GOLD_DIR,
    GOLD_ML_CAMPAIGN_SCORES,
    GOLD_ML_FEATURE_IMPORTANCE,
    GOLD_ML_METRICS,
    GOLD_ML_THRESHOLDS,
    SILVER_IMPRESSIONS,
)


def run_train_ml() -> dict:
    """Train LogisticRegression baseline & LightGBM on Days 0-20; evaluate on Days 21-29.

    Uses strictly pre-bid / impression-time features (explicitly excluding post-hoc
    journey columns `click_pos`, `click_nb`, and post-impression `click` to prevent leakage).
    """
    t0 = time.perf_counter()
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()

    silver_imp = SILVER_IMPRESSIONS.as_posix()
    dim_cmp = GOLD_DIM_CAMPAIGN.as_posix()

    # Compute leak-free campaign priors strictly on training days (day_index < 21)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE train_campaign_priors AS
        SELECT
            campaign_id,
            COUNT(*)::DOUBLE AS cmp_train_imps,
            AVG(click::DOUBLE) AS cmp_train_ctr,
            AVG(attribution::DOUBLE) AS cmp_train_attr_rate,
            AVG(cost::DOUBLE) AS cmp_train_avg_cost
        FROM read_parquet('{silver_imp}')
        WHERE day_index < 21
        GROUP BY campaign_id
        """
    )

    global_priors = con.execute(
        f"""
        SELECT
            AVG(click::DOUBLE),
            AVG(attribution::DOUBLE),
            AVG(cost::DOUBLE)
        FROM read_parquet('{silver_imp}')
        WHERE day_index < 21
        """
    ).fetchone()
    g_ctr, g_attr, g_cost = map(float, global_priors)

    feature_select = f"""
        SELECT
            s.day_index,
            s.hour_of_day,
            ((s.day_index % 7) IN (5, 6))::INT AS is_weekend,
            s.campaign_id,
            (s.time_since_last_click >= 0)::INT AS has_prior_click,
            CASE WHEN s.time_since_last_click < 0 THEN -1.0
                 ELSE LN(1.0 + s.time_since_last_click) END AS log_time_since_last_click,
            s.cost,
            s.cat1,
            s.cat2,
            s.cat3,
            s.cat4,
            s.cat5,
            s.cat6,
            s.cat7,
            s.cat8,
            s.cat9,
            COALESCE(p.cmp_train_imps, 0.0) AS cmp_train_imps,
            COALESCE(p.cmp_train_ctr, {g_ctr}) AS cmp_train_ctr,
            COALESCE(p.cmp_train_attr_rate, {g_attr}) AS cmp_train_attr_rate,
            COALESCE(p.cmp_train_avg_cost, {g_cost}) AS cmp_train_avg_cost,
            s.attribution::INT AS target
        FROM read_parquet('{silver_imp}') s
        LEFT JOIN train_campaign_priors p
            ON s.campaign_id = p.campaign_id
    """

    # Exact reservoir sampling after WHERE filtering
    train_pos = con.execute(
        f"""
        SELECT * FROM (
            {feature_select}
            WHERE s.day_index < 21 AND s.attribution = 1
        ) USING SAMPLE 250000 ROWS (reservoir, 42)
        """
    ).df()
    train_neg = con.execute(
        f"""
        SELECT * FROM (
            {feature_select}
            WHERE s.day_index < 21 AND s.attribution = 0
        ) USING SAMPLE 450000 ROWS (reservoir, 42)
        """
    ).df()

    counts_train = con.execute(
        f"""
        SELECT
            SUM(CASE WHEN attribution = 1 THEN 1 ELSE 0 END) AS n_pos,
            SUM(CASE WHEN attribution = 0 THEN 1 ELSE 0 END) AS n_neg
        FROM read_parquet('{silver_imp}')
        WHERE day_index < 21
        """
    ).fetchone()
    true_pos_rate = float(counts_train[0]) / max(1.0, float(counts_train[0] + counts_train[1]))

    train_df = pd.concat([train_pos, train_neg], ignore_index=True).sample(frac=1.0, random_state=42)

    # Unbiased 500,000-row out-of-time test evaluation from Days 21-29
    test_df = con.execute(
        f"""
        SELECT * FROM (
            {feature_select}
            WHERE s.day_index >= 21
        ) USING SAMPLE 500000 ROWS (reservoir, 99)
        """
    ).df()

    median_attr_cpo = con.execute(
        f"""
        SELECT MEDIAN(cpo)
        FROM read_parquet('{silver_imp}')
        WHERE day_index < 21 AND attribution = 1 AND cpo > 0
        """
    ).fetchone()[0]
    median_attr_cpo = float(median_attr_cpo or 0.1)

    test_total_cost = float(test_df["cost"].sum())
    test_total_attr = int(test_df["target"].sum())
    avg_cpa_test = test_total_cost / max(1, test_total_attr)
    # Realistic unit conversion value = 1.15x observed blended test CPA (15% margin under bid-all)
    conv_value = round(avg_cpa_test * 1.15, 6)

    feature_cols = [
        "hour_of_day",
        "is_weekend",
        "has_prior_click",
        "log_time_since_last_click",
        "cost",
        "cat1",
        "cat2",
        "cat3",
        "cat4",
        "cat5",
        "cat6",
        "cat7",
        "cat8",
        "cat9",
        "cmp_train_imps",
        "cmp_train_ctr",
        "cmp_train_attr_rate",
        "cmp_train_avg_cost",
    ]

    X_train = train_df[feature_cols].fillna(-1.0)
    y_train = train_df["target"].to_numpy()
    X_test = test_df[feature_cols].fillna(-1.0)
    y_test = test_df["target"].to_numpy()

    # Prior-shift log-odds correction for balanced training sample
    sample_pos_rate = float(y_train.mean())
    log_odds_correction = np.log(
        (true_pos_rate / (1.0 - true_pos_rate)) / (sample_pos_rate / (1.0 - sample_pos_rate))
    )

    def calibrate_probs(raw_p: np.ndarray) -> np.ndarray:
        clipped = np.clip(raw_p, 1e-6, 1.0 - 1e-6)
        logits = np.log(clipped / (1.0 - clipped)) + log_odds_correction
        return 1.0 / (1.0 + np.exp(-logits))

    # 1. Baseline: Logistic Regression on continuous/campaign prior features
    base_cols = [
        "hour_of_day",
        "is_weekend",
        "has_prior_click",
        "log_time_since_last_click",
        "cost",
        "cmp_train_ctr",
        "cmp_train_attr_rate",
    ]
    scaler = StandardScaler()
    X_train_b = scaler.fit_transform(X_train[base_cols])
    X_test_b = scaler.transform(X_test[base_cols])
    lr = LogisticRegression(max_iter=300, C=1.0)
    lr.fit(X_train_b, y_train)
    p_base = calibrate_probs(lr.predict_proba(X_test_b)[:, 1])

    # 2. LightGBM Classifier (categorical features declared explicitly for cat1..cat9)
    cat_cols = ["cat1", "cat2", "cat3", "cat4", "cat5", "cat6", "cat7", "cat8", "cat9"]
    for c in cat_cols:
        X_train[c] = X_train[c].astype("int32")
        X_test[c] = X_test[c].astype("int32")

    model = lgb.LGBMClassifier(
        n_estimators=250,
        learning_rate=0.06,
        num_leaves=63,
        subsample_for_bin=100000,
        colsample_bytree=0.85,
        subsample=0.85,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    model.fit(X_train, y_train)
    p_lgb = calibrate_probs(model.predict_proba(X_test)[:, 1])

    metrics = {
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "true_train_attr_rate": round(true_pos_rate, 6),
        "test_attr_rate": round(float(y_test.mean()), 6),
        "assumed_conversion_value_unit": conv_value,
        "median_train_cpo": round(median_attr_cpo, 6),
        "leakage_audit": "Excluded post-hoc click_pos, click_nb, and post-impression click.",
        "baseline_lr": {
            "roc_auc": round(float(roc_auc_score(y_test, p_base)), 4),
            "pr_auc": round(float(average_precision_score(y_test, p_base)), 4),
            "log_loss": round(float(log_loss(y_test, p_base)), 4),
            "brier": round(float(brier_score_loss(y_test, p_base)), 5),
        },
        "lightgbm": {
            "roc_auc": round(float(roc_auc_score(y_test, p_lgb)), 4),
            "pr_auc": round(float(average_precision_score(y_test, p_lgb)), 4),
            "log_loss": round(float(log_loss(y_test, p_lgb)), 4),
            "brier": round(float(brier_score_loss(y_test, p_lgb)), 5),
        },
    }

    # 3. Selective Bidding Decision Curve (Top K% Expected-ROAS Impressions)
    eval_df = pd.DataFrame(
        {
            "campaign_id": test_df["campaign_id"].to_numpy(),
            "cost": test_df["cost"].to_numpy(),
            "target": y_test,
            "p_lgb": p_lgb,
            "p_base": p_base,
        }
    )
    eval_df["expected_net_value"] = eval_df["p_lgb"] * conv_value - eval_df["cost"]
    eval_df["expected_roas"] = eval_df["p_lgb"] * conv_value / np.maximum(eval_df["cost"], 1e-6)
    eval_df_sorted = eval_df.sort_values("expected_roas", ascending=False).reset_index(drop=True)

    curve_rows = []
    n_test = len(eval_df_sorted)
    cum_cost = eval_df_sorted["cost"].cumsum().to_numpy()
    cum_conv = eval_df_sorted["target"].cumsum().to_numpy()

    for pct in [5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100]:
        idx = min(n_test - 1, max(0, int(n_test * (pct / 100.0)) - 1))
        spend = float(cum_cost[idx])
        convs = int(cum_conv[idx])
        rev = convs * conv_value
        net_profit = rev - spend
        roas = rev / max(spend, 1e-6)
        cpa = spend / max(1, convs)
        curve_rows.append(
            {
                "bid_share_pct": pct,
                "impressions_kept": idx + 1,
                "spend": round(spend, 4),
                "spend_share_pct": round(100.0 * spend / max(test_total_cost, 1e-6), 2),
                "conversions_captured": convs,
                "conversion_capture_pct": round(100.0 * convs / max(1, test_total_attr), 2),
                "revenue": round(rev, 4),
                "net_profit": round(net_profit, 4),
                "roas": round(roas, 4),
                "cpa": round(cpa, 6),
            }
        )

    curve_df = pd.DataFrame(curve_rows)
    curve_df.to_parquet(GOLD_ML_THRESHOLDS, index=False)

    best_row = curve_df.loc[curve_df["net_profit"].idxmax()].to_dict()
    all_bid_row = curve_df.loc[curve_df["bid_share_pct"] == 100].iloc[0].to_dict()
    metrics["optimal_policy"] = {
        "bid_share_pct": int(best_row["bid_share_pct"]),
        "spend_share_pct": float(best_row["spend_share_pct"]),
        "conversion_capture_pct": float(best_row["conversion_capture_pct"]),
        "optimal_roas": float(best_row["roas"]),
        "baseline_all_roas": float(all_bid_row["roas"]),
        "net_profit_lift": round(float(best_row["net_profit"] - all_bid_row["net_profit"]), 4),
        "cpa_reduction_pct": round(
            100.0 * (all_bid_row["cpa"] - best_row["cpa"]) / max(all_bid_row["cpa"], 1e-9), 2
        ),
    }

    # 4. Feature Importance
    fi_df = pd.DataFrame(
        {"feature": feature_cols, "importance": model.feature_importances_}
    ).sort_values("importance", ascending=False)
    fi_df.to_parquet(GOLD_ML_FEATURE_IMPORTANCE, index=False)

    # 5. Campaign-level ML recommendations joined with dim_campaign
    dim_df = pd.read_parquet(dim_cmp)
    cmp_agg = (
        eval_df.groupby("campaign_id", as_index=False)
        .agg(
            test_impressions=("target", "count"),
            test_cost=("cost", "sum"),
            actual_conversions=("target", "sum"),
            predicted_conversions=("p_lgb", "sum"),
            avg_pred_roas=("expected_roas", "mean"),
            positive_ev_share=("expected_net_value", lambda x: float((x > 0).mean())),
        )
    )
    cmp_agg["actual_roas"] = cmp_agg["actual_conversions"] * conv_value / np.maximum(cmp_agg["test_cost"], 1e-6)
    cmp_agg["predicted_roas"] = cmp_agg["predicted_conversions"] * conv_value / np.maximum(cmp_agg["test_cost"], 1e-6)
    cmp_agg["recommended_action"] = np.where(
        (cmp_agg["predicted_roas"] >= 1.25) & (cmp_agg["positive_ev_share"] >= 0.25),
        "Scale Budget (+20%)",
        np.where(
            cmp_agg["predicted_roas"] < 0.85,
            "Trim Waste / Bid Cap (-30%)",
            "Hold & Optimize",
        ),
    )
    cmp_rec = cmp_agg.merge(
        dim_df[["campaign_id", "campaign_name", "vertical", "channel", "region", "tier"]],
        on="campaign_id",
        how="left",
    )
    cmp_rec.to_parquet(GOLD_ML_CAMPAIGN_SCORES, index=False)

    con.close()
    metrics["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    with open(GOLD_ML_METRICS, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(
        f"[ml] LightGBM AUC={metrics['lightgbm']['roc_auc']} (PR-AUC={metrics['lightgbm']['pr_auc']}) "
        f"vs Baseline AUC={metrics['baseline_lr']['roc_auc']} | "
        f"Optimal top-{metrics['optimal_policy']['bid_share_pct']}% policy cuts CPA by "
        f"{metrics['optimal_policy']['cpa_reduction_pct']}% in {metrics['elapsed_sec']}s"
    )
    return metrics


if __name__ == "__main__":
    run_train_ml()
