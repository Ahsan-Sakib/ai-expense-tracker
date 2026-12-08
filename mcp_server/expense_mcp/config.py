"""MCP server settings, read from the environment and (in development) ``mcp_server/.env``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MCP_SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = MCP_SERVER_DIR.parent
DEFAULT_EXPENSES_FILE = REPO_ROOT / "data" / "expenses.xlsx"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=MCP_SERVER_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    expenses_file: Path = DEFAULT_EXPENSES_FILE
    mcp_host: str = "127.0.0.1"
    mcp_port: int = Field(default=8101, ge=1, le=65535)
    mcp_path: str = "/mcp"
    lock_timeout_seconds: float = Field(default=10.0, gt=0)
    max_backups: int = Field(default=50, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("expenses_file")
    @classmethod
    def _must_be_xlsx(cls, v: Path) -> Path:
        v = v.expanduser()
        if v.suffix.lower() != ".xlsx":
            raise ValueError("EXPENSES_FILE must point to an .xlsx file")
        return v.resolve()

    @field_validator("mcp_path")
    @classmethod
    def _path_starts_with_slash(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError("MCP_PATH must start with '/'")
        return v

    @property
    def lock_file(self) -> Path:
        return self.expenses_file.with_name(self.expenses_file.name + ".lock")

    @property
    def backup_dir(self) -> Path:
        return self.expenses_file.parent / "backups"


@lru_cache
def get_settings() -> Settings:
    return Settings()
