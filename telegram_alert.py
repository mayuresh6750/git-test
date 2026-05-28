"""Telegram utility for sending risk alerts."""

from __future__ import annotations

import logging
import time
from typing import Optional

import requests


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    message: str,
    max_retries: int = 3,
    retry_delay_seconds: int = 2,
    logger: Optional[logging.Logger] = None,
) -> bool:
    """Sends one Telegram message with retries."""
    log = logger or logging.getLogger(__name__)

    if not bot_token or not chat_id:
        log.warning("Telegram token/chat id missing. Skipping Telegram alert.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}

    for attempt in range(1, max_retries + 1):
        try:
            response = requests.post(url, json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()
            if data.get("ok"):
                log.info("Telegram alert sent successfully.")
                return True

            log.error("Telegram API error: %s", data)
        except requests.RequestException as exc:
            log.warning(
                "Telegram send failed (attempt %s/%s): %s",
                attempt,
                max_retries,
                exc,
            )

        if attempt < max_retries:
            time.sleep(retry_delay_seconds)

    log.error("Failed to send Telegram alert after %s attempts.", max_retries)
    return False
