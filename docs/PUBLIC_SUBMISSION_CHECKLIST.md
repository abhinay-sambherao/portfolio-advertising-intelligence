# Public Submission Checklist (Safe)

## Goal
Publish a clean public repo for evaluation/submission, while keeping the private raw repo for internal work.

## Safe to publish
- Source code: `src/`, `backend/`, `frontend/`, `dashboard/`, `tests/`, `db/`, `infra/`
- Docs: `docs/` (architecture, schema/API, deployment, report/proposal)
- Config/templates: `netlify.toml`, `.env.example`, `requirements.txt`, `.gitignore`, `LICENSE`
- Generated small artifacts ONLY if you intentionally want them (prefer not required): none by default

## DO NOT publish (secrets / personal / large)
- `.env` or any real secrets/tokens/keys/passwords
- AWS credentials, RDS passwords, `DATABASE_URL` with password, SSM values
- Netlify secrets (only set in Netlify UI)
- `data/warehouse.duckdb` (local DB, large/personal build artifact)
- `data/bronze/` raw dataset download (very large; license/redistribution caution)
- `data/silver/`, `data/gold/`, `data/quarantine/` generated local artifacts
- Any personal absolute paths or private repo URLs

## Before pushing public
1. Confirm no secrets tracked:
   ```powershell
   git ls-files
   git grep -n "AKIA\|gho_\|github_pat_\|BEGIN .*PRIVATE KEY\|DATABASE_URL=postgresql://" -- .
   ```
2. Confirm no data artifacts tracked:
   ```powershell
   git ls-files data
   ```
   (should show only `data/.gitignore` or nothing)
3. Confirm tests pass:
   ```powershell
   python -m pytest -q
   ```
4. Confirm Netlify build settings:
   - Publish: `frontend`
   - Build command: `mkdir -p frontend/assets && printf "window.API_BASE='%s';\n" "${API_BASE_URL:-}" > frontend/assets/config.js`
   - Env: `API_BASE_URL` (set after backend deploy)

## Recommended way to create public repo (manual)
From your own account:
1. Create a new **public** empty GitHub repo (no README/license init).
2. Push a clean copy:
   ```powershell
   git clone <private-repo-url> adintel-public
   cd adintel-public
   git remote remove origin
   git remote add origin <new-public-repo-url>
   git push -u origin main
   ```
3. Verify GitHub repo contains no `.env`, no `data/warehouse.duckdb`, no `data/bronze` files.

## What evaluators need
- `README.md`
- `docs/` (proposal/report/schema/API/architecture)
- `src/` pipeline + `tests/`
- `frontend/` + `backend/` + `db/schema.sql` + `netlify.toml`
