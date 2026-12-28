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
        "https://cointelegraph.com/rss",
    ],
    "markets": [
        "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GDAXI,^GSPC,GC=F&region=US&lang=en-US",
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
            str(s).strip().upper()
            for s in raw_stocks
            if isinstance(s, (str, int, float)) and str(s).strip()
        ]
    else:
        stocks_out = []

    if not coins_out:
        coins_out = DEFAULT_COINS

    return coins_out, stocks_out


def sanitize_pdf_text(text: str) -> str:
    """Macht Text für Standard-Helvetica in FPDF robust."""
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
        "–": "-", "—": "-", "„": '"', "“": '"', "”": '"', "’": "'", "·": "-",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def fetch_url(url: str, timeout: int = 15) -> str | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Digital-Werkstatt-Bot/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"Abruf fehlgeschlagen ({url}): {exc}")
        return None


def fetch_crypto_prices(coins: list[dict]) -> list[str]:
    coin_ids = [c["id"] for c in coins]
    ids_param = ",".join(dict.fromkeys(coin_ids))
    url = (
        f"https://api.coingecko.com/api/v3/simple/price"
        f"?ids={ids_param}&vs_currencies=eur,usd&include_24hr_change=true"
    )
    raw = fetch_url(url)
    if not raw:
        return ["Live-Kurse aktuell nicht abrufbar."]

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return ["Live-Kurse konnten nicht geparst werden."]

    lines = []
    for item in coins:
        coin_id = item["id"]
        symbol = item["coin"]
        entry = data.get(coin_id)
        if not entry:
            lines.append(f"- {symbol} ({coin_id}): kein Kurs erhalten")
            continue
        eur = entry.get("eur")
        usd = entry.get("usd")
        chg = entry.get("eur_24h_change")
        chg_str = f"{chg:+.2f}% (24h)" if isinstance(chg, (int, float)) else "n/a"
        lines.append(f"- {symbol}: {eur} EUR / {usd} USD ({chg_str})")

    return lines or ["Keine Kursdaten erhalten."]


def fetch_rss_headlines(urls: list[str], limit: int = 5) -> list[str]:
    headlines: list[str] = []
    for url in urls:
        xml_data = fetch_url(url)
        if not xml_data:
            continue
        try:
            root = ET.fromstring(xml_data)
        except ET.ParseError:
            continue

        for item in root.findall(".//item"):
            title_el = item.find("title")
            if title_el is not None and title_el.text:
                title = re.sub(r"\s+", " ", title_el.text).strip()
                if title and title not in headlines:
                    headlines.append(title)
            if len(headlines) >= limit:
                break
        if len(headlines) >= limit:
            break

    return headlines or ["Aktuell keine Schlagzeilen abrufbar."]


def cleanup_old_reports(directory: Path, retention_days: int = RETENTION_DAYS) -> None:
    if not directory.exists():
        return

    cutoff_date = datetime.now().date() - timedelta(days=retention_days)
    date_pattern = re.compile(r"^(\d{8})_")

    for file_path in directory.iterdir():
        if not file_path.is_file():
            continue
        match = date_pattern.match(file_path.name)
        if not match:
            continue
        try:
            file_date = datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            continue

        if file_date < cutoff_date:
            file_path.unlink()
            print(f"Gelöscht (älter als {retention_days} Tage): {file_path}")


