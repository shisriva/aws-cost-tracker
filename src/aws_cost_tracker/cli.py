"""Click CLI: ``aws-cost`` — init, collect, report, serve."""

from __future__ import annotations

import logging
import sys
from datetime import date, timedelta
from decimal import Decimal

import click
from rich.console import Console
from rich.table import Table

from .aws.session import build_account_session
from .collectors.cost import collect_cost
from .collectors.inventory import collect_inventory
from .config import AppConfig, load_config
from .models import CollectionRun
from .storage import init_db, make_engine, session_scope

console = Console()
log = logging.getLogger("aws_cost_tracker")


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )


@click.group()
@click.option("--config", "config_path", default="config.yaml", show_default=True)
@click.option("-v", "--verbose", is_flag=True, default=False)
@click.pass_context
def main(ctx: click.Context, config_path: str, verbose: bool) -> None:
    """Cost-first AWS usage tracker."""
    _setup_logging(verbose)
    ctx.obj = {"config_path": config_path, "_cache": {}}


def _ctx(ctx: click.Context) -> tuple[AppConfig, object]:
    """Lazy config + engine resolution (so ``--help`` does not require a file)."""
    cache = ctx.obj["_cache"]
    if "config" not in cache:
        cache["config"] = load_config(ctx.obj["config_path"])
        cache["engine"] = make_engine(cache["config"].database_url)
    return cache["config"], cache["engine"]


@main.command()
@click.pass_context
def init(ctx: click.Context) -> None:
    """Create database tables."""
    cfg, engine = _ctx(ctx)
    init_db(engine)
    console.print(f"[green]ok[/] database initialised at {cfg.database_url}")


@main.group()
def collect() -> None:
    """Run collectors."""


@collect.command("cost")
@click.pass_context
def collect_cost_cmd(ctx: click.Context) -> None:
    """Pull Cost Explorer (and optional CUR) data for all configured accounts."""
    cfg, engine = _ctx(ctx)
    init_db(engine)
    total = 0
    with session_scope(engine) as session:
        run = CollectionRun(kind="cost")
        session.add(run)
        session.flush()
        for acct in cfg.accounts:
            acct_session = build_account_session(acct)
            total += collect_cost(session, acct_session, cfg)
        run.status = "ok"
    console.print(f"[green]cost: {total} rows written[/]")


@collect.command("inventory")
@click.pass_context
def collect_inventory_cmd(ctx: click.Context) -> None:
    """Pull EC2 + S3 + tagging inventory for all configured accounts."""
    cfg, engine = _ctx(ctx)
    init_db(engine)
    total = 0
    with session_scope(engine) as session:
        run = CollectionRun(kind="inventory")
        session.add(run)
        session.flush()
        for acct in cfg.accounts:
            acct_session = build_account_session(acct)
            total += collect_inventory(session, acct_session, cfg)
        run.status = "ok"
    console.print(f"[green]inventory: {total} resources written[/]")


@collect.command("all")
@click.pass_context
def collect_all_cmd(ctx: click.Context) -> None:
    """Run cost + inventory collectors."""
    ctx.invoke(collect_cost_cmd)
    ctx.invoke(collect_inventory_cmd)


@main.group()
def report() -> None:
    """Print aggregate reports."""


def _since(days: int) -> date:
    return date.today() - timedelta(days=days)


@report.command("monthly")
@click.option(
    "--by",
    "dimension",
    type=click.Choice(["service", "account_id", "account_name", "region"]),
    default="service",
    show_default=True,
)
@click.option("--days", type=int, default=30, show_default=True)
@click.pass_context
def report_monthly(ctx: click.Context, dimension: str, days: int) -> None:
    from .reports import spend_by, total_spend

    _, engine = _ctx(ctx)
    init_db(engine)
    since = _since(days)
    with session_scope(engine) as session:
        rows = spend_by(session, dimension, since=since)
        total = total_spend(session, since=since)

    table = Table(title=f"Spend last {days} days by {dimension}", show_lines=False)
    table.add_column(dimension, overflow="fold")
    table.add_column("amount", justify="right")
    for row in rows:
        table.add_row(str(row[dimension]), f"{Decimal(row['amount']):,.2f}")
    console.print(table)
    console.print(f"[bold]Total[/]: {total:,.2f}")


@report.command("tag")
@click.argument("tag_key")
@click.option("--days", type=int, default=30, show_default=True)
@click.pass_context
def report_tag(ctx: click.Context, tag_key: str, days: int) -> None:
    """Spend grouped by a chargeback tag (must be in cost_explorer breakdown)."""
    from .reports import spend_by_tag

    _, engine = _ctx(ctx)
    init_db(engine)
    since = _since(days)
    with session_scope(engine) as session:
        rows = spend_by_tag(session, tag_key, since=since)
    table = Table(title=f"Spend last {days} days by tag:{tag_key}")
    table.add_column(tag_key)
    table.add_column("amount", justify="right")
    for row in rows:
        table.add_row(str(row["value"]), f"{Decimal(row['amount']):,.2f}")
    console.print(table)


@report.command("inventory")
@click.pass_context
def report_inventory(ctx: click.Context) -> None:
    from .reports import resource_counts

    _, engine = _ctx(ctx)
    init_db(engine)
    with session_scope(engine) as session:
        rows = resource_counts(session)
    table = Table(title="Inventory")
    table.add_column("resource_type")
    table.add_column("count", justify="right")
    for row in rows:
        table.add_row(row["resource_type"], str(row["count"]))
    console.print(table)


@report.command("reconcile")
@click.argument("tag_key")
@click.option("--days", type=int, default=30, show_default=True)
@click.pass_context
def report_reconcile(ctx: click.Context, tag_key: str, days: int) -> None:
    """Reconcile spend (cost) and resources (inventory) by a tag value."""
    from .reports import reconcile_tag

    _, engine = _ctx(ctx)
    init_db(engine)
    since = _since(days)
    with session_scope(engine) as session:
        rows = reconcile_tag(session, tag_key, since=since)
    table = Table(title=f"Reconcile last {days} days by tag:{tag_key}")
    table.add_column(tag_key)
    table.add_column("amount", justify="right")
    table.add_column("resources", justify="right")
    for row in rows:
        table.add_row(
            str(row["value"]),
            f"{Decimal(row['amount']):,.2f}",
            str(row["resources"]),
        )
    console.print(table)


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8000, show_default=True)
@click.pass_context
def serve(ctx: click.Context, host: str, port: int) -> None:
    """Run the FastAPI dashboard."""
    import uvicorn

    cfg, _ = _ctx(ctx)
    from .api.app import build_app

    app = build_app(cfg)
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
