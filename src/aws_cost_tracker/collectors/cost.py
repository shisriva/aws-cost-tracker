"""Translate Cost Explorer responses into ``CostRow`` dicts and persist them."""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from ..aws.cost_explorer import (
    date_range,
    fetch_cost_and_usage,
    fetch_cost_and_usage_by_tag,
)
from ..aws.session import AccountSession
from ..config import AppConfig
from ..storage import tag_fingerprint, upsert_cost_rows

log = logging.getLogger(__name__)


def _parse_keys(keys: list[str], group_by: list[dict[str, str]]) -> dict[str, str]:
    """Map a Cost Explorer Group's ``Keys`` list back to dimension/tag names.

    The order of ``Keys`` matches the order of ``GroupBy`` we sent.
    """
    out: dict[str, str] = {}
    for key, g in zip(keys, group_by, strict=False):
        if "dimension" in g:
            out[g["dimension"]] = key
        elif "tag" in g:
            tag_name = g["tag"]
            value = key.split("$", 1)[-1] if "$" in key else key
            out[f"tag:{tag_name}"] = value
    return out


def collect_cost(
    session: Session,
    account: AccountSession,
    cfg: AppConfig,
) -> int:
    """Collect Cost Explorer data for one account. Returns rows inserted."""
    if not cfg.cost_explorer.enabled:
        log.info("Cost Explorer collector disabled in config")
        return 0

    start, end = date_range(cfg.lookback_days)
    log.info(
        "Fetching cost for account=%s (%s) %s..%s granularity=%s",
        account.name,
        account.account_id,
        start,
        end,
        cfg.cost_explorer.granularity,
    )

    rows: list[dict] = []
    for result in fetch_cost_and_usage(
        account,
        start=start,
        end=end,
        granularity=cfg.cost_explorer.granularity,
        metrics=cfg.cost_explorer.metrics,
        group_by=cfg.cost_explorer.group_by,
        chargeback_tags=cfg.chargeback_tags,
    ):
        usage_date = _usage_date(result)
        groups = result.get("Groups") or []
        if groups:
            for grp in groups:
                rows.append(
                    _row_from_group(
                        account=account,
                        usage_date=usage_date,
                        granularity=cfg.cost_explorer.granularity,
                        group=grp,
                        group_by=cfg.cost_explorer.group_by,
                        metric=cfg.cost_explorer.metrics[0],
                        source="cost_explorer",
                    )
                )
        else:
            rows.append(
                _row_from_total(
                    account=account,
                    usage_date=usage_date,
                    granularity=cfg.cost_explorer.granularity,
                    total=result.get("Total", {}),
                    metric=cfg.cost_explorer.metrics[0],
                    source="cost_explorer",
                )
            )

    inserted = upsert_cost_rows(session, rows)
    log.info("Cost: inserted %d new rows for %s", inserted, account.name)

    for tag_key in cfg.chargeback_tags:
        tag_inserted = _collect_by_tag(session, account, cfg, tag_key, start, end)
        log.info(
            "Cost (by tag %s): inserted %d rows for %s",
            tag_key,
            tag_inserted,
            account.name,
        )
        inserted += tag_inserted

    return inserted


def _collect_by_tag(
    session: Session,
    account: AccountSession,
    cfg: AppConfig,
    tag_key: str,
    start: date,
    end: date,
) -> int:
    rows: list[dict] = []
    for result in fetch_cost_and_usage_by_tag(
        account,
        start=start,
        end=end,
        granularity=cfg.cost_explorer.granularity,
        metrics=cfg.cost_explorer.metrics,
        tag_key=tag_key,
    ):
        usage_date = _usage_date(result)
        for grp in result.get("Groups") or []:
            keys = grp.get("Keys") or [""]
            raw = keys[0]
            value = raw.split("$", 1)[-1] if "$" in raw else raw
            tags = {tag_key: value or "(untagged)"}
            metric = grp.get("Metrics", {}).get(cfg.cost_explorer.metrics[0], {})
            amount = Decimal(metric.get("Amount", "0") or "0")
            currency = metric.get("Unit", "USD")
            rows.append(
                {
                    "provider": "aws",
                    "account_id": account.account_id,
                    "account_name": account.name,
                    "service": "_TAG_BREAKDOWN_",
                    "region": None,
                    "usage_date": usage_date,
                    "granularity": cfg.cost_explorer.granularity,
                    "amount": amount,
                    "currency": currency,
                    "tags": tags,
                    "tag_fingerprint": tag_fingerprint(tags),
                    "source": "cost_explorer",
                }
            )
    return upsert_cost_rows(session, rows)


def _usage_date(result: dict) -> date:
    start_str = result.get("TimePeriod", {}).get("Start")
    return datetime.fromisoformat(start_str).date() if start_str else date.today()


def _row_from_group(
    *,
    account: AccountSession,
    usage_date: date,
    granularity: str,
    group: dict,
    group_by: list[dict[str, str]],
    metric: str,
    source: str,
) -> dict:
    keys = group.get("Keys") or []
    parsed = _parse_keys(keys, group_by)
    service = parsed.get("SERVICE", "Unknown")
    linked = parsed.get("LINKED_ACCOUNT")
    region = parsed.get("REGION")
    tags = {k.removeprefix("tag:"): v for k, v in parsed.items() if k.startswith("tag:")}
    metric_data = group.get("Metrics", {}).get(metric, {})
    amount = Decimal(metric_data.get("Amount", "0") or "0")
    currency = metric_data.get("Unit", "USD")
    return {
        "provider": "aws",
        "account_id": linked or account.account_id,
        "account_name": account.name,
        "service": service,
        "region": region,
        "usage_date": usage_date,
        "granularity": granularity,
        "amount": amount,
        "currency": currency,
        "tags": tags,
        "tag_fingerprint": tag_fingerprint(tags),
        "source": source,
    }


def _row_from_total(
    *,
    account: AccountSession,
    usage_date: date,
    granularity: str,
    total: dict,
    metric: str,
    source: str,
) -> dict:
    metric_data = total.get(metric, {})
    amount = Decimal(metric_data.get("Amount", "0") or "0")
    currency = metric_data.get("Unit", "USD")
    return {
        "provider": "aws",
        "account_id": account.account_id,
        "account_name": account.name,
        "service": "_TOTAL_",
        "region": None,
        "usage_date": usage_date,
        "granularity": granularity,
        "amount": amount,
        "currency": currency,
        "tags": {},
        "tag_fingerprint": "",
        "source": source,
    }
