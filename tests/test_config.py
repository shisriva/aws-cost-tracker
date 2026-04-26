from __future__ import annotations

from pathlib import Path

import pytest

from aws_cost_tracker.config import load_config


def test_load_example(tmp_path: Path):
    src = Path(__file__).resolve().parents[1] / "config.example.yaml"
    dest = tmp_path / "config.yaml"
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    cfg = load_config(dest)
    assert cfg.cost_explorer.enabled is True
    assert "CostCenter" in cfg.chargeback_tags
    assert cfg.accounts[0].name == "default"


def test_invalid_granularity(tmp_path: Path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("cost_explorer:\n  granularity: WEEKLY\n", encoding="utf-8")
    with pytest.raises(Exception):
        load_config(cfg)
