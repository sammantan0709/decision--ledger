# decision--ledger

A lightweight Python CLI to capture daily decisions and business progress in Google Sheets.

## Features

- `ledger log-trade`: log buy/sell trades with reasoning.
- `ledger log-purchase`: track purchases with urgency and spending alerts.
- `ledger log-progress`: track business work output and momentum score.
- `ledger report --week`: quick weekly totals + daily summary.

## Install

```bash
pip install -r requirements.txt
./scripts/install.sh
```

This creates:

- `~/.decision-ledger/ledger.py`
- `~/bin/ledger` (symlink)

## Setup

1. Create a Google Spreadsheet and copy its ID from the URL.
2. Place credentials at `~/.decision-ledger/credentials.json`.
   - Service account JSON is supported.
   - OAuth client credentials are supported (token stored in `~/.decision-ledger/authorized_user.json`).
3. Initialize config and headers:

```bash
ledger init --spreadsheet-id <YOUR_SPREADSHEET_ID> --spending-alert-threshold 100
```

This creates tabs and headers:

- `trades`: `timestamp | ticker | action | shares | price | total | reasoning | outcome`
- `purchases`: `timestamp | amount | category | item | urgency | reasoning | regret`
- `business_progress`: `timestamp | hours | activity | output | momentum_score`

## Usage

```bash
ledger log-trade --ticker AAPL --action buy --shares 10 --price 175.50 --reason "breakout pattern"
ledger log-purchase --amount 89.99 --category "tech" --item "wireless mouse" --urgency 3 --reason "needed for workflow"
ledger log-progress --hours 2 --activity "researched AI trends" --output "3 video ideas"
ledger report --week
```

## Notes

- Default spending alert threshold: `$100`.
- `report` is intentionally lightweight; complex analytics are out of scope.
