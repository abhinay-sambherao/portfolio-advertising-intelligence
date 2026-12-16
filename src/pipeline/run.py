"""Single-command end-to-end pipeline entrypoint: Bronze -> Silver -> Gold -> ML -> Benchmark."""

from __future__ import annotations

import argparse
import time

from .benchmark_engines import run_benchmark
from .bronze_to_silver import run_bronze_to_silver
from .download_data import main as run_download
from .load_warehouse import run_load_warehouse
from .silver_to_gold import run_silver_to_gold
from .train_ml import run_train_ml


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Programmatic Ad Intelligence pipeline end to end.")
    parser.add_argument(
        "--skip-benchmark",
        action="store_true",
        help="Skip engine comparison benchmark step.",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    print("=== [1/5] Bronze: Download & Multi-Source Staging ===")
    run_download()

    print("=== [2/5] Silver: Validation, Quarantine & Quality Report ===")
    run_bronze_to_silver()

    print("=== [3/5] Gold: Star Schema & Multi-Touch Attribution ===")
    run_silver_to_gold()

    print("=== [4/5] ML: Out-of-Time LightGBM & ROAS Threshold Policy ===")
    run_train_ml()

    if not args.skip_benchmark:
        print("=== [5/6] Benchmark: Storage & Query Engine Latency ===")
        run_benchmark()

    print("=== [6/6] Warehouse: Load DuckDB database tables ===")
    run_load_warehouse()

    print(f"=== Pipeline complete in {time.perf_counter() - t0:.2f}s ===")


if __name__ == "__main__":
    main()
