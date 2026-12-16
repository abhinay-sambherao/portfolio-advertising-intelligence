# Presentation Q&A (BST-CS4BD-08)

**Student:** Abhinay Sambherao (100008187)  
**Project:** Advertising Intelligence (Big Data & BI)  
**Live demo (cloud):** https://bdbi-portfolio.abhiinayy.in/  
**API health:** https://sh41uv2awe.execute-api.eu-north-1.amazonaws.com/api/health  
**Public repo (submission):** https://github.com/abhinay-sambherao/portfolio-advertising-intelligence

> Note: The Netlify frontend is connected to the live cloud API. The working/private repo contains development work; the public repo is the clean submission copy.

## 10?20 minute demo flow
1. **Overview (2?3 min)** ? Stakeholder, problem, decision, outcome, dataset scale (16.47M impressions, 675 campaigns, 6.14M users).
2. **Dashboard (6?8 min)** ? Apply filters (vertical/channel/region), explain KPI cards, daily trend, attribution comparison (lift vs last-touch), recommendation table. Use ?Clear filters? to reset.
3. **Architecture (4?6 min)** ? End-to-end workflow, Bronze/Silver/Gold pipeline, quality gates, star schema, API contract, AWS deployment.
4. **Results (4?6 min)** ? Quality audit, benchmark, attribution/model impact, governance, limitations, lessons learned, next steps.
5. **Repo/evidence (2 min)** ? README, schema, pipeline code, tests, ADRs, live API health.

---

## 1) Business / Problem

### Q: What is the business problem?
**A:** Marketing teams spend money on ad impressions but cannot easily see which campaigns/channels create efficient conversions. The data is large (16.47M rows) and conversion paths are multi-touch, so spreadsheet reporting and last-click reporting lead to poor budget decisions.

### Q: Who is the stakeholder?
**A:** A Performance Marketing / Growth Lead responsible for campaign budget allocation, channel mix, and bidding efficiency.

### Q: What exact decision does this project support?
**A:** Which campaigns should receive more/less budget, which channels are undervalued by last-click attribution, and which impressions should be prioritized for bidding based on expected conversion value/ROAS.

### Q: Why not use Excel or a simple dashboard on the raw file?
**A:** The raw dataset has 16.47M impression rows, which is beyond practical spreadsheet analysis. The project uses a validated pipeline, aggregated Gold tables, and a serving API so metrics are reproducible, auditable, and fast.

### Q: What is the main KPI?
**A:** CPA (cost per attributed conversion) is the primary efficiency KPI, supported by impressions, clicks, CTR, attributed conversions, CVR, and ROAS.

### Q: Is this a real case study outcome?
**A:** Partially. The 16.47M impressions are from the real anonymized Criteo Attribution Modeling dataset. The campaign metadata and placement taxonomy are deterministic demo configuration tables generated for integration/quality demonstration. The reported model/CPA/ROAS outcomes are computed by this project?s pipeline and out-of-time evaluation on that data, not from a real client deployment.

---

## 2) Data / Sources

### Q: What datasets/sources are used?
**A:** Three sources:
- **Source A (TSV.GZ):** Criteo Attribution Modeling for Bidding dataset ? 16,468,027 impression rows.
- **Source B (JSONL):** `campaign_metadata.jsonl` ? campaign context (vertical, channel, region, target CPA, etc.).
- **Source C (CSV):** `placement_taxonomy.csv` ? placement/category lookup.

### Q: What is the grain of the main table?
**A:** One row per ad impression.

### Q: Why include JSONL and CSV if Criteo is the main dataset?
**A:** They add realistic data variety/integration (course requirement), provide business context for BI slices, and create join-coverage/data-quality checks.

### Q: What are the join keys and coverage?
**A:** `campaign_id` joins impressions to campaign metadata. Placement is mapped from `cat1`. Coverage: **99.9354% row coverage / 97.48% campaign-key coverage** (658/675 campaigns mapped), **100% placement coverage**.

### Q: What happens to unmapped campaigns?
**A:** They are kept as `Unmapped` (not dropped), so spend/impressions are still counted and data loss is visible.

