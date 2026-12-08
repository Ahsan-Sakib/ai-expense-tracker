"""Backend settings, read only from the environment and (in development) ``backend/.env``.

No credentials or endpoints are hardcoded for production: every external address is a setting.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # ---- AI API: POST {ai_api_base_url}/generate ----
    ai_api_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8791")
    ai_model: str = Field(default="claude-haiku-5-5", min_length=1)
    ai_effort: Effort = "medium"
    ai_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    ai_timeout_seconds: float = Field(default=120.0, gt=0)

    # ---- Conversation context (in memory) ----
    conversation_max_messages: int = Field(default=20, ge=2)
    conversation_max_count: int = Field(default=500, ge=1)

    # ---- Chat workflow ----
    confirmation_ttl_seconds: int = Field(default=600, ge=10)
    ai_replies: bool = True  # let the AI phrase answers to data questions

    # ---- MCP server (Streamable HTTP) ----
    mcp_server_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8101/mcp")
    mcp_timeout_seconds: float = Field(default=15.0, gt=0)
    mcp_cache_seconds: float = Field(default=300.0, ge=0)
    mcp_tool_allowlist: str = (
        "add_expense,list_expenses,get_expense,update_expense,delete_expense,search_expenses,"
        "get_total_expense,get_category_summary,get_monthly_summary,get_recent_expenses,"
        "get_spending_trend"
    )

    @property
    def allowed_tools(self) -> frozenset[str]:
        return frozenset(t.strip() for t in self.mcp_tool_allowlist.split(",") if t.strip())

    @field_validator("ai_api_base_url", mode="before")
    @classmethod
    def _strip_trailing_slash(cls, v: object) -> object:
        return v.rstrip("/") if isinstance(v, str) else v

    @property
    def ai_generate_url(self) -> str:
        return str(self.ai_api_base_url).rstrip("/") + "/generate"


@lru_cache
def get_settings() -> Settings:
    return Settings()
