"""Database engine + session helpers."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Base, CostRow, Resource


def make_engine(database_url: str) -> Engine:
    connect_args: dict = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, future=True, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def tag_fingerprint(tags: dict) -> str:
    """Stable hash so the unique constraint discriminates tag combinations."""
    if not tags:
        return ""
    payload = json.dumps(tags, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def upsert_cost_rows(session: Session, rows: Iterable[dict]) -> int:
    """Insert cost rows, ignoring duplicates by the unique cell key.

    Uses SQLite's ``INSERT OR IGNORE``; for Postgres we fall back to a
    per-row check (small N expected per run).
    """
    rows = list(rows)
    if not rows:
        return 0
    bind = session.get_bind()
    if bind.dialect.name == "sqlite":
        stmt = sqlite_insert(CostRow).values(rows).prefix_with("OR IGNORE")
        result = session.execute(stmt)
        return result.rowcount or 0

    inserted = 0
    for r in rows:
        exists = (
            session.query(CostRow)
            .filter_by(
                provider=r["provider"],
                account_id=r["account_id"],
                service=r["service"],
                usage_date=r["usage_date"],
                granularity=r["granularity"],
                tag_fingerprint=r["tag_fingerprint"],
            )
            .first()
        )
        if exists is None:
            session.add(CostRow(**r))
            inserted += 1
    return inserted


def upsert_resources(session: Session, rows: Iterable[dict]) -> int:
    """Insert or update resources keyed by ARN."""
    rows = list(rows)
    if not rows:
        return 0
    written = 0
    for r in rows:
        existing = (
            session.query(Resource)
            .filter_by(provider=r["provider"], resource_arn=r["resource_arn"])
            .first()
        )
        if existing is None:
            session.add(Resource(**r))
        else:
            for k, v in r.items():
                setattr(existing, k, v)
        written += 1
    return written
