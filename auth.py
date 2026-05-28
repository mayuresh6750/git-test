"""Authentication helpers for Zerodha Kite Connect."""

from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import set_key
from kiteconnect import KiteConnect
from kiteconnect.exceptions import TokenException

from config import get_required_env, load_config


ENV_FILE = Path(__file__).resolve().parent / ".env"


def get_login_url(api_key: str) -> str:
    """Returns Zerodha login URL where user can authenticate manually."""
    kite = KiteConnect(api_key=api_key)
    return kite.login_url()


def generate_session(request_token: str) -> str:
    """Generates access token from request token and saves it into .env."""
    config = load_config()
    # Create Kite client with API key from .env.
    kite = KiteConnect(api_key=config.api_key)

    # Exchange short-lived request_token for access_token.
    session_data = kite.generate_session(request_token, api_secret=config.api_secret)
    access_token = session_data["access_token"]

    # Persist token so main script can run without regenerating token every time.
    set_key(str(ENV_FILE), "ACCESS_TOKEN", access_token)
    return access_token


def get_authenticated_kite() -> KiteConnect:
    """Returns authenticated KiteConnect client using API key + access token."""
    config = load_config()

    if not config.access_token:
        raise ValueError(
            "ACCESS_TOKEN is empty. Run: python auth.py --request-token <token>"
        )

    kite = KiteConnect(api_key=config.api_key)
    # Attach access token so all further API calls are authorized.
    kite.set_access_token(config.access_token)
    return kite


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kite authentication helper")
    parser.add_argument(
        "--login-url",
        action="store_true",
        help="Print Zerodha login URL to get request_token manually",
    )
    parser.add_argument(
        "--request-token",
        type=str,
        help="Generate and save access token using request_token",
    )
    parser.add_argument(
        "--redirect-url",
        type=str,
        help="Paste full redirect URL; script will auto-extract request_token",
    )
    return parser


def _extract_request_token_from_url(redirect_url: str) -> str:
    """Extracts request_token query param from full redirect URL."""
    parsed = urlparse(redirect_url)
    query = parse_qs(parsed.query)
    values = query.get("request_token", [])
    if not values or not values[0].strip():
        raise ValueError("request_token not found in provided redirect URL")
    return values[0].strip()


def _print_token_saved(token: str) -> None:
    """Prints a simple success message after saving token."""
    print("Access token generated and stored in .env successfully.")
    print(f"ACCESS_TOKEN={token}")


def _cli() -> None:
    # Command-line helper for manual Kite login flow.
    parser = _build_parser()
    args = parser.parse_args()

    if args.login_url:
        try:
            api_key = get_required_env("API_KEY")
        except ValueError as exc:
            print(f"Error: {exc}")
            print("Please set API_KEY in .env and run again.")
            return

        print("Open this URL in your browser and login:")
        print(get_login_url(api_key))
        return

    if args.request_token:
        try:
            _print_token_saved(generate_session(args.request_token))
        except TokenException:
            print("Error: request_token is invalid or expired.")
            print("Please run login again and use the latest request_token immediately.")
        return

    if args.redirect_url:
        try:
            extracted_token = _extract_request_token_from_url(args.redirect_url)
            _print_token_saved(generate_session(extracted_token))
        except ValueError as exc:
            print(f"Error: {exc}")
        except TokenException:
            print("Error: request_token is invalid or expired.")
            print("Please run login again and use the latest redirect URL immediately.")
        except Exception as exc:  # noqa: BLE001
            print(f"Unexpected error while generating access token: {exc}")
        return

    parser.print_help()


if __name__ == "__main__":
    _cli()
