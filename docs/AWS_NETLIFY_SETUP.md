# AWS + Netlify Setup (Do-It-Yourself, Click-by-Click)

This project is **local-first** now. Frontend is deployed on Netlify; backend/DB env is pending.

## Current status
- **Frontend (Netlify):** https://bdbi-portfolio.abhiinayy.in/ (live)
- **Backend API:** not deployed yet (or env pending)
- **DB:** local DuckDB works (`data/warehouse.duckdb`); cloud DB pending
- **S3:** to be created for data/artifacts

---

## 0) What you need to set now (quick)

### Netlify (Site configuration -> Environment variables)
| Key | Value | Notes |
|---|---|---|
| `API_BASE_URL` | `https://<your-api-id>.execute-api.<region>.amazonaws.com` | Set **after** backend deploy. No trailing slash. Then trigger **Redeploy**. |

`netlify.toml` already builds frontend and writes `frontend/assets/config.js` from `API_BASE_URL`.

### Backend (AWS Lambda env / local `.env`)
| Key | Example | Notes |
|---|---|---|
| `DB_MODE` | `postgres` | `duckdb` for local only |
| `DATABASE_URL` | `postgresql://USER:PASSWORD@HOST:5432/adintel` | secret - never commit |
| `ALLOWED_ORIGINS` | `https://bdbi-portfolio.abhiinayy.in,http://localhost:8000` | exact frontend origins for CORS |
| `DUCKDB_PATH` | `data/warehouse.duckdb` | local only |

**After setting env:** redeploy Netlify (if API_BASE_URL changed) and redeploy/restart backend.

---

## 1) Netlify (frontend) - already done / verify
Netlify -> your site:

### Build settings (should match `netlify.toml`)
- Base directory: *(empty)*
- Build command: `mkdir -p frontend/assets && printf "window.API_BASE='%s';\n" "${API_BASE_URL:-}" > frontend/assets/config.js`
- Publish directory: `frontend`
- Functions directory: `netlify/functions` (default, unused)

### Domain
- Domain management -> add `bdbi-portfolio.abhiinayy.in` (done)
- HTTPS enabled by Netlify.

### If UI loads but data is empty
- `API_BASE_URL` missing/wrong, backend not deployed, or CORS not allowing `https://bdbi-portfolio.abhiinayy.in`.

---

## 2) AWS S3 bucket (Create bucket) - click-by-click

AWS Console -> **S3** -> **Buckets** -> **Create bucket**.

### General configuration
- **AWS Region:** choose closest/your AWS region (you selected `Europe (Stockholm) eu-north-1` - OK). Keep same region for RDS/Lambda to reduce latency/cost.
- **Bucket type:** **General purpose** (recommended).
- **Bucket namespace:** **Global namespace** (default).  
  *Note:* "Account Regional namespace" is also fine if shown/recommended; either works, but global means name must be unique globally.
- **Bucket name:** `adintel` (you entered this)  
  **Important:** S3 bucket names are globally unique. If `adintel` is taken, use something like `adintel-abhinay-bdbi-eu-north-1`.
  Rules: 3-63 chars, lowercase letters/numbers/hyphens/periods, begin/end with letter or number.
- **Copy settings from existing bucket:** leave empty.

### Object Ownership
- **ACLs disabled (recommended)** -> *Bucket owner enforced*.

### Block Public Access settings
- **Block all public access:** ON (keep all 4 checked).  
  This bucket is for data/artifacts, not public website files.

### Bucket Versioning
- **Disable** (fine for now; enable later if you want object history).

### Tags (optional)
- Add if you want: `Project=adintel`, `Env=dev`, `Owner=abhinay`. (Up to 50 tags)

### Default encryption
- **Encryption type:** **Server-side encryption with Amazon S3 managed keys (SSE-S3)** (default, easy).
- **Bucket Key:** Enable (for SSE-KMS only; not applicable to SSE-S3).

### Advanced settings
- Leave defaults.

Click **Create bucket**.

### After bucket is created (create folders/prefixes)
Open bucket -> **Create folder**:
- `bronze/`  (raw TSV.gz, JSONL, CSV)
- `silver/`  (cleaned parquet/artifacts)
- `gold/`    (gold parquet/artifacts)
- `docs/`    (optional reports)

