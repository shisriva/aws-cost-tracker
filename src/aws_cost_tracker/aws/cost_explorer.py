"""Cost Explorer client: paged ``GetCostAndUsage`` with grouping + tags."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta

from .session import AccountSession


def date_range(lookback_days: int) -> tuple[date, date]:
    end = date.today()
    start = end - timedelta(days=lookback_days)
    return start, end


def _group_definitions(
    group_by: list[dict[str, str]], chargeback_tags: list[str]
) -> list[dict[str, str]]:
    """Cost Explorer accepts at most 2 GroupBy entries.

    We always include the configured dimensions; tag dimensions are added
    only when no DIMENSION GroupBy is present, otherwise we swap in tags
    on a separate paginated call (handled by the caller).
    """
    out: list[dict[str, str]] = []
    for g in group_by:
        if "dimension" in g:
            out.append({"Type": "DIMENSION", "Key": g["dimension"]})
        elif "tag" in g:
            out.append({"Type": "TAG", "Key": g["tag"]})
    return out[:2]


def fetch_cost_and_usage(
    account: AccountSession,
    *,
    start: date,
    end: date,
    granularity: str,
    metrics: list[str],
    group_by: list[dict[str, str]],
    chargeback_tags: list[str],
) -> Iterator[dict]:
    """Yield raw Cost Explorer ``ResultsByTime`` entries, with grouping intact.

    Cost Explorer is a regional service exposed only via ``us-east-1``.
    """
    client = account.client("ce", region_name="us-east-1")
    grouping = _group_definitions(group_by, chargeback_tags)

    kwargs = {
        "TimePeriod": {"Start": start.isoformat(), "End": end.isoformat()},
        "Granularity": granularity,
        "Metrics": metrics,
    }
    if grouping:
        kwargs["GroupBy"] = grouping

    paginator = client.get_paginator("get_cost_and_usage")
    for page in paginator.paginate(**kwargs):
        yield from page.get("ResultsByTime", [])


def fetch_cost_and_usage_by_tag(
    account: AccountSession,
    *,
    start: date,
    end: date,
    granularity: str,
    metrics: list[str],
    tag_key: str,
) -> Iterator[dict]:
    """Second pass grouping by a single tag key for chargeback views."""
    client = account.client("ce", region_name="us-east-1")
    paginator = client.get_paginator("get_cost_and_usage")
    for page in paginator.paginate(
        TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
        Granularity=granularity,
        Metrics=metrics,
        GroupBy=[{"Type": "TAG", "Key": tag_key}],
    ):
        yield from page.get("ResultsByTime", [])
