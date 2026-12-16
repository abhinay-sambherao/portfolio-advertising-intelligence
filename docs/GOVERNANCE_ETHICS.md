# Governance, Privacy, Bias & AI Risk Assessment

## 1. Data Ownership, Licence & Lineage
- **Primary Source:** Criteo Attribution Modeling for Bidding Dataset (`criteo/criteo-attribution-dataset`), published under **CC-BY-NC-SA-4.0** for research and non-commercial educational evaluation.
- **Secondary Sources:** Simulated ad-platform client campaign configuration (`campaign_metadata.jsonl`) and placement taxonomy (`placement_taxonomy.csv`), separated cleanly in `data/bronze/` so real empirical traffic and campaign configuration metadata remain auditable.
- **Immutability:** `data/bronze/` is read-only. Every transformation writes new typed Parquet files to `data/silver/`, rejected records to `data/quarantine/`, and star-schema/KPI aggregates to `data/gold/`.

## 2. GDPR & Privacy-by-Design
- **Pseudonymized Identifiers (`uid`):** Although `uid` and `cat1..cat9` are hashed/anonymized in the public release, under **GDPR Article 4(5)** pseudonymized behavioral logs combined with fine-grained timestamps (`ts_sec`) and multi-touch conversion sequences can still constitute personal data if linked back to an ad-tech DMP.
- **Data Minimization:** Gold-layer BI tables (`kpi_daily_performance`, `kpi_campaign_attribution`, `kpi_touchpoint_funnel`) aggregate strictly to campaign/day/segment grain and **strip `uid` completely**, ensuring the dashboard never exposes user-level behavioral histories.
- **Retention Policy (Production Blueprint):** Raw impression logs in Bronze should enforce a 90-day TTL or cryptographic key rotation for `uid`, while aggregated Gold KPIs can be retained for multi-year YoY benchmarking.

## 3. Algorithmic Bias & Fairness Risks
- **Selection & Exposure Bias:** Historical ad delivery reflects prior bidding policies; campaigns with low historical spend may look artificially weak unless cold-start priors and exploration budgets are preserved.
- **Proxy Discrimination (`cat1..cat9`):** Anonymized contextual/publisher categories can act as proxies for demographic or socioeconomic segments. Before deploying selective bidding in production (EU AI Act / GDPR Art. 22 considerations), feature importance and segment-level exclusion rates should be audited to ensure protected groups are not systematically excluded from credit, housing, or employment advertising.
- **Feedback Loops:** Aggressive bid capping (`Trim Waste`) without a 5–10% exploration floor starves models of fresh negative/positive labels, causing model drift over time.

## 4. Reproducibility & Quality Gates
- Automated `pytest` checks verify row conservation (`silver + quarantine + deduped == raw`), zero negative costs/timestamps, join-key coverage reporting, and exact Silver-to-Gold metric reconciliation.
