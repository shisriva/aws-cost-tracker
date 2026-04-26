# aws-cost-tracker

Cost-first AWS usage tracking tool. Aggregates spend from **Cost Explorer**
(default) or **CUR** (optional), reconciles with lightweight resource
inventory (**EC2**, **S3**, tagging), and exposes the results via a CLI and a
small FastAPI dashboard.

The project implements the
[`AWS usage cost tracker`](../.cursor/plans/aws_usage_cost_tracker_94da74a7.plan.md)
plan.

## Decisions baked in

These were left open in the plan and are resolved here as defaults so the MVP
ships; each is configurable.

| Decision | Default | How to change |
|----------|---------|---------------|
| Consumers | FinOps + engineering leads | CLI for FinOps, web UI for leads (both ship) |
| Refresh cadence | Daily | Re-run `aws-cost collect` from cron / EventBridge / Task Scheduler |
| Hosting | Runs anywhere (laptop, container, AWS scheduled task) | Containerfile included; pure Python otherwise |
| Stack | Python 3.10+, Click, FastAPI, SQLAlchemy + SQLite | Switch DB via `database_url` in config |
| MVP spine | Cost Explorer API | Enable CUR ingest under `cur:` in config |
| AWS layout | Single account by default; multi-account via assume-role list | Add accounts under `accounts:` in config |
| Inventory | EC2 + S3 + Resource Groups Tagging API | Toggle per collector in config |

## Quick start

```bash
python -m pip install -e .[dev]
copy config.example.yaml config.yaml   # Windows  (cp on Linux/macOS)
# edit config.yaml: profile/role(s), tag keys, lookback days

aws-cost init                    # create local SQLite database
aws-cost collect cost            # pull Cost Explorer data
aws-cost collect inventory       # pull EC2 + S3 + tags
aws-cost report monthly --by service
aws-cost serve                   # http://127.0.0.1:8000
```

## IAM

A least-privilege read-only policy is provided in
[iam/policy-readonly.json](iam/policy-readonly.json). For multi-account use,
deploy this as a role in each member account and list them in `config.yaml`
under `accounts`. The collector calls `sts:AssumeRole` per account.

## Project layout

```
src/aws_cost_tracker/
  config.py        configuration loader (YAML)
  models.py        SQLAlchemy models (cost rows, resources, runs)
  storage.py       database engine / session helpers
  aws/
    session.py     boto3 session + assume-role helper
    cost_explorer.py
    cur.py
    inventory.py
  collectors/      cost / ec2 / s3 / tagging collectors
  cli.py           Click entry point
  api/             FastAPI app + Jinja2 dashboard
```

## Roadmap (from the plan)

- **Phase 1 (this MVP)**: Cost Explorer ingest, EC2 + S3 inventory, tag-based
  grouping, CLI + minimal web UI.
- **Phase 2**: CUR pipeline at line-item granularity, chargeback report by
  `CostCenter` / `ProductionLine`, tag governance hooks.
- **Phase 3**: Add RDS / NAT / ELB / Lambda / EKS connectors; abstract cost
  row schema for Azure / GCP collectors.
