"""Benchmark storage formats (TSV.gz vs Parquet) and query engines (DuckDB vs pandas vs optional PySpark)."""

from __future__ import annotations

import importlib.util
import json
import time

import duckdb
import pandas as pd

from .config import CRITEO_RAW_FILE, GOLD_BENCHMARK_FILE, GOLD_DIR, SILVER_IMPRESSIONS


def run_benchmark() -> dict:
    """Measure storage footprint and execution latency on the same aggregation query."""
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    silver_imp = SILVER_IMPRESSIONS.as_posix()
    raw_tsv = CRITEO_RAW_FILE.as_posix()

    results: dict = {
        "storage": {
            "raw_tsv_gz_mb": round(CRITEO_RAW_FILE.stat().st_size / 1e6, 2),
            "silver_parquet_zstd_mb": round(SILVER_IMPRESSIONS.stat().st_size / 1e6, 2),
        },
        "timings": [],
    }

    # 1. DuckDB on Parquet (full dataset, column-pruned)
    con = duckdb.connect()
    t0 = time.perf_counter()
    res_duck = con.execute(
        f"""
        SELECT campaign_id, COUNT(*) AS imps, SUM(click) AS clicks, SUM(attribution) AS attrs, SUM(cost) AS cost
        FROM read_parquet('{silver_imp}')
        GROUP BY campaign_id
        """
    ).fetchall()
    t_duck = round(time.perf_counter() - t0, 3)
    results["timings"].append(
        {"engine": "DuckDB (Parquet, full 16.5M rows)", "seconds": t_duck, "groups": len(res_duck)}
    )

    # 2. DuckDB on raw TSV.gz (full dataset, gzipped text scan)
    t0 = time.perf_counter()
    res_tsv = con.execute(
        f"""
        SELECT campaign, COUNT(*) AS imps, SUM(click) AS clicks, SUM(attribution) AS attrs, SUM(cost) AS cost
        FROM read_csv('{raw_tsv}', delim='\\t', header=true, compression='gzip', auto_detect=true)
        GROUP BY campaign
        """
    ).fetchall()
    t_tsv = round(time.perf_counter() - t0, 3)
    results["timings"].append(
        {"engine": "DuckDB (raw TSV.gz, full 16.5M rows)", "seconds": t_tsv, "groups": len(res_tsv)}
    )
    con.close()

    # 3. pandas on Parquet (column-pruned vs full memory footprint note)
    t0 = time.perf_counter()
    pdf = pd.read_parquet(
        SILVER_IMPRESSIONS, columns=["campaign_id", "click", "attribution", "cost"]
    )
    res_pd = pdf.groupby("campaign_id", as_index=False).agg(
        imps=("click", "count"),
        clicks=("click", "sum"),
        attrs=("attribution", "sum"),
        cost=("cost", "sum"),
    )
    t_pd = round(time.perf_counter() - t0, 3)
    del pdf
    results["timings"].append(
        {"engine": "pandas (Parquet, 4-column read)", "seconds": t_pd, "groups": len(res_pd)}
    )

    # 4. Optional PySpark local mode if installed
    if importlib.util.find_spec("pyspark") is not None:
        from pyspark.sql import SparkSession
        from pyspark.sql import functions as F

        t0 = time.perf_counter()
        spark = (
            SparkSession.builder.master("local[*]")
            .appName("AdAttributionBenchmark")
            .config("spark.driver.memory", "4g")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("ERROR")
        sdf = spark.read.parquet(str(SILVER_IMPRESSIONS))
        res_sp = (
            sdf.groupBy("campaign_id")
            .agg(
                F.count("*").alias("imps"),
                F.sum("click").alias("clicks"),
                F.sum("attribution").alias("attrs"),
                F.sum("cost").alias("cost"),
            )
            .collect()
        )
        t_sp = round(time.perf_counter() - t0, 3)
        spark.stop()
        results["timings"].append(
            {"engine": "PySpark local[*] (incl. JVM startup)", "seconds": t_sp, "groups": len(res_sp)}
        )

    with open(GOLD_BENCHMARK_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("[benchmark]", results["timings"])
    return results


if __name__ == "__main__":
    run_benchmark()
