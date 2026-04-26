"""Configuration loader.

The config file is YAML and validated with pydantic so misconfigured runs fail
fast with a clear message.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class AccountConfig(BaseModel):
    name: str
    profile: str | None = None
    role_arn: str | None = None
    external_id: str | None = None


class CostExplorerConfig(BaseModel):
    enabled: bool = True
    granularity: str = "DAILY"
    metrics: list[str] = Field(default_factory=lambda: ["UnblendedCost"])
    group_by: list[dict[str, str]] = Field(
        default_factory=lambda: [
            {"dimension": "SERVICE"},
            {"dimension": "LINKED_ACCOUNT"},
        ]
    )

    @field_validator("granularity")
    @classmethod
    def _granularity(cls, v: str) -> str:
        v = v.upper()
        if v not in {"DAILY", "MONTHLY", "HOURLY"}:
            raise ValueError("granularity must be DAILY, MONTHLY, or HOURLY")
        return v


class CurConfig(BaseModel):
    enabled: bool = False
    s3_bucket: str = ""
    s3_prefix: str = ""
    report_name: str = ""
    athena_database: str = ""
    athena_workgroup: str = "primary"


class InventoryServiceConfig(BaseModel):
    enabled: bool = True
    regions: list[str] = Field(default_factory=list)


class InventoryConfig(BaseModel):
    ec2: InventoryServiceConfig = Field(default_factory=InventoryServiceConfig)
    s3: InventoryServiceConfig = Field(default_factory=InventoryServiceConfig)
    tagging_api: InventoryServiceConfig = Field(default_factory=InventoryServiceConfig)


class AppConfig(BaseModel):
    database_url: str = "sqlite:///aws-cost-tracker.sqlite"
    lookback_days: int = 90
    chargeback_tags: list[str] = Field(
        default_factory=lambda: [
            "CostCenter",
            "Team",
            "Service",
            "Environment",
            "ProductionLine",
        ]
    )
    cost_explorer: CostExplorerConfig = Field(default_factory=CostExplorerConfig)
    cur: CurConfig = Field(default_factory=CurConfig)
    inventory: InventoryConfig = Field(default_factory=InventoryConfig)
    accounts: list[AccountConfig] = Field(
        default_factory=lambda: [AccountConfig(name="default")]
    )

    @field_validator("lookback_days")
    @classmethod
    def _lookback(cls, v: int) -> int:
        if v < 1 or v > 400:
            raise ValueError("lookback_days must be between 1 and 400")
        return v


def _expand_env(value: Any) -> Any:
    """Replace strings of the form $VAR with environment values."""
    if isinstance(value, str) and value.startswith("$"):
        return os.environ.get(value[1:], value)
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    return value


def load_config(path: str | os.PathLike[str] = "config.yaml") -> AppConfig:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"Config file not found: {p}. Copy config.example.yaml and edit it."
        )
    with p.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    raw = _expand_env(raw)
    return AppConfig.model_validate(raw)
