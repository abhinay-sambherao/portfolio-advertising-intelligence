# ADR 0001: Storage Format and Processing Engine (Parquet + DuckDB vs. PySpark)

## Status
Accepted (2026-12-11)

## Context
The Criteo Attribution dataset contains ~16.5 million ad impression rows (~653 MB gzipped TSV; >2.4 GB uncompressed text) across 22 columns. We run locally in Python/VS Code on a single workstation with 16+ GB RAM and Java 17 installed, and need fast iterative development for Silver cleaning, Gold star-schema aggregation, ML feature extraction, and interactive BI.

## Options Considered
1. **pandas on raw `.tsv.gz`:** Requires >4–6 GB RAM just to parse and hold object/int64 columns in memory; slow single-threaded gzip/text parsing.
2. **PySpark local cluster (`local[*]`):** Excellent for distributed scale-out (>200 GB across multiple nodes), but incurs JVM startup overhead and shuffle serialization cost on a single machine for a ~2.4 GB dataset.
3. **DuckDB + ZSTD-compressed Apache Parquet:** Vectorized, out-of-core columnar execution on a single machine with spill-to-disk support, zero JVM overhead, and native SQL window/aggregation pushdown.

## Decision
Use **DuckDB + Apache Parquet (ZSTD compression)** as the primary Bronze -> Silver -> Gold engine, and retain a **PySpark/pandas/DuckDB engine benchmark** (`src/pipeline/benchmark_engines.py`) to demonstrate scale-out awareness empirically.

## Consequences
- **Positive:** Sub-second Gold queries, out-of-core safety via `temp_directory` spill, ~5x+ storage savings vs. raw text, and zero cluster provisioning friction.
- **Negative / Scale-Out Trigger:** If volume grows beyond a single node (>200 GB / multi-year cross-region ad logs), the SQL/Parquet Silver-to-Gold layer ports directly to **PySpark / Delta Lake** on Databricks or EMR without changing the dimensional model.
