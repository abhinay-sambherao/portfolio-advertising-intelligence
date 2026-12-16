# Architecture & Deployment (Local -> AWS + Netlify)

## 1) What runs locally now (working)
- **DB:** `data/warehouse.duckdb` (DuckDB, star/Gold tables). Built by `python -m src.pipeline.run`.
- **Backend:** FastAPI (`backend/app/main.py`) reads DB and exposes `/api/*`.
- **Frontend:** static landing+dashboard (`frontend/`) calling API and rendering charts.
- **One command (local):** run backend and open `http://127.0.0.1:8000`.

Why local-first: fast iteration, zero cloud cost, same API contract as prod.

## 2) Local architecture
```mermaid
flowchart LR
  B[Browser\nfrontend/index.html] -->|fetch /api/*| A[FastAPI\nbackend/app/main.py]
  A -->|SQL| D[(DuckDB warehouse\ndata/warehouse.duckdb)]
  D --> G[gold.* + silver.* tables]
  P[pipeline/run.py] -->|load_warehouse.py| D
  RAW[Bronze raw files] -.ingest only.-> P
```

## 3) Production architecture (AWS + Netlify)
```mermaid
flowchart LR
  U[User] --> ND[Netlify CDN\nLanding + Dashboard]
  ND -->|HTTPS| APIG[AWS API Gateway HTTP API]
  APIG --> L[AWS Lambda\nFastAPI + Mangum]
  L --> RDS[(AWS RDS PostgreSQL\nGold star schema)]
  S3[(AWS S3\nbronze/silver/gold parquet)] --> ETL[AWS Glue/Scheduled job]
  ETL --> RDS
  EV[EventBridge schedule] --> ETL
```

## 4) Why this stack
- **Netlify (frontend):** free, custom domain/SSL/CI, perfect for static site.
- **S3:** cheap durable object storage for raw/curated files (Bronze/Silver/Gold artifacts).
- **RDS PostgreSQL (Gold serving):** managed relational DB; easy SQL for BI/API; fits star schema. (AWS 12-mo free tier option: db.t3.micro/single-AZ).
- **Lambda + API Gateway:** serverless, low traffic = low/free cost, no server management.
- **Glue/EventBridge (optional later):** scheduled ETL; can start with GitHub Actions.

## 5) Schema placement
- **S3:** immutable/raw + parquet (large). 
- **Postgres:** Gold dims/facts + ML tables + ops metadata (small, queried by API).
- Do not put 16.5M raw rows into API responses. Pre-aggregate to Gold.

## 6) What I need from you (to deploy)
1. **Netlify:** account access / site created, domain name you own.
2. **AWS account:** IAM user/role with permissions (S3, Lambda, API Gateway, RDS, CloudWatch; optional Glue/EventBridge). I will give exact least-privilege list.
3. **DB choice:** AWS RDS Postgres (AWS-native) or Supabase Postgres (simplest free). 
4. **Secrets/values:** DB connection string, S3 bucket name/region, API URL.
5. **Domain DNS control:** to point domain to Netlify.

## 7) Deployment steps
1. Create S3 bucket `adintel-<name>` with `bronze/ silver/ gold/` prefixes.
2. Create RDS Postgres (private where possible) / Supabase.
3. Run `db/schema.sql` then load Gold tables (script).
4. Deploy backend (SAM): `sam build && sam deploy --guided`.
5. Set frontend `API_BASE` to API Gateway URL; deploy `frontend/` to Netlify.
6. Add custom domain in Netlify, set DNS CNAME.
7. Restrict CORS to domain, store DB URL in SSM/Secrets.

## 8) Local run commands
```powershell
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
python -m src.pipeline.run                  # builds data/warehouse.duckdb
python backend/start.py                      # http://127.0.0.1:8000
# open http://127.0.0.1:8000 (frontend served by FastAPI)
```
