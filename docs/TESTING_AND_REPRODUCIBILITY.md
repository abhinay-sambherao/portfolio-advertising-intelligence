# Testing & Reproducibility

## Prerequisites
- Python 3.10+ (tested with 3.10)
- Windows PowerShell / any OS with Python
- Dependencies: `pip install -r requirements.txt`

## Reproduce End-to-End
```powershell
pip install -r requirements.txt
python -m src.pipeline.run        # downloads data (first run), builds Silver/Gold/ML/benchmark
python -m pytest -v               # run quality/reconciliation tests
python -m streamlit run dashboard/app.py
```
To skip the benchmark step: `python -m src.pipeline.run --skip-benchmark`.

## Automated Tests (`tests/test_pipeline.py`)
Tests run against produced artifacts (run the pipeline first).

| Test | What it verifies |
|---|---|
| `test_quality_report_exists_and_clean` | `quality_report.json` exists; raw rows > 1M; row conservation `silver + quarantined + deduped == raw`; campaign coverage 90-100%; placement coverage 100%. |
| `test_silver_has_no_negative_costs_or_null_keys` | No null `uid/campaign_id`, no negative `ts_sec/cost/cpo` in Silver. |
| `test_silver_to_gold_reconciliation` | Exact equality of impression/click/attribution counts and cost (float-tolerant) between Silver and Gold daily/campaign tables. |
| `test_ml_artifacts_valid_and_beats_baseline` | ML eval exists; LightGBM ROC-AUC > Logistic Regression; optimal policy CPA reduction > 0; threshold curve has >5 points and includes 100% bid share. |

## Data Quality Gates (pipeline)
- Explicit quarantine reasons: `MISSING_KEY`, `NEGATIVE_TIMESTAMP`, `NEGATIVE_COST`, `CONVERSION_BEFORE_IMPRESSION`, `INVALID_BINARY_FLAG`.
- Composite-key deduplication before Silver write.
- Join-coverage audit for campaign JSONL and placement taxonomy (reported in `quality_report.json`).
- Silver/Gold metric reconciliation (tested).

## Determinism & Reproducibility Notes
- Source B/C generation uses a fixed RNG seed (`42`).
- ML reservoir sampling uses fixed seed (`42`) and fixed split (`day_index < 21` train / `>=21` test).
- DuckDB runs with `preserve_insertion_order=false` and explicit temp spill directories; row order is not guaranteed, but aggregates/metrics are.
- Raw Criteo data is downloaded from the pinned Hugging Face dataset URL recorded in `src/pipeline/config.py`.

## Observed Reference Results (current run)
- Raw/Silver rows: 16,468,027; quarantined: 0; deduped: 0; users: 6,142,256; campaigns: 675.
- Coverage: campaign rows 99.9354% / keys 97.48% (658/675); placement 100%.
- Storage: raw TSV.gz 653.02 MB -> Silver Parquet ZSTD 480.46 MB.
- Benchmark: DuckDB Parquet 0.317s; DuckDB raw TSV.gz 12.662s; pandas 1.184s.
- ML (test 500k, Days 21-29): LightGBM ROC-AUC 0.8741 / PR-AUC 0.2324 (LR 0.8200/0.1414); top-50% bid share captures 73.49% conversions on 24.93% spend, CPA -66.08%, ROAS 1.15x -> 3.39x.
- Tests: `4 passed`.
