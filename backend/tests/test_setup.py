"""Milestone 1 checks: configuration, app start-up and architecture boundaries."""

import pathlib

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app

AI_ENV = ("AI_API_BASE_URL", "AI_MODEL", "AI_EFFORT", "AI_TIMEOUT_SECONDS", "MCP_SERVER_URL")


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch):
    for name in AI_ENV:
        monkeypatch.delenv(name, raising=False)


def test_health_reports_missing_dependencies():
    settings = Settings(
        _env_file=None,
        mcp_server_url="http://127.0.0.1:1/mcp",
        ai_api_base_url="http://127.0.0.1:1",
    )
    with TestClient(create_app(settings)) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json() | {"version": None} == {
        "status": "degraded",
        "service": "expense-tracker-backend",
        "version": None,
        "mcp_server": "unavailable",
        "ai_api": "unavailable",
    }


def test_ai_defaults_match_contract():
    s = Settings(_env_file=None)
    assert s.ai_model == "claude-haiku-5-5"
    assert s.ai_effort == "medium"
    assert s.ai_generate_url == "http://127.0.0.1:8791/generate"


def test_ai_base_url_from_environment(monkeypatch):
    monkeypatch.setenv("AI_API_BASE_URL", "http://192.168.1.20:9000/")
    s = Settings(_env_file=None)
    assert s.ai_generate_url == "http://192.168.1.20:9000/generate"


@pytest.mark.parametrize(
    ("name", "value"),
    [("AI_EFFORT", "extreme"), ("AI_API_BASE_URL", "not-a-url"), ("AI_TIMEOUT_SECONDS", "0")],
)
def test_invalid_settings_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_backend_never_imports_spreadsheet_libraries():
    """Architecture rule: only the MCP server may touch the spreadsheet."""
    app_dir = pathlib.Path(__file__).resolve().parents[1] / "app"
    offenders = [
        str(p.relative_to(app_dir))
        for p in app_dir.rglob("*.py")
        if any(m in p.read_text() for m in ("import openpyxl", "from openpyxl", "expense_mcp"))
    ]
    assert offenders == []
