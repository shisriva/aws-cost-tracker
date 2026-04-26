from __future__ import annotations

from datetime import date
from decimal import Decimal

from aws_cost_tracker.storage import (
    session_scope,
    tag_fingerprint,
    upsert_cost_rows,
    upsert_resources,
)


def _row(**over):
    base = {
        "provider": "aws",
        "account_id": "111111111111",
        "account_name": "default",
        "service": "Amazon Elastic Compute Cloud - Compute",
        "region": "us-east-1",
        "usage_date": date(2026, 4, 1),
        "granularity": "DAILY",
        "amount": Decimal("12.34"),
        "currency": "USD",
        "tags": {"CostCenter": "CC-1"},
        "tag_fingerprint": tag_fingerprint({"CostCenter": "CC-1"}),
        "source": "cost_explorer",
    }
    base.update(over)
    return base


def test_cost_upsert_is_idempotent(tmp_db):
    with session_scope(tmp_db) as s:
        n1 = upsert_cost_rows(s, [_row(), _row()])
    with session_scope(tmp_db) as s:
        n2 = upsert_cost_rows(s, [_row()])
    # Second insert with same key must not duplicate.
    assert n1 >= 1
    assert n2 == 0


def test_resource_upsert_updates_tags(tmp_db):
    res = {
        "provider": "aws",
        "account_id": "111111111111",
        "region": "us-east-1",
        "resource_type": "ec2.instance",
        "resource_id": "i-0123",
        "resource_arn": "arn:aws:ec2:us-east-1:111111111111:instance/i-0123",
        "name": "web-1",
        "state": "running",
        "tags": {"Env": "dev"},
        "attributes": {},
    }
    with session_scope(tmp_db) as s:
        upsert_resources(s, [res])
    res2 = dict(res, tags={"Env": "prod"})
    with session_scope(tmp_db) as s:
        upsert_resources(s, [res2])
    with session_scope(tmp_db) as s:
        from aws_cost_tracker.models import Resource

        rows = s.query(Resource).all()
        assert len(rows) == 1
        assert rows[0].tags == {"Env": "prod"}
