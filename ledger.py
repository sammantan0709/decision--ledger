#!/usr/bin/env python3
"""Decision Ledger CLI.

A lightweight CLI for logging trades, purchases, and business progress to Google Sheets.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import gspread
except ImportError as exc:  # pragma: no cover
    print("gspread is required. Install with: pip install gspread google-auth", file=sys.stderr)
    raise

APP_DIR = Path.home() / ".decision-ledger"
CONFIG_PATH = APP_DIR / "config.json"
CREDENTIALS_PATH = APP_DIR / "credentials.json"
DEFAULT_THRESHOLD = 100.0

TRADE_HEADERS = [
    "timestamp",
    "ticker",
    "action",
    "shares",
    "price",
    "total",
    "reasoning",
    "outcome",
]

PURCHASE_HEADERS = [
    "timestamp",
    "amount",
    "category",
    "item",
    "urgency",
    "reasoning",
    "regret",
]

PROGRESS_HEADERS = [
    "timestamp",
    "hours",
    "activity",
    "output",
    "momentum_score",
]


@dataclass
class AppConfig:
    spreadsheet_id: str
    spending_alert_threshold: float = DEFAULT_THRESHOLD
    worksheets: dict[str, str] | None = None

    @classmethod
    def load(cls) -> "AppConfig":
        if not CONFIG_PATH.exists():
            raise FileNotFoundError(
                f"Missing config at {CONFIG_PATH}. Run `ledger init --spreadsheet-id <ID>` first."
            )

        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            raw = json.load(f)

        return cls(
            spreadsheet_id=raw.get("spreadsheet_id", ""),
            spending_alert_threshold=float(raw.get("spending_alert_threshold", DEFAULT_THRESHOLD)),
            worksheets=raw.get(
                "worksheets",
                {
                    "trades": "trades",
                    "purchases": "purchases",
                    "business_progress": "business_progress",
                },
            ),
        )

    def save(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "spreadsheet_id": self.spreadsheet_id,
                    "spending_alert_threshold": self.spending_alert_threshold,
                    "worksheets": self.worksheets
                    or {
                        "trades": "trades",
                        "purchases": "purchases",
                        "business_progress": "business_progress",
                    },
                },
                f,
                indent=2,
            )


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def week_bounds(today: dt.date | None = None) -> tuple[dt.date, dt.date]:
    today = today or dt.date.today()
    start = today - dt.timedelta(days=today.weekday())
    end = start + dt.timedelta(days=6)
    return start, end


def build_client() -> Any:
    if not CREDENTIALS_PATH.exists():
        raise FileNotFoundError(
            f"Missing credentials at {CREDENTIALS_PATH}. Add service account JSON or OAuth client credentials."
        )

    try:
        return gspread.service_account(filename=str(CREDENTIALS_PATH))
    except Exception:
        token_path = APP_DIR / "authorized_user.json"
        return gspread.oauth(
            credentials_filename=str(CREDENTIALS_PATH),
            authorized_user_filename=str(token_path),
        )


def open_sheet(cfg: AppConfig):
    client = build_client()
    if not cfg.spreadsheet_id:
        raise ValueError("spreadsheet_id is empty in config.json")
    return client.open_by_key(cfg.spreadsheet_id)


def ensure_worksheet(spreadsheet, title: str, headers: list[str]) -> None:
    try:
        ws = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=title, rows=1000, cols=len(headers) + 5)

    first_row = ws.row_values(1)
    if first_row != headers:
        ws.update("A1", [headers])


def append_row(cfg: AppConfig, ws_key: str, row: list[Any]) -> None:
    spreadsheet = open_sheet(cfg)
    ws_name = (cfg.worksheets or {}).get(ws_key, ws_key)
    worksheet = spreadsheet.worksheet(ws_name)
    worksheet.append_row(row, value_input_option="USER_ENTERED")


def parse_date(value: str) -> dt.date:
    return dt.datetime.fromisoformat(value).date()


def week_rows(worksheet) -> list[dict[str, str]]:
    start, end = week_bounds()
    rows = worksheet.get_all_records()
    filtered = []
    for row in rows:
        timestamp = row.get("timestamp")
        if not timestamp:
            continue
        try:
            d = parse_date(timestamp)
        except Exception:
            continue
        if start <= d <= end:
            filtered.append(row)
    return filtered


def compute_momentum_score(cfg: AppConfig, new_hours: float) -> int:
    spreadsheet = open_sheet(cfg)
    ws_name = (cfg.worksheets or {}).get("business_progress", "business_progress")
    ws = spreadsheet.worksheet(ws_name)
    rows = ws.get_all_records()

    today = dt.date.today()
    this_start, _ = week_bounds(today)
    prev_start = this_start - dt.timedelta(days=7)
    prev_end = this_start - dt.timedelta(days=1)

    this_week = new_hours
    prev_week = 0.0

    for row in rows:
        timestamp = row.get("timestamp")
        if not timestamp:
            continue
        try:
            d = parse_date(timestamp)
            h = float(row.get("hours") or 0)
        except Exception:
            continue

        if this_start <= d <= today:
            this_week += h
        elif prev_start <= d <= prev_end:
            prev_week += h

    if prev_week == 0:
        return 5 if this_week >= 5 else max(1, min(5, int(round(this_week))))

    ratio = this_week / prev_week
    if ratio >= 1.5:
        return 5
    if ratio >= 1.2:
        return 4
    if ratio >= 0.9:
        return 3
    if ratio >= 0.6:
        return 2
    return 1


def cmd_init(args: argparse.Namespace) -> None:
    cfg = AppConfig(
        spreadsheet_id=args.spreadsheet_id or "",
        spending_alert_threshold=args.spending_alert_threshold,
        worksheets={
            "trades": "trades",
            "purchases": "purchases",
            "business_progress": "business_progress",
        },
    )
    cfg.save()

    if args.spreadsheet_id:
        sheet = open_sheet(cfg)
        ensure_worksheet(sheet, "trades", TRADE_HEADERS)
        ensure_worksheet(sheet, "purchases", PURCHASE_HEADERS)
        ensure_worksheet(sheet, "business_progress", PROGRESS_HEADERS)

    print(f"Initialized config: {CONFIG_PATH}")
    print(f"Place credentials JSON at: {CREDENTIALS_PATH}")


def cmd_log_trade(args: argparse.Namespace) -> None:
    cfg = AppConfig.load()
    total = round(args.shares * args.price, 2)
    row = [
        now_iso(),
        args.ticker.upper(),
        args.action.lower(),
        args.shares,
        args.price,
        total,
        args.reason,
        "",
    ]
    append_row(cfg, "trades", row)
    print(f"Logged trade: {args.action} {args.shares} {args.ticker.upper()} @ ${args.price:.2f} (total ${total:.2f})")


def cmd_log_purchase(args: argparse.Namespace) -> None:
    cfg = AppConfig.load()
    row = [now_iso(), args.amount, args.category, args.item, args.urgency, args.reason, ""]
    append_row(cfg, "purchases", row)

    print(f"Logged purchase: ${args.amount:.2f} - {args.item} ({args.category})")
    threshold = cfg.spending_alert_threshold
    if args.amount >= threshold:
        print(f"⚠ Spending alert: ${args.amount:.2f} is above your threshold (${threshold:.2f}).")


def cmd_log_progress(args: argparse.Namespace) -> None:
    cfg = AppConfig.load()
    momentum = args.momentum_score or compute_momentum_score(cfg, args.hours)
    row = [now_iso(), args.hours, args.activity, args.output, momentum]
    append_row(cfg, "business_progress", row)
    print(f"Logged progress: {args.hours}h, momentum score {momentum}/5")


def cmd_report(_: argparse.Namespace) -> None:
    cfg = AppConfig.load()
    sheet = open_sheet(cfg)

    trades = week_rows(sheet.worksheet((cfg.worksheets or {}).get("trades", "trades")))
    purchases = week_rows(sheet.worksheet((cfg.worksheets or {}).get("purchases", "purchases")))
    progress = week_rows(sheet.worksheet((cfg.worksheets or {}).get("business_progress", "business_progress")))

    trade_count = len(trades)
    purchase_count = len(purchases)
    progress_hours = sum(float(row.get("hours") or 0) for row in progress)
    spent_total = sum(float(row.get("amount") or 0) for row in purchases)

    today = dt.date.today().isoformat()
    spent_today = 0.0
    trades_today = 0
    for row in purchases:
        ts = row.get("timestamp", "")
        if ts.startswith(today):
            spent_today += float(row.get("amount") or 0)
    for row in trades:
        ts = row.get("timestamp", "")
        if ts.startswith(today):
            trades_today += 1

    start, end = week_bounds()
    print(f"Weekly report ({start} to {end})")
    print("-" * 40)
    print(f"Trades logged: {trade_count}")
    print(f"Purchases logged: {purchase_count}")
    print(f"Amount spent: ${spent_total:.2f}")
    print(f"Business progress hours: {progress_hours:.1f}")
    print()
    print(f"Daily summary: You spent ${spent_today:.2f} today and made {trades_today} trade(s).")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ledger", description="Decision Ledger CLI (Google Sheets backend)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create config and initialize worksheet headers")
    p_init.add_argument("--spreadsheet-id", help="Google Spreadsheet ID")
    p_init.add_argument("--spending-alert-threshold", type=float, default=DEFAULT_THRESHOLD)
    p_init.set_defaults(func=cmd_init)

    p_trade = sub.add_parser("log-trade", help="Log a trade")
    p_trade.add_argument("--ticker", required=True)
    p_trade.add_argument("--action", choices=["buy", "sell"], required=True)
    p_trade.add_argument("--shares", type=float, required=True)
    p_trade.add_argument("--price", type=float, required=True)
    p_trade.add_argument("--reason", required=True)
    p_trade.set_defaults(func=cmd_log_trade)

    p_purchase = sub.add_parser("log-purchase", help="Log a purchase")
    p_purchase.add_argument("--amount", type=float, required=True)
    p_purchase.add_argument("--category", required=True)
    p_purchase.add_argument("--item", required=True)
    p_purchase.add_argument("--urgency", type=int, choices=range(1, 6), required=True)
    p_purchase.add_argument("--reason", default="")
    p_purchase.set_defaults(func=cmd_log_purchase)

    p_progress = sub.add_parser("log-progress", help="Log business progress")
    p_progress.add_argument("--hours", type=float, required=True)
    p_progress.add_argument("--activity", required=True)
    p_progress.add_argument("--output", required=True)
    p_progress.add_argument("--momentum-score", type=int, choices=range(1, 6))
    p_progress.set_defaults(func=cmd_log_progress)

    p_report = sub.add_parser("report", help="Show weekly report")
    p_report.add_argument("--week", action="store_true", help="Reserved for compatibility")
    p_report.set_defaults(func=cmd_report)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