def create_watchlist_pdf(
    output_path: Path,
    date_str: str,
    crypto_prices: list[str],
    crypto_news: list[str],
    stocks: list[str],
    market_news: list[str],
) -> None:
    """Weg 1: PDF für Coins & Aktien (Watchlist)."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    stocks_text = ", ".join(stocks) if stocks else "Keine Aktien in watchlist.json hinterlegt."

    sections = [
        (
            "Coins / Krypto",
            "\n".join(
                ["Kurse (CoinGecko):"]
                + crypto_prices
                + ["", "Schlagzeilen:"]
                + [f"- {h}" for h in crypto_news]
            ),
        ),
        (
            "Aktien / Watchlist",
            "\n".join(
                ["Aktive Ticker: " + stocks_text, "", "Markt- & Index-Schlagzeilen:"]
                + [f"- {h}" for h in market_news]
            ),
        ),
    ]

    for title, content in sections:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 12, sanitize_pdf_text(f"Digital-News ({date_str}) - {title}"), ln=True)
        pdf.ln(4)
        pdf.set_font("Helvetica", size=11)
        pdf.multi_cell(0, 7, sanitize_pdf_text(content))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))
    print(f"Watchlist-PDF erstellt: {output_path}")


def create_youtube_text(
    output_path: Path,
    date_str: str,
    crypto_prices: list[str],
    market_news: list[str],
    crypto_news: list[str],
) -> None:
    """Weg 2: Reiner Text/Markdown für YouTube (Gesamtmarkt 1W-3W)."""
    lines = [
        f"# YouTube Gesamtmarkt (1W-3W) - {date_str}",
        "",
        "## Makro & Märkte (Schlagzeilen)",
        *[f"- {h}" for h in market_news],
        "",
        "## Krypto-Überblick",
        *crypto_prices,
        *[f"- {h}" for h in crypto_news[:3]],
        "",
        "## Moderations-Notizen (1W-3W)",
        "- Trendrichtung einordnen, Volumen/Volatilität prüfen, keine Anlageberatung.",
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"YouTube-Textdatei erstellt: {output_path}")


def send_email(pdf_path: Path, date_str: str, youtube_summary: str) -> None:
    smtp_user = (os.environ.get("SMTP_USER") or "").strip()
    smtp_pass = (os.environ.get("SMTP_APP_PASSWORD") or "").replace(" ", "").strip()
    email_to = (os.environ.get("EMAIL_TO") or "").strip()

    if not all([smtp_user, smtp_pass, email_to]):
        print("E-Mail-Secrets nicht vollständig gesetzt – E-Mail-Versand übersprungen.")
        return

    msg = EmailMessage()
    msg["Subject"] = f"Digital-News {date_str} (Watchlist)"
    msg["From"] = smtp_user
    msg["To"] = email_to
    msg.set_content(
        f"Hallo,\n\nim Anhang findest du dein Watchlist-PDF (Coins & Aktien) vom {date_str}.\n\n"
        f"Kurz-Text für YouTube (Gesamtmarkt):\n{youtube_summary}\n"
    )

    with open(pdf_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="pdf",
            filename=pdf_path.name,
        )

    context = ssl.create_default_context()

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30, context=context) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except smtplib.SMTPServerDisconnected:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    print(f"E-Mail gesendet an: {email_to}")


def main() -> None:
    date_str = datetime.now().strftime("%Y%m%d")

    cleanup_old_reports(REPORTS_DIR, RETENTION_DAYS)
    cleanup_old_reports(YOUTUBE_DIR, RETENTION_DAYS)

    coins, stocks = load_watchlist(WATCHLIST_PATH)
    crypto_prices = fetch_crypto_prices(coins)
    crypto_news = fetch_rss_headlines(RSS_FEEDS["crypto"], limit=5)
    market_news = fetch_rss_headlines(RSS_FEEDS["markets"], limit=5)

    pdf_path = REPORTS_DIR / f"{date_str}_Digital-News_v2.pdf"
    create_watchlist_pdf(pdf_path, date_str, crypto_prices, crypto_news, stocks, market_news)

    youtube_path = YOUTUBE_DIR / f"{date_str}_YouTube_Gesamtmarkt.md"
    create_youtube_text(youtube_path, date_str, crypto_prices, market_news, crypto_news)

    youtube_summary = "\n".join(f"- {h}" for h in market_news[:3])
    send_email(pdf_path, date_str, youtube_summary)


if __name__ == "__main__":
    main()
