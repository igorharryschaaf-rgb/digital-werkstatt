import json
import os
import re
import smtplib
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from fpdf import FPDF

REPORTS_DIR = Path("reports")
YOUTUBE_DIR = REPORTS_DIR / "youtube"
WATCHLIST_PATH = Path("data") / "watchlist.json"
RETENTION_DAYS = 30

DEFAULT_COINS = [
    {"coin": "BTC", "id": "bitcoin"},
    {"coin": "ETH", "id": "ethereum"},
    {"coin": "SOL", "id": "solana"},
    {"coin": "LINK", "id": "chainlink"},
    {"coin": "RUNE", "id": "thorchain"},
    {"coin": "TAO", "id": "bittensor"},
    {"coin": "RENDER", "id": "render-token"},
    {"coin": "NEAR", "id": "near"},
    {"coin": "TIA", "id": "celestia"},
    {"coin": "ADA", "id": "cardano"},
]

RSS_FEEDS = {
    "crypto": [
        "https://de.cointelegraph.com/rss",
        "https://www.btc-echo.de/feed/",
    ],
    "markets": [
        "https://www.tagesschau.de/wirtschaft/index~rss2.xml",
        "https://www.finanzen.net/rss/news",
    ],
}


def load_watchlist(path: Path = WATCHLIST_PATH) -> tuple[list[dict], list[str]]:
    """Liest Coins und Aktien aus data/watchlist.json (mit sicherem Fallback)."""
    if not path.exists():
        print(f"Hinweis: {path} nicht gefunden – nutze Standard-Coins.")
        return DEFAULT_COINS, []

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Warnung: {path} konnte nicht gelesen werden ({exc}) – nutze Standard-Coins.")
        return DEFAULT_COINS, []

    coins_out: list[dict] = []
    if isinstance(raw, dict):
        raw_coins = raw.get("coins")
        if isinstance(raw_coins, list):
            for entry in raw_coins:
                if isinstance(entry, dict) and entry.get("id"):
                    symbol = str(entry.get("coin") or entry["id"]).strip().upper()
                    coin_id = str(entry["id"]).strip().lower()
                    coins_out.append({"coin": symbol, "id": coin_id})

        raw_stocks = raw.get("stocks") or raw.get("aktien") or []
        stocks_out = [
            str
