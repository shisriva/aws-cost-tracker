from __future__ import annotations

import os
from pathlib import Path

import pytest

from aws_cost_tracker.config import AppConfig, AccountConfig
from aws_cost_tracker.storage import init_db, make_engine


@pytest.fixture(autouse=True)
def _aws_creds(monkeypatch):
    """moto requires fake credentials in env to look credible."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    yield


@pytest.fixture()
def tmp_db(tmp_path: Path):
    url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    engine = make_engine(url)
    init_db(engine)
    return engine


@pytest.fixture()
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        database_url=f"sqlite:///{tmp_path / 'cfg.sqlite'}",
        lookback_days=7,
        chargeback_tags=["CostCenter", "ProductionLine"],
        accounts=[AccountConfig(name="default")],
    )