---

## 3) Pipeline / Workflow

### Q: Explain the end-to-end workflow.
**A:** 1) Ingest raw TSV.GZ/JSONL/CSV (Bronze). 2) Validate, quarantine bad rows, dedupe, audit coverage (Silver). 3) Build star schema/KPIs/attribution/model outputs (Gold). 4) Load Gold to PostgreSQL (RDS) and serve via FastAPI on Lambda/API Gateway. 5) Use frontend dashboard for filtered KPIs and decisions.

### Q: Explain Bronze/Silver/Gold.
**A:**
- **Bronze:** Raw immutable inputs.
- **Silver:** Validated/typed/cleaned data; bad rows quarantined; deduped; stored as Parquet.
- **Gold:** Business-ready star schema and KPI/model tables used by the API/dashboard.

### Q: Why medallion architecture?
**A:** It separates responsibilities: raw preservation, quality enforcement, and serving-ready analytics. It makes reruns, debugging, and audits easier.

### Q: What validations/quarantine rules are applied?
**A:** Missing keys, negative timestamps/cost, invalid binary flags, and conversion-before-impression checks. Quarantined rows are written separately with reasons.

### Q: How are duplicates handled?
**A:** Composite-key dedupe on `(uid, campaign_id, ts_sec, cat1, cat2, cat3)`, keeping the highest-signal row.

### Q: What were the quality results?
**A:** 16,468,027 raw rows processed; 0 quarantined rows; 0 duplicate rows removed in final run; campaign/placement coverage as reported above.

### Q: Why Parquet?
**A:** Columnar + compressed storage reduces scan cost and speeds analytical aggregation compared with raw compressed TSV.

### Q: What benchmark result did you observe?
**A:** Full 16.5M-row campaign aggregation: DuckDB (Parquet) **0.317s** vs pandas (4-col Parquet) **1.184s** vs DuckDB (raw TSV.GZ) **12.662s**.

### Q: How is data loaded to cloud?
**A:** Pipeline builds Gold outputs; `db/schema.sql` creates tables; `scripts/load_duckdb_to_postgres.py` loads Gold serving tables into RDS.

---

## 4) Data Model / BI / Metrics

### Q: What is the data model?
**A:** Star-schema serving layer. Dimensions: `dim_campaign`, `dim_time`. Facts/marts: `kpi_daily_performance`, `kpi_campaign_attribution`, `kpi_touchpoint_funnel`, and `ml_*` tables.

### Q: What is the grain of `kpi_daily_performance`?
**A:** Day ? vertical ? channel ? region ? placement group.

### Q: Why SUM/SUM metrics?
**A:** To avoid ratio-of-averages errors. Rates are computed from additive totals:
- CTR = `SUM(clicks) / SUM(impressions)`
- CVR = `SUM(attributed_conversions) / SUM(impressions)`
- CPA = `SUM(total_cost) / SUM(attributed_conversions)`

### Q: What attribution models are compared?
**A:** First-touch, linear, last-touch, and Criteo-attributed conversions.

### Q: Why compare attribution models?
**A:** Last-touch can undervalue assist channels. Comparing models shows where upper-funnel channels contribute conversions.

### Q: What is ?attribution lift vs last-touch??
**A:** `(Criteo attributed - last-touch) / last-touch`. Positive lift means Criteo attribution gives that channel more credit than last-touch.

---

## 5) ML / Decision Layer

### Q: What is the ML task?
**A:** Estimate conversion probability / prioritize impressions for bidding to improve CPA/ROAS.

### Q: Which models were used?
**A:** Logistic Regression baseline and LightGBM.

### Q: What evaluation method was used?
**A:** Out-of-time split: train on days 0?20, test on days 21?29.

### Q: How did you prevent data leakage?
**A:** Only impression-time features were used. Post-outcome/post-click information was excluded. This avoids training on signals unavailable at bid time.

### Q: What were the results?
**A:** LightGBM: **ROC-AUC 0.8741, PR-AUC 0.2324**. Logistic Regression: **ROC-AUC 0.8200, PR-AUC 0.1414**.

