from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from aws_cost_tracker.reports import (
    daily_trend,
    reconcile_tag,
    resource_counts,
    spend_by,
    spend_by_tag,
    total_spend,
)
from aws_cost_tracker.storage import (
    session_scope,
    tag_fingerprint,
    upsert_cost_rows,
    upsert_resources,
)


def _seed(engine):
    today = date.today()
    rows = [
        {
            "provider": "aws",
            "account_id": "111",
            "account_name": "prod",
            "service": "EC2",
            "region": "us-east-1",
            "usage_date": today - timedelta(days=1),
            "granularity": "DAILY",
            "amount": Decimal("10"),
            "currency": "USD",
            "tags": {},
            "tag_fingerprint": "",
            "source": "cost_explorer",
        },
        {
            "provider": "aws",
            "account_id": "111",
            "account_name": "prod",
            "service": "S3",
            "region": "us-east-1",
            "usage_date": today - timedelta(days=1),
            "granularity": "DAILY",
            "amount": Decimal("4"),
            "currency": "USD",
            "tags": {},
            "tag_fingerprint": "",
            "source": "cost_explorer",
        },
        {
            "provider": "aws",
            "account_id": "111",
            "account_name": "prod",
            "service": "_TAG_BREAKDOWN_",
            "region": None,
            "usage_date": today - timedelta(days=1),
            "granularity": "DAILY",
            "amount": Decimal("9"),
            "currency": "USD",
            "tags": {"ProductionLine": "line-a"},
            "tag_fingerprint": tag_fingerprint({"ProductionLine": "line-a"}),
            "source": "cost_explorer",
        },
    ]
    with session_scope(engine) as s:
        upsert_cost_rows(s, rows)
        upsert_resources(
            s,
            [
                {
                    "provider": "aws",
                    "account_id": "111",
                    "region": "us-east-1",
                    "resource_type": "ec2.instance",
                    "resource_id": "i-1",
                    "resource_arn": "arn:aws:ec2:us-east-1:111:instance/i-1",
                    "name": "x",
                    "state": "running",
                    "tags": {"ProductionLine": "line-a"},
                    "attributes": {},
                }
            ],
        )


def test_total_and_breakdowns(tmp_db):
    _seed(tmp_db)
    with session_scope(tmp_db) as s:
        assert total_spend(s) == Decimal("14")
        by_service = spend_by(s, "service")
        services = {r["service"]: r["amount"] for r in by_service}
        assert services["EC2"] == Decimal("10")
        assert services["S3"] == Decimal("4")
        trend = daily_trend(s, days=7)
        assert sum((r["amount"] for r in trend), Decimal(0)) == Decimal("14")
        tags = spend_by_tag(s, "ProductionLine")
        assert tags and tags[0]["value"] == "line-a"
        rec = reconcile_tag(s, "ProductionLine")
        assert rec[0]["resources"] == 1
        assert resource_counts(s) == [{"resource_type": "ec2.instance", "count": 1}]
