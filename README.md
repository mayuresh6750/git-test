# Zerodha Automated Risk Management System (Kite Connect)

This project is a beginner-friendly Python automation script that monitors your live Zerodha P&L and triggers a **kill switch** when your daily loss limit or profit target is reached.

When kill switch triggers, it will:
- Exit all open positions using MARKET orders
- Cancel all pending orders
- Send Telegram alert
- Stop the script

## Project Structure

```text
project/
├── main.py
├── auth.py
├── risk_manager.py
├── telegram_alert.py
├── config.py
├── requirements.txt
├── .env
└── logs/
```

## 1) Install Dependencies

```bash
pip install -r requirements.txt
```

## 2) Configure .env

Open `.env` and fill values:

```env
API_KEY=
API_SECRET=
ACCESS_TOKEN=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
LOSS_LIMIT=-1500
PROFIT_TARGET=3000
POLL_INTERVAL_SECONDS=5
MAX_RETRIES=3
RETRY_DELAY_SECONDS=2
LOG_LEVEL=INFO
```

## 3) Generate Access Token (Manual Login Flow)

### Step A: Print Kite login URL

```bash
python auth.py --login-url
```

Open the URL in browser and login to Zerodha.

### Step B: Capture request_token

After login, Zerodha redirects to your configured redirect URL.
The redirected URL looks like:

```text
https://your-redirect-url.com/?request_token=xxxxxx&action=login&status=success
```

Copy only the `request_token` value.

### Step C: Generate and store ACCESS_TOKEN

```bash
python auth.py --request-token <PASTE_REQUEST_TOKEN_HERE>
```

This saves `ACCESS_TOKEN` automatically into `.env`.

## 4) Run Risk Manager

```bash
python main.py
```

The script will poll positions every 5 seconds (default) and print live logs.

## Core Functions Included

- `generate_session()` in `auth.py`
- `get_positions()` in `risk_manager.py`
- `calculate_total_pnl()` in `risk_manager.py`
- `exit_all_positions()` in `risk_manager.py`
- `cancel_all_orders()` in `risk_manager.py`
- `send_telegram_message()` in `telegram_alert.py`
- `monitor_pnl()` in `risk_manager.py`

## File-by-File Explanation

- `config.py`
  - Loads all settings from `.env`
  - Validates required keys like `API_KEY`, `API_SECRET`

- `auth.py`
  - Prints login URL
  - Generates access token from request token using official Kite API `generate_session`
  - Saves access token into `.env`

- `telegram_alert.py`
  - Sends Telegram messages with retry support
  - Handles network errors safely

- `risk_manager.py`
  - Fetches live positions
  - Calculates total P&L
  - Triggers kill switch at loss/profit threshold
  - Exits all positions (BUY/SELL handled correctly)
  - Cancels pending orders

- `main.py`
  - Sets up console + file logging
  - Authenticates Kite client
  - Starts monitor loop

- `logs/`
  - Stores rotating log file `risk_manager.log`

## Retry and Auto-Reconnect Behavior

- Every Kite API call in risk manager goes through a retry wrapper.
- Temporary API/network failures are retried based on:
  - `MAX_RETRIES`
  - `RETRY_DELAY_SECONDS`

## Example Terminal Output

```text
2026-05-26 09:15:00 | INFO | kite_risk_manager | Initializing Zerodha risk manager...
2026-05-26 09:15:00 | INFO | kite_risk_manager | Starting live P&L monitor. Loss limit=-1500.00 | Profit target=3000.00
2026-05-26 09:15:05 | INFO | kite_risk_manager | Live Total P&L: -450.25
2026-05-26 09:15:10 | INFO | kite_risk_manager | Live Total P&L: -1520.80
2026-05-26 09:15:10 | CRITICAL | kite_risk_manager | KILL SWITCH TRIGGERED: Daily loss limit reached | P&L=-1520.80
2026-05-26 09:15:10 | INFO | kite_risk_manager | Exiting position: NSE INFY qty=10 product=MIS
2026-05-26 09:15:11 | INFO | kite_risk_manager | Cancelled order: 251234567890123
2026-05-26 09:15:12 | INFO | kite_risk_manager | Telegram alert sent successfully.
2026-05-26 09:15:12 | INFO | kite_risk_manager | Risk manager stopped.
```

## Safety Notes

- Use this in live market only after testing in small quantity or paper environment.
- Keep your API credentials secret.
- `.env` should not be committed to public repositories.
