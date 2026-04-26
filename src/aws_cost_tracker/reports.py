"""Aggregate queries used by both the CLI and the web UI."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import CostRow, Resource


def total_spend(
    session: Session,
    *,
    since: date | None = None,
    provider: str = "aws",
) -> Decimal:
    stmt = select(func.coalesce(func.sum(CostRow.amount), 0)).where(
        CostRow.provider == provider,
        CostRow.service != "_TAG_BREAKDOWN_",
    )
    if since:
        stmt = stmt.where(CostRow.usage_date >= since)
    return Decimal(session.execute(stmt).scalar_one() or 0)


def spend_by(
    session: Session,
    dimension: str,
    *,
    since: date | None = None,
    limit: int = 25,
) -> list[dict]:
    """Group spend by ``service``, ``account_id``, ``account_name``, or ``region``."""
    column = getattr(CostRow, dimension)
    stmt = (
        select(column, func.sum(CostRow.amount).label("amount"))
        .where(CostRow.service != "_TAG_BREAKDOWN_")
        .group_by(column)
        .order_by(func.sum(CostRow.amount).desc())
        .limit(limit)
    )
    if since:
        stmt = stmt.where(CostRow.usage_date >= since)
    return [
        {dimension: row[0] or "(none)", "amount": Decimal(row[1] or 0)}
        for row in session.execute(stmt).all()
    ]


def spend_by_tag(
    session: Session,
    tag_key: str,
    *,
    since: date | None = None,
) -> list[dict]:
    stmt = (
        select(CostRow.tags, func.sum(CostRow.amount).label("amount"))
        .where(CostRow.service == "_TAG_BREAKDOWN_")
        .group_by(CostRow.tags)
        .order_by(func.sum(CostRow.amount).desc())
    )
    if since:
        stmt = stmt.where(CostRow.usage_date >= since)
    out: list[dict] = []
    for tags, amount in session.execute(stmt).all():
        if not isinstance(tags, dict) or tag_key not in tags:
            continue
        out.append({"value": tags[tag_key], "amount": Decimal(amount or 0)})
    return out


def daily_trend(session: Session, *, days: int = 30) -> list[dict]:
    since = date.today() - timedelta(days=days)
    stmt = (
        select(CostRow.usage_date, func.sum(CostRow.amount))
        .where(
            CostRow.usage_date >= since,
            CostRow.service != "_TAG_BREAKDOWN_",
        )
        .group_by(CostRow.usage_date)
        .order_by(CostRow.usage_date.asc())
    )
    return [
        {"date": d.isoformat(), "amount": Decimal(a or 0)}
        for d, a in session.execute(stmt).all()
    ]


def resource_counts(session: Session) -> list[dict]:
    stmt = (
        select(Resource.resource_type, func.count(Resource.id))
        .group_by(Resource.resource_type)
        .order_by(func.count(Resource.id).desc())
    )
    return [
        {"resource_type": rt, "count": int(c)}
        for rt, c in session.execute(stmt).all()
    ]


def reconcile_tag(
    session: Session,
    tag_key: str,
    *,
    since: date | None = None,
) -> list[dict]:
    """Join inventory and cost on a chargeback tag.

    Returns one row per tag value with the spend (from CostRow tag breakdowns)
    and the resource count (from Resource.tags). Useful as a sanity check that
    every paying resource is tagged and every tagged resource is paid for.
    """
    cost_rows = spend_by_tag(session, tag_key, since=since)
    cost_index = {r["value"]: r["amount"] for r in cost_rows}

    res_stmt = select(Resource.tags)
    counts: dict[str, int] = {}
    for (tags,) in session.execute(res_stmt).all():
        if not isinstance(tags, dict):
            continue
        value = tags.get(tag_key) or "(untagged)"
        counts[value] = counts.get(value, 0) + 1

    keys = set(cost_index) | set(counts)
    out = [
        {
            "value": k,
            "amount": cost_index.get(k, Decimal(0)),
            "resources": counts.get(k, 0),
        }
        for k in keys
    ]
    out.sort(key=lambda r: r["amount"], reverse=True)
    return out
