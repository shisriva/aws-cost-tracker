"""Inventory collectors that fan out across regions and write into ``Resource``."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from sqlalchemy.orm import Session

from ..aws.inventory import (
    list_ec2_instances,
    list_s3_buckets,
    list_tagged_resources,
)
from ..aws.session import AccountSession
from ..config import AppConfig
from ..storage import upsert_resources

log = logging.getLogger(__name__)


def collect_inventory(
    session: Session,
    account: AccountSession,
    cfg: AppConfig,
) -> int:
    total = 0
    if cfg.inventory.ec2.enabled:
        total += _collect_per_region(
            session,
            (
                row
                for region in cfg.inventory.ec2.regions
                for row in list_ec2_instances(account, region)
            ),
        )
    if cfg.inventory.s3.enabled:
        total += _collect_per_region(session, list_s3_buckets(account))
    if cfg.inventory.tagging_api.enabled:
        total += _collect_per_region(
            session,
            (
                row
                for region in cfg.inventory.tagging_api.regions
                for row in list_tagged_resources(account, region)
            ),
        )
    log.info("Inventory: wrote %d resources for %s", total, account.name)
    return total


def _collect_per_region(session: Session, rows: Iterable[dict]) -> int:
    return upsert_resources(session, list(rows))
