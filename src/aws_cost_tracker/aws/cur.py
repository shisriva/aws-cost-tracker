"""CUR (Cost and Usage Report) ingest stub.

Phase 1 ships the interface and a graceful "not configured" path. Phase 2 will
wire this to either an Athena query against the CUR Glue catalog or a direct
S3 + parquet read.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator

from ..config import CurConfig
from .session import AccountSession

log = logging.getLogger(__name__)


def is_configured(cfg: CurConfig) -> bool:
    return cfg.enabled and bool(cfg.s3_bucket and cfg.report_name)


def fetch_cur_rows(account: AccountSession, cfg: CurConfig) -> Iterator[dict]:
    if not is_configured(cfg):
        log.info("CUR ingest disabled or not configured; skipping")
        return iter(())
    log.warning(
        "CUR ingest is scaffolded but not yet implemented; "
        "configure Athena (athena_database/workgroup) and extend cur.py"
    )
    return iter(())
