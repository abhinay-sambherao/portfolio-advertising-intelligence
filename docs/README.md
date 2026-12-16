# Documentation Index

This folder contains the documentation for the **Advertising Intelligence - Big Data & BI Portfolio**.

## Core Documents
- [Proposal](PROPOSAL.md) - business question, Heilmeier framing, scope, risks, milestones.
- [Technical Report](REPORT.md) - end-to-end results, engineering findings, BI/ML outcomes, limitations.
- [Pipeline & Architecture](PIPELINE.md) - medallion flow, module-by-module behavior, commands, outputs.
- [Data Dictionary](DATA_DICTIONARY.md) - source schemas, Silver/Gold tables, field definitions, KPI formulas.
- [Dashboard Guide](DASHBOARD.md) - dashboard usage, filters, visuals, and metric interpretation.
- [Schema & API](SCHEMA_AND_API.md) - star schema, grain, metric definitions, and API contract.
- [Architecture & Deployment](ARCHITECTURE_AND_DEPLOYMENT.md) - local/cloud architecture and deployment overview.
- [AWS + Netlify Setup](AWS_NETLIFY_SETUP.md) - cloud setup checklist.
- [Testing & Reproducibility](TESTING_AND_REPRODUCIBILITY.md) - test coverage, quality gates, rerun steps.
- [Governance, GDPR & AI Ethics](GOVERNANCE_ETHICS.md) - privacy, bias, retention, responsible-use controls.
- [Presentation Q&A](PRESENTATION_QA.md) - expected defense questions and answers.

## Architecture Decision Records
- [ADR 0001 - Storage & Engine](adr/0001-storage-and-engine.md)
- [ADR 0002 - Attribution & KPI Semantics](adr/0002-attribution-and-kpis.md)

## Quick Commands
```powershell
pip install -r requirements.txt
python -m src.pipeline.run
python -m pytest -v
```
