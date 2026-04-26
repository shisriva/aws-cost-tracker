from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from aws_cost_tracker.cli import main


def _write_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        f"""
database_url: "sqlite:///{(tmp_path / 'db.sqlite').as_posix()}"
lookback_days: 7
chargeback_tags: [CostCenter]
cost_explorer:
  enabled: true
  granularity: DAILY
inventory:
  ec2: {{ enabled: false, regions: [] }}
  s3: {{ enabled: false, regions: [] }}
  tagging_api: {{ enabled: false, regions: [] }}
accounts:
  - name: default
""",
        encoding="utf-8",
    )
    return cfg


def test_cli_init_creates_db(tmp_path: Path):
    cfg = _write_config(tmp_path)
    runner = CliRunner()
    result = runner.invoke(main, ["--config", str(cfg), "init"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "db.sqlite").exists()


def test_cli_report_runs_on_empty_db(tmp_path: Path):
    cfg = _write_config(tmp_path)
    runner = CliRunner()
    runner.invoke(main, ["--config", str(cfg), "init"])
    result = runner.invoke(main, ["--config", str(cfg), "report", "monthly"])
    assert result.exit_code == 0, result.output
    assert "Total" in result.output