### What S3 is used for
- Store raw/processed data files (Bronze/Silver/Gold artifacts).
- **S3 does NOT serve your dashboard API**. The API needs a database (DuckDB local / Postgres cloud).

### IAM note
For local uploads, your IAM user needs S3 permissions (`s3:PutObject/GetObject/ListBucket`) for this bucket.

---

## 3) AWS RDS PostgreSQL (database) - click-by-click

AWS Console -> **RDS** -> **Databases** -> **Create database**.

### Choose a database creation method
- **Standard create**

### Engine options
- **Engine type:** PostgreSQL
- **Engine version:** default PostgreSQL 16/15 (any recent supported)

### Templates
- **Free tier** (for learning/dev)

### Settings
- **DB instance identifier:** `adintel-db`
- **Master username:** `adintel_admin` (or your choice)
- **Master password:** set a strong password and save it safely (you'll use it in `DATABASE_URL`)
- **Confirm password**

### Instance configuration
- **DB instance class:** `db.t3.micro` or `db.t4g.micro` (free tier eligible)

### Storage
- **Storage type:** gp3 (default)
- **Allocated storage:** 20 GB (minimum is fine)
- **Enable storage autoscaling:** optional OFF for small project

### Connectivity
- **Compute resource:** Don't connect to an EC2 compute resource
- **VPC:** default VPC (OK for demo)
- **DB subnet group:** default
- **Public access:** **Yes** for easiest setup (so you can connect from your laptop).  
  Better security: No + access only from Lambda/VPC/bastion.
- **VPC security group:** create new `adintel-db-sg`
- **Availability Zone:** no preference
- **Port:** `5432`

### Database authentication
- **Password authentication**

### Monitoring / additional config
- Defaults are fine. Initial database name (Additional configuration): `adintel` (recommended).

Click **Create database** and wait until status is **Available**.

### Get DB connection values (RDS -> Databases -> adintel-db)
From **Connectivity & security** tab:
- **Endpoint:** `adintel-db.xxxxxx.eu-north-1.rds.amazonaws.com`
- **Port:** `5432`
- **DB name:** `adintel` (or `postgres` if you didn't set initial name)

Build `DATABASE_URL`:
```text
postgresql://adintel_admin:<PASSWORD>@<ENDPOINT>:5432/adintel
```
(If password has special chars, URL-encode them.)

### Security group inbound rule (important)
EC2/VPC -> Security Groups -> `adintel-db-sg` -> Inbound rules -> Edit:
- Type: **PostgreSQL**
- Port: **5432**
- Source: **My IP** (for your laptop)  
Add Lambda access later (same VPC/security group rule) when backend is deployed.

### Security group fix (your screen shows only default SG)
On your RDS screen there is no inbound 5432 rule from your IP yet. Add it:
1. Click VPC security group `default (sg-...)` -> **Edit inbound rules** -> **Add rule**
2. Type: `PostgreSQL` (5432), Source: `My IP` (for local access). Save.
(For production keep DB private; for quick setup this is easiest.)

Also note your endpoint: `<RDS_ENDPOINT>` (port 5432). DB name is likely `postgres` (default) unless you set initial DB name to `adintel`.

### Create schema + load data (script I added)
From repo root (PowerShell). Do **not** paste password into chat.
```powershell
pip install duckdb psycopg[binary]
$env:DATABASE_URL="postgresql://adintel_admin:<PASSWORD>@<RDS_ENDPOINT>:5432/postgres?sslmode=require"
python scripts/load_duckdb_to_postgres.py
```
This applies `db/schema.sql` and loads Gold serving tables from local `data/warehouse.duckdb`.
It skips `silver.impressions` (16.5M rows) by default. To include it: `$env:INCLUDE_SILVER_IMPRESSIONS="1"`.

### Manual schema only (alternative)
```powershell
psql "postgresql://adintel_admin:<PASSWORD>@<RDS_ENDPOINT>:5432/postgres?sslmode=require" -f db/schema.sql
```

---

## 4) Backend API (AWS Lambda + API Gateway) - exact steps (after DB load is done)

### Prereqs (your machine)
- AWS CLI configured (`aws sts get-caller-identity` works) - you already have this.
- AWS SAM CLI installed: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html
- Docker Desktop running (recommended for `sam build --use-container`).

### Important: RDS network access for Lambda
RDS is currently public (`PubliclyAccessible: Yes`) and SG allows your IP. **Lambda (default, no VPC) cannot be allowed by IP reliably**.
Use one of these:

**Option A (quickest demo):** temporarily allow RDS inbound 5432 from `0.0.0.0/0` (NOT for production). Remove after demo.
- RDS SG `default (<RDS_SECURITY_GROUP_ID>)` -> Inbound rule: PostgreSQL 5432, Source `0.0.0.0/0` (description: TEMP-demo-delete).

**Option B (better):** deploy Lambda in same VPC as RDS and allow SG-to-SG.
- Add Lambda VPC config (same VPC/subnets as RDS) and a Lambda SG.
- In RDS SG inbound, allow PostgreSQL 5432 from Lambda SG.
- (Requires SAM template VPC settings; ask and I?ll add.)

### Deploy
From repo root:
```powershell
sam build -t infra/sam-template.yaml --use-container
sam deploy --guided
```
Guided answers (first time):
- Stack name: `adintel-api`
- Region: `eu-north-1`
- Confirm changes: Y
- Allow SAM CLI IAM role creation: Y
- Disable rollback: N (default)
- Save arguments to samconfig: Y

### Set Lambda environment variables
AWS Console -> Lambda -> function `adintel-api-...` -> Configuration -> Environment variables -> Edit:
| Key | Value |
|---|---|
| `DB_MODE` | `postgres` |
| `DATABASE_URL` | `postgresql://adintel_admin:<PASSWORD>@<RDS_ENDPOINT>:5432/postgres?sslmode=require` |
| `ALLOWED_ORIGINS` | `https://bdbi-portfolio.abhiinayy.in,http://localhost:8000` |

(Prefer SSM Parameter Store SecureString for `DATABASE_URL` in production.)

### Get API URL
- SAM deploy output shows `ApiUrl`, OR
- API Gateway -> APIs -> `adintel-api` (HTTP API) -> **Invoke URL**  
  Example: `https://abc123.execute-api.eu-north-1.amazonaws.com`

### Test backend
```powershell
curl https://<invoke-url>/api/health
curl "https://<invoke-url>/api/kpis/summary"
```
Expected: `{"ok":true,"db_mode":"postgres",...}`

### Connect Netlify frontend
Netlify -> Site `bdbi-portfolio` -> Site configuration -> Environment variables:
- `API_BASE_URL` = `https://<invoke-url>` (no trailing slash)

Then **Deploys -> Trigger deploy -> Deploy site** (needed so build regenerates `frontend/assets/config.js`).

### Final check
- Open https://bdbi-portfolio.abhiinayy.in/
- KPI cards/charts load real numbers.
- If browser console shows CORS error: confirm `ALLOWED_ORIGINS` includes exact `https://bdbi-portfolio.abhiinayy.in` and redeploy Lambda.

---

## 5) Secrets - where to put (never in git)
- **Netlify:** `API_BASE_URL` only (not secret, but config)
- **AWS Lambda env / SSM Parameter Store / Secrets Manager:** `DATABASE_URL`
- **Local:** `.env` (already gitignored), use `.env.example` template

---

## 6) Final verification checklist
- [ ] S3 bucket created (block public access ON)
- [ ] RDS available, `db/schema.sql` applied
- [ ] Gold tables loaded into Postgres
- [ ] Lambda `/api/health` returns `ok:true`, `db_mode:"postgres"`
- [ ] Netlify `API_BASE_URL` set to API Gateway URL
- [ ] Netlify redeployed
- [ ] `ALLOWED_ORIGINS` includes `https://bdbi-portfolio.abhiinayy.in`
- [ ] Dashboard loads real numbers on https://bdbi-portfolio.abhiinayy.in/

## Notes
- Do **not** commit `.env`, passwords, DB URLs, AWS keys.
- `data/warehouse.duckdb` is local build artifact (gitignored).
- CORS is controlled by `ALLOWED_ORIGINS`.
