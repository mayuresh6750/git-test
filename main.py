"""Entry point for Zerodha automated risk management kill-switch."""

from __future__ import annotations

from dataclasses import replace
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from auth import get_authenticated_kite
from config import load_config
from risk_manager import RiskManager


def _to_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def get_open_trade_invested_amount(kite) -> float:
    """Fetches invested amount from currently open positions."""
    positions = kite.positions().get("net", [])
    total_invested = 0.0

    for position in positions:
        quantity = int(_to_float(position.get("quantity"), 0))
        if quantity == 0:
            continue

        buy_value = _to_float(position.get("buy_value"))
        sell_value = _to_float(position.get("sell_value"))
        invested = abs(buy_value - sell_value)

        # Fallback calculation when buy/sell value is zero or unavailable.
        if invested <= 0:
            last_price = _to_float(position.get("last_price"))
            multiplier = _to_float(position.get("multiplier"), 1.0)
            invested = abs(quantity) * last_price * max(multiplier, 1.0)

        total_invested += invested

    return round(total_invested, 2)


def setup_logger(log_level: str) -> logging.Logger:
    """Creates console + file logger."""
    logs_dir = Path(__file__).resolve().parent / "logs"
    logs_dir.mkdir(exist_ok=True)

    logger = logging.getLogger("kite_risk_manager")
    logger.setLevel(getattr(logging, log_level, logging.INFO))

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if not logger.handlers:
        # Show logs in terminal.
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        # Also save logs in logs/risk_manager.log.
        file_handler = RotatingFileHandler(
            logs_dir / "risk_manager.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def main() -> None:
    """Loads config, authenticates, and starts monitoring."""
    config = load_config()
    logger = setup_logger(config.log_level)

    logger.info("Initializing Zerodha risk manager...")

    kite = get_authenticated_kite()

    invested_amount = get_open_trade_invested_amount(kite)
    if invested_amount <= 0:
        raise ValueError("No open position found. Start a trade first, then run risk manager.")

    loss_limit = -(invested_amount * config.loss_limit_percent / 100.0)
    profit_target = invested_amount * config.profit_target_percent / 100.0
    runtime_config = replace(config, loss_limit=loss_limit, profit_target=profit_target)

    logger.info(
        "Using open-trade invested amount %.2f | Loss limit %.2f (%s%%) | Profit target %.2f (%s%%)",
        invested_amount,
        loss_limit,
        config.loss_limit_percent,
        profit_target,
        config.profit_target_percent,
    )

    RiskManager(kite=kite, config=runtime_config, logger=logger).monitor_pnl()


if __name__ == "__main__":
    main()


##Mayuresh has developed this
