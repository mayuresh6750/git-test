"""Configuration loader for the Zerodha risk management system."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load all environment variables from .env file into process environment.
ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


@dataclass(frozen=True)
class AppConfig:
    """Stores all runtime settings in one strongly-typed object."""

    api_key: str
    api_secret: str
    access_token: str
    telegram_bot_token: str
    telegram_chat_id: str
    loss_limit_percent: float
    profit_target_percent: float
    loss_limit: float
    profit_target: float
    poll_interval_seconds: int
    max_retries: int
    retry_delay_seconds: int
    log_level: str
    pnl_mode: str
    exit_limit_buffer_pct: float


def _get_env(name: str, default: str | None = None, required: bool = False) -> str:
    """Reads one environment variable and validates required fields."""
    value = os.getenv(name, default)
    if required and (value is None or value.strip() == ""):
        raise ValueError(f"Missing required environment variable: {name}")
    return "" if value is None else value.strip()


def get_required_env(name: str) -> str:
    """Public helper for modules that only need one required env variable."""
    return _get_env(name, required=True)


def load_config() -> AppConfig:
    """Loads and validates all config values from environment variables."""
    pnl_mode = _get_env("PNL_MODE", default="m2m").lower()
    if pnl_mode not in {"m2m", "pnl"}:
        raise ValueError("PNL_MODE must be either 'm2m' or 'pnl'")

    # Limits are calculated from live account funds at runtime.
    loss_limit_percent = float(_get_env("LOSS_LIMIT_PERCENT", default="50"))
    profit_target_percent = float(_get_env("PROFIT_TARGET_PERCENT", default="80"))

    return AppConfig(
        api_key=_get_env("API_KEY", required=True),
        api_secret=_get_env("API_SECRET", required=True),
        access_token=_get_env("ACCESS_TOKEN", default=""),
        telegram_bot_token=_get_env("TELEGRAM_BOT_TOKEN", default=""),
        telegram_chat_id=_get_env("TELEGRAM_CHAT_ID", default=""),
        loss_limit_percent=loss_limit_percent,
        profit_target_percent=profit_target_percent,
        loss_limit=float(_get_env("LOSS_LIMIT", default="-1000")),
        profit_target=float(_get_env("PROFIT_TARGET", default="1000")),
        poll_interval_seconds=int(_get_env("POLL_INTERVAL_SECONDS", default="5")),
        max_retries=int(_get_env("MAX_RETRIES", default="3")),
        retry_delay_seconds=int(_get_env("RETRY_DELAY_SECONDS", default="2")),
        log_level=_get_env("LOG_LEVEL", default="INFO").upper(),
        pnl_mode=pnl_mode,
        exit_limit_buffer_pct=float(_get_env("EXIT_LIMIT_BUFFER_PCT", default="5")),
    )