### Q: What is the business impact?
**A:** Top-50% expected-ROAS policy captured **73.49% of conversions** on **24.93% of spend**, with **CPA -66.08%** and ROAS **1.15x ? 3.39x**.

### Q: Is the model automatically making final decisions?
**A:** No. It is decision support for bid/budget prioritization; business review and monitoring are still required.

---

## 6) Cloud / Deployment

### Q: What is the cloud architecture?
**A:** Netlify frontend ? AWS API Gateway (HTTP API) ? AWS Lambda (FastAPI/Mangum) ? AWS RDS PostgreSQL (Gold tables). S3 stores project data/artifacts. SSM Parameter Store stores DB connection parameter.

### Q: Why this architecture?
**A:** Simple, low-cost, and suitable for a live demo: static frontend, serverless API, managed database.

### Q: How does the frontend know the API URL?
**A:** Netlify build writes `frontend/assets/config.js` from `API_BASE_URL`.

### Q: How are secrets handled?
**A:** No secrets in Git. DB URL is stored in SSM SecureString and read by Lambda via IAM permission. Local `.env` is ignored.

### Q: How do you prove the cloud demo is live?
**A:** Open the live Netlify URL, show API-connected status on Overview, call `/api/health` (returns Postgres/db status and Gold row count), and use dashboard filters that trigger API calls.

### Q: Is the demo cloud-only?
**A:** The presentation demo is cloud-only. Local pipeline/tests remain in the repo for reproducibility.

---

## 7) Governance / Privacy / Ethics

### Q: Any GDPR/privacy concerns?
**A:** The dataset is anonymized/pseudonymized. The serving layer exposes aggregated KPIs, not raw user-level PII. Raw data and secrets are not committed.

### Q: What about bias?
**A:** Historical ad delivery and proxy features can bias outcomes. Mitigations: segment monitoring, human review, no automated exclusion, and exploration floor in production.

---

## 8) Reproducibility / Evidence

### Q: How can someone reproduce the project?
**A:**
```powershell
pip install -r requirements.txt
python -m src.pipeline.run
python -m pytest -v
```

### Q: What evidence proves correctness?
**A:** Quality report, pytest reconciliation tests, benchmark output, model evaluation artifacts, and live cloud API/dashboard.

### Q: Where is the schema/pipeline/tests code?
**A:** Schema: `db/schema.sql`. Pipeline: `src/pipeline/`. Tests: `tests/test_pipeline.py`. API: `backend/app/main.py`. Frontend: `frontend/`.

---

## 9) Limitations, lessons learned, next steps

### Q: What are the main limitations?
**A:** Campaign metadata/taxonomy are deterministic demo mappings; Criteo data is historical/anonymized; ROAS uses an assumed conversion value; dashboard serves aggregated data (not real-time bidding); quality/benchmark evidence is currently served as static fallback in cloud API for demo reliability.

### Q: What did you learn?
**A:** Data quality, clear grain, and metric semantics (SUM/SUM) must be locked before BI/ML. Medallion layering made debugging and serving much easier.

### Q: What would you do next?
**A:** Scheduled ETL refresh, store run/quality/benchmark metadata in DB, private VPC networking, authentication, monitoring/alerts, CI/CD, and incremental loads.

---

## 10) Quick facts to remember
- **Rows:** 16,468,027 impressions
- **Users:** 6,142,256
- **Campaigns:** 675
- **Coverage:** 99.9354% rows / 97.48% campaign keys; 100% placement
- **Quality:** 0 quarantined, 0 deduped (final run)
- **Benchmark:** Parquet+DuckDB 0.317s vs raw TSV 12.662s
- **Model:** LightGBM AUC 0.8741 / PR-AUC 0.2324 (vs LogReg 0.8200/0.1414)
- **Impact:** Top 50% expected-ROAS keeps 73.49% conversions on 24.93% spend, CPA -66.08%, ROAS 1.15x?3.39x
- **Cloud:** Netlify + API Gateway + Lambda + RDS PostgreSQL + S3
