# Advertising Intelligence - Big Data & BI Portfolio (`BST-CS4BD-08`)

**Student:** Abhinay Sambherao (100008187)  
**Course:** BST-CS4BD-08 ? Big Data & Business Intelligence

End-to-end Big Data & BI project combining **16.47M real ad-impression records** (Criteo Attribution Modeling for Bidding) with semi-structured campaign-policy JSONL and a placement taxonomy to deliver multi-touch attribution BI and a selective bidding decision model.

## Cloud Demo (presentation)
- **Live frontend (Netlify):** https://bdbi-portfolio.abhiinayy.in/
- **Live API (AWS Lambda + API Gateway):** https://sh41uv2awe.execute-api.eu-north-1.amazonaws.com/api/health
- **Cloud database:** AWS RDS PostgreSQL (Gold serving tables)
- **Storage:** AWS S3 (project data/artifacts)

The presentation demo runs on the cloud deployment (Netlify + AWS). The repository also contains the full reproducible data pipeline and tests.

## What This Project Does
- Builds a reproducible **Bronze -> Silver/Quarantine -> Gold** medallion pipeline.
- Integrates **3 sources** (gzipped TSV + nested JSONL + CSV lookup) with join-coverage auditing.
- Produces a **Gold star schema** and BI KPIs with strict `SUM/SUM` metric semantics.
- Compares **First-Touch / Linear / Last-Touch / Criteo-attributed** conversion credit.
- Trains a **leak-free out-of-time LightGBM** bidding model and converts scores into a budget/ROAS action policy.
- Serves Gold metrics via **FastAPI** (AWS Lambda) to a **Netlify frontend**; includes automated `pytest` quality gates.

## Architecture (cloud)
`Bronze (TSV.gz + JSONL + CSV) -> Silver/Quarantine (validated Parquet) -> Gold (star schema + KPIs + ML) -> PostgreSQL (RDS) -> FastAPI (Lambda/API Gateway) -> Netlify frontend`

## Observed Results (current run)
- **Scale & Quality:** `16,468,027` raw impressions (`6,142,256` users, `675` campaigns) -> `480.46 MB` Silver ZSTD Parquet; `99.9354%` row / `97.48%` key campaign-coverage; `100%` placement coverage; `0` quarantined, `0` deduped.
- **Engine Benchmark (full 16.5M-row campaign aggregation):** DuckDB (Parquet) **0.317 s** vs pandas (4-col Parquet) **1.184 s** vs DuckDB (raw `.tsv.gz`) **12.662 s**.
- **Out-of-Time ML (Days 0-20 train -> Days 21-29 test, no leakage):** LightGBM **ROC-AUC 0.8741 / PR-AUC 0.2324** (LogReg **0.8200 / 0.1414**). Top-50% expected-ROAS policy captures **73.49%** conversions on **24.93%** spend (**-66.08% CPA**, **ROAS 1.15x -> 3.39x**).

## Reproduce (pipeline + tests)
```powershell
pip install -r requirements.txt

# 1) Run full Bronze -> Silver/Quarantine -> Gold -> ML -> Benchmark pipeline
python -m src.pipeline.run

# 2) Run automated data-quality & reconciliation tests
python -m pytest -v
```

Optional local API run (reads local warehouse): `pip install -r backend/requirements.txt` then `python backend/start.py`. Cloud demo runs on AWS (RDS + Lambda/API Gateway) + Netlify.

## Repository Layout
```text
.
|-- backend/                         # FastAPI app (local + Lambda handler)
|-- dashboard/app.py                 # Optional local Streamlit dashboard
|-- data/                            # bronze/silver/quarantine/gold (payloads git-ignored)
|-- db/schema.sql                    # PostgreSQL serving schema
|-- docs/                            # documentation
|-- frontend/                        # static frontend (Netlify)
|-- infra/                           # AWS SAM template/config
|-- scripts/load_duckdb_to_postgres.py
|-- src/pipeline/                    # Bronze/Silver/Gold/ML pipeline
|-- tests/test_pipeline.py           # automated quality/reconciliation tests
`-- README.md
```

## Documentation
Start here: **[docs/README.md](docs/README.md)**.

- [Proposal](docs/PROPOSAL.md)
- [Technical Report](docs/REPORT.md)
- [Pipeline & Architecture](docs/PIPELINE.md)
- [Data Dictionary](docs/DATA_DICTIONARY.md)
- [Dashboard Guide](docs/DASHBOARD.md)
- [Schema & API](docs/SCHEMA_AND_API.md)
- [Architecture & Deployment](docs/ARCHITECTURE_AND_DEPLOYMENT.md)
- [Testing & Reproducibility](docs/TESTING_AND_REPRODUCIBILITY.md)
- [Governance, GDPR & AI Ethics](docs/GOVERNANCE_ETHICS.md)
- [Presentation Q&A](docs/PRESENTATION_QA.md)
- [ADR 0001 - Storage & Engine](docs/adr/0001-storage-and-engine.md) | [ADR 0002 - Attribution & KPIs](docs/adr/0002-attribution-and-kpis.md)

## Data & Licensing
- Primary dataset: Criteo Attribution Modeling for Bidding (`criteo/criteo-attribution-dataset`, CC-BY-NC-SA-4.0, anonymized). Raw data is downloaded at runtime and not committed.
- `campaign_metadata.jsonl` and `placement_taxonomy.csv` are deterministic, simulated config tables generated from observed IDs to demonstrate multi-source integration and data-quality handling.

## Notes
- Metrics use additive Gold numerators/denominators (`SUM/SUM`) to avoid ratio-of-averages errors.
- ML uses impression-time, non-leaky features with a temporal out-of-time split.

## Submission / Public Repo
- Raw working repository can remain private. The public submission repository contains the clean presentation/demo version.
- Do not publish secrets (`.env`, DB URLs/passwords, AWS keys) or local data artifacts (`data/warehouse.duckdb`, downloaded raw/curated data).
