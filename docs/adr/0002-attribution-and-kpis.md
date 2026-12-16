# ADR 0002: Semantic KPI Definitions, Deduplication, and Multi-Touch Attribution

## Status
Accepted (2026-12-11)

## Context
Ad-impression pipelines frequently suffer from three analytical bugs:
1. **Average-of-ratios distortion:** Averaging daily or campaign-level `CTR` or `CPA` across rows weights small campaigns equally with large ones.
2. **Duplicate impression retries:** Ad-server log retries inflate spend and distort click counts.
3. **Last-click attribution bias:** Crediting only the final touchpoint starves upper-funnel display/video campaigns of budget.

## Decision
1. **Semantic Layer Rule (`SUM / SUM`):** Gold KPI tables store additive numerators and denominators (`impressions`, `clicks`, `attributed_conversions`, `total_cost`). All rates (`CTR`, `CVR`, `CPA`, `ROAS`) are computed dynamically as `SUM(numerator) / SUM(denominator)` in the BI layer.
2. **Composite Deduplication Key:** Because Criteo impression rows have no single-column primary key, Silver deduplicates on `(uid, campaign_id, ts_sec, cat1, cat2, cat3)` keeping the highest-signal event (`ORDER BY conversion DESC, click DESC, cost DESC`).
3. **Multi-Touch Attribution Comparison:** Gold materializes four attribution views side by side per campaign—**First-Touch**, **Linear (`1 / journey_length`)**, **Last-Touch**, and **Criteo Observed Attribution**—grouped by `(uid, conversion_id)` for converting journeys.
4. **Quarantine First:** Rows failing key, timestamp, cost, or binary-flag checks are routed to `data/quarantine/` with explicit reason codes rather than silently dropped.

## Consequences
- **Positive:** 100% numeric reconciliation between Silver and Gold; transparent audit trail; protects upper-funnel budget from last-click bias.
- **Negative:** Requires storing additive components in Gold rather than pre-computed ratios, which is standard Kimball dimensional best practice.
