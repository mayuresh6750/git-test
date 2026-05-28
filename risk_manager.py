"""Main risk monitoring engine for live Zerodha P&L kill switch."""

from __future__ import annotations

import logging
import time
from datetime import datetime
from threading import Event
from typing import Any, Dict, List

from kiteconnect import KiteConnect

from config import AppConfig
from telegram_alert import send_telegram_message


KILL_SWITCH_EXIT_TAG = "KILL_SWITCH_EXIT"


class RiskManager:
    """Monitors P&L and triggers kill switch."""

    def __init__(self, kite: KiteConnect, config: AppConfig, logger: logging.Logger) -> None:
        self.kite = kite
        self.config = config
        self.logger = logger
        self.stop_event = Event()

    def _retry_api_call(self, func, *args, **kwargs):
        """Simple retry wrapper for API calls."""
        for attempt in range(1, self.config.max_retries + 1):
            try:
                return func(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self.logger.warning(
                    "API call failed (attempt %s/%s): %s",
                    attempt,
                    self.config.max_retries,
                    exc,
                )
                if attempt == self.config.max_retries:
                    raise
                time.sleep(self.config.retry_delay_seconds)

    def get_positions(self) -> List[Dict[str, Any]]:
        """Fetches live net positions from Kite API."""
        positions_response = self._retry_api_call(self.kite.positions)
        return positions_response.get("net", [])

    def calculate_total_pnl(self, positions: List[Dict[str, Any]]) -> float:
        """Calculates total P&L from all positions."""
        total = 0.0
        field_name = "m2m" if self.config.pnl_mode == "m2m" else "pnl"
        for position in positions:
            total += float(position.get(field_name, 0.0))
        return round(total, 2)

    @staticmethod
    def _round_to_tick(price: float, tick_size: float = 0.05) -> float:
        """Rounds price to nearest exchange tick size."""
        if tick_size <= 0:
            tick_size = 0.05
        return round(round(price / tick_size) * tick_size, 2)

    def _fallback_limit_price(self, transaction_type: str, ltp: float) -> float:
        """Builds fallback limit price when market order is blocked."""
        ltp = ltp if ltp > 0 else 1.0
        buffer_pct = max(self.config.exit_limit_buffer_pct, 0.5) / 100.0
        if transaction_type == KiteConnect.TRANSACTION_TYPE_BUY:
            return self._round_to_tick(ltp * (1 + buffer_pct))
        return self._round_to_tick(ltp * (1 - buffer_pct))

    @staticmethod
    def _is_market_protection_error(exc: Exception) -> bool:
        return "market orders without market protection are not allowed" in str(exc).lower()

    @staticmethod
    def _is_ip_whitelist_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "no ips configured for this app" in msg or "is not allowed to place orders for this app" in msg

    def exit_all_positions(self) -> None:
        """Exits all open positions."""
        positions = self.get_positions()

        for position in positions:
            quantity = int(position.get("quantity", 0))
            if quantity == 0:
                continue

            transaction_type = (
                KiteConnect.TRANSACTION_TYPE_SELL
                if quantity > 0
                else KiteConnect.TRANSACTION_TYPE_BUY
            )

            exchange = position.get("exchange")
            tradingsymbol = position.get("tradingsymbol")
            product = position.get("product")

            self.logger.info(
                "Exiting position: %s %s qty=%s product=%s",
                exchange,
                tradingsymbol,
                abs(quantity),
                product,
            )

            try:
                self._retry_api_call(
                    self.kite.place_order,
                    variety=KiteConnect.VARIETY_REGULAR,
                    exchange=exchange,
                    tradingsymbol=tradingsymbol,
                    transaction_type=transaction_type,
                    quantity=abs(quantity),
                    product=product,
                    order_type=KiteConnect.ORDER_TYPE_MARKET,
                    validity=KiteConnect.VALIDITY_DAY,
                    tag=KILL_SWITCH_EXIT_TAG,
                )
                self.logger.info("Market exit order placed for %s", tradingsymbol)
            except Exception as exc:  # noqa: BLE001
                if not self._is_market_protection_error(exc):
                    raise

                ltp = float(position.get("last_price", 0.0) or 0.0)
                fallback_price = self._fallback_limit_price(transaction_type, ltp)
                self.logger.warning(
                    "Market exit blocked, placing LIMIT fallback at %.2f for %s",
                    fallback_price,
                    tradingsymbol,
                )
                self._retry_api_call(
                    self.kite.place_order,
                    variety=KiteConnect.VARIETY_REGULAR,
                    exchange=exchange,
                    tradingsymbol=tradingsymbol,
                    transaction_type=transaction_type,
                    quantity=abs(quantity),
                    product=product,
                    order_type=KiteConnect.ORDER_TYPE_LIMIT,
                    price=fallback_price,
                    validity=KiteConnect.VALIDITY_DAY,
                    tag=KILL_SWITCH_EXIT_TAG,
                )
                self.logger.info("Limit fallback exit order placed for %s", tradingsymbol)

    def cancel_all_orders(self) -> None:
        """Cancels all cancellable open/pending orders."""
        orders = self._retry_api_call(self.kite.orders)
        cancellable_status = {
            "OPEN",
            "TRIGGER PENDING",
            "AMO REQ RECEIVED",
            "MODIFY VALIDATION PENDING",
            "OPEN PENDING",
        }

        for order in orders:
            status = str(order.get("status", "")).upper()
            if status not in cancellable_status:
                continue

            if str(order.get("tag", "")).upper() == KILL_SWITCH_EXIT_TAG:
                self.logger.info("Skipping cancel for kill-switch exit order: %s", order.get("order_id"))
                continue

            order_id = order.get("order_id")
            variety = order.get("variety", KiteConnect.VARIETY_REGULAR)

            try:
                self._retry_api_call(self.kite.cancel_order, variety=variety, order_id=order_id)
                self.logger.info("Cancelled order: %s", order_id)
            except Exception as exc:  # noqa: BLE001
                self.logger.error("Failed to cancel order %s: %s", order_id, exc)

    def _trigger_kill_switch(self, reason: str, total_pnl: float) -> None:
        """Runs all protective steps and then stops monitoring."""
        self.logger.critical("KILL SWITCH TRIGGERED: %s | P&L=%.2f", reason, total_pnl)

        try:
            self.exit_all_positions()
        except Exception as exc:  # noqa: BLE001
            self.logger.error("Error while exiting positions: %s", exc)
            if self._is_ip_whitelist_error(exc):
                self.logger.critical(
                    "KILL SWITCH could not square off because current source IP is not whitelisted. "
                    "Update IP Whitelist in Kite developer profile immediately."
                )

        try:
            self.cancel_all_orders()
        except Exception as exc:  # noqa: BLE001
            self.logger.error("Error while cancelling orders: %s", exc)

        alert_message = (
            f"[KITE RISK MANAGER] Kill switch triggered.\n"
            f"Reason: {reason}\n"
            f"Total P&L: {total_pnl:.2f}\n"
            f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        send_telegram_message(
            bot_token=self.config.telegram_bot_token,
            chat_id=self.config.telegram_chat_id,
            message=alert_message,
            max_retries=self.config.max_retries,
            retry_delay_seconds=self.config.retry_delay_seconds,
            logger=self.logger,
        )

        self.stop_event.set()

    def monitor_pnl(self) -> None:
        """Continuously monitors P&L and triggers risk actions when needed."""
        self.logger.info(
            "Starting live P&L monitor. Loss limit=%.2f | Profit target=%.2f",
            self.config.loss_limit,
            self.config.profit_target,
        )

        while not self.stop_event.is_set():
            try:
                positions = self.get_positions()
                total_pnl = self.calculate_total_pnl(positions)
                raw_m2m = round(sum(float(p.get("m2m", 0.0)) for p in positions), 2)
                raw_pnl = round(sum(float(p.get("pnl", 0.0)) for p in positions), 2)
                self.logger.info(
                    "Live Total P&L: %.2f (mode=%s, m2m=%.2f, pnl=%.2f)",
                    total_pnl,
                    self.config.pnl_mode,
                    raw_m2m,
                    raw_pnl,
                )

                if total_pnl <= self.config.loss_limit:
                    self._trigger_kill_switch("Daily loss limit reached", total_pnl)
                    break

                if total_pnl >= self.config.profit_target:
                    self._trigger_kill_switch("Daily profit target reached", total_pnl)
                    break

            except Exception as exc:  # noqa: BLE001
                self.logger.exception("Monitor loop error: %s", exc)

            time.sleep(self.config.poll_interval_seconds)

        self.logger.info("Risk manager stopped.")
