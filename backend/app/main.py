"""FastAPI application factory.

Run in development:
    cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100 --reload
"""

import logging

from fastapi import FastAPI

from app import __version__
from app.api import health
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = FastAPI(title="AI Expense Tracker API", version=__version__)
    app.include_router(health.router)
    return app


app = create_app()
