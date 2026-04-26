"""FastAPI dashboard exposing the same reports as the CLI."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from ..config import AppConfig
from ..reports import (
    daily_trend,
    resource_counts,
    spend_by,
    spend_by_tag,
    total_spend,
)
from ..storage import init_db, make_engine, session_scope

TEMPLATES_DIR = Path(__file__).parent / "templates"


def build_app(cfg: AppConfig) -> FastAPI:
    engine = make_engine(cfg.database_url)
    init_db(engine)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    app = FastAPI(title="aws-cost-tracker", version="0.1.0")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, days: int = 30):
        since = date.today() - timedelta(days=days)
        with session_scope(engine) as session:
            ctx = {
                "request": request,
                "days": days,
                "total": total_spend(session, since=since),
                "by_service": spend_by(session, "service", since=since, limit=10),
                "by_account": spend_by(session, "account_id", since=since, limit=10),
                "trend": daily_trend(session, days=days),
                "resources": resource_counts(session),
                "tag_breakdowns": {
                    tag: spend_by_tag(session, tag, since=since)
                    for tag in cfg.chargeback_tags
                },
            }
        return templates.TemplateResponse("index.html", ctx)

    @app.get("/api/spend")
    def api_spend(by: str = "service", days: int = 30):
        since = date.today() - timedelta(days=days)
        with session_scope(engine) as session:
            rows = spend_by(session, by, since=since)
        return JSONResponse(
            [{**r, "amount": float(Decimal(r["amount"]))} for r in rows]
        )

    @app.get("/api/trend")
    def api_trend(days: int = 30):
        with session_scope(engine) as session:
            rows = daily_trend(session, days=days)
        return JSONResponse(
            [{**r, "amount": float(Decimal(r["amount"]))} for r in rows]
        )

    return app
