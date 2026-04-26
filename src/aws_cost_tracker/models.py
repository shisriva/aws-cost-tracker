"""SQLAlchemy models.

The schema intentionally favours a normalised ``CostRow`` so additional
providers (Azure / GCP) can plug into the same table later without UI changes.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    kind: Mapped[str] = mapped_column(String(32))  # cost | inventory
    status: Mapped[str] = mapped_column(String(16), default="running")
    notes: Mapped[str | None] = mapped_column(String(512), nullable=True)


class CostRow(Base):
    """One day (or month) of cost for a (provider, account, service, tags) cell."""

    __tablename__ = "cost_rows"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "account_id",
            "service",
            "usage_date",
            "granularity",
            "tag_fingerprint",
            name="uq_cost_cell",
        ),
        Index("ix_cost_account_date", "account_id", "usage_date"),
        Index("ix_cost_service_date", "service", "usage_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), default="aws")
    account_id: Mapped[str] = mapped_column(String(32))
    account_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    service: Mapped[str] = mapped_column(String(128))
    region: Mapped[str | None] = mapped_column(String(32), nullable=True)
    usage_date: Mapped[date] = mapped_column(Date)
    granularity: Mapped[str] = mapped_column(String(8), default="DAILY")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    tags: Mapped[dict] = mapped_column(JSON, default=dict)
    tag_fingerprint: Mapped[str] = mapped_column(String(64), default="")
    source: Mapped[str] = mapped_column(String(16), default="cost_explorer")
    inserted_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


class Resource(Base):
    """Inventory of cloud resources, joined to cost rows by account + tags."""

    __tablename__ = "resources"
    __table_args__ = (
        UniqueConstraint("provider", "resource_arn", name="uq_resource_arn"),
        Index("ix_resource_account_type", "account_id", "resource_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), default="aws")
    account_id: Mapped[str] = mapped_column(String(32))
    region: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resource_type: Mapped[str] = mapped_column(String(64))  # ec2.instance | s3.bucket
    resource_id: Mapped[str] = mapped_column(String(256))
    resource_arn: Mapped[str] = mapped_column(String(512))
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tags: Mapped[dict] = mapped_column(JSON, default=dict)
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
