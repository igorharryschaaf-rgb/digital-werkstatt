import os
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from fpdf import FPDF

REPORTS_DIR = Path("reports")
YOUTUBE_DIR = REPORTS_DIR / "youtube"
RETENTION_DAYS = 30


def cleanup_old_reports(directory: Path, retention_days: int = RETENTION_DAYS) -> None:
    """Löscht Dateien im angegebenen Ordner, deren Datum (YYYYMMDD) älter als retention_days ist."""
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


def create_watchlist_pdf(output_path: Path, date_str: str) -> None:
    """Weg 1: Erstellt das PDF ausschließlich für Coins & Aktien (Watchlist)."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Helvetica", size=12)

    sections = [
        ("Coins / Krypto", "Platzhalter für aktuelle Krypto-News und Watchlist-Signale."),
        ("Aktien / Watchlist", "Platzhalter für Aktien-News und Trade-Liste."),
    ]

    for title, content in sections:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 12, f"Digital-News ({date_str}) - {title}", ln=True)
        pdf.ln(4)
        pdf.set_font("Helvetica", size=11)
        pdf.multi_cell(0, 8, content)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))
    print(f"Watchlist-PDF erstellt: {output_path}")


def create_youtube_text(output_path: Path, date_str: str) -> None:
    """Weg 2: Erstellt reinen Text/Markdown für YouTube (Gesamtmarkt 1W–3W)."""
    content = (
        f"# YouTube Gesamtmarkt (1W–3W) – {date_str}\n\n"
        "## Makro & Stimmung\n"
        "- Platzhalter für die aktuelle Marktlage (1W–3W).\n\n"
        "## Gold & Rohstoffe\n"
        "- Platzhalter für Gold- und Rohstoff-Updates.\n\n"
        "## Elon Musk / Tech\n"
        "- Platzhalter für aktuelle Meldungen zu Tesla, SpaceX, X & AI.\n"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    print(f"YouTube-Textdatei erstellt: {output_path}")


def send_email(pdf_path: Path, date_str: str) -> None:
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
        f"Hallo,\n\nim Anhang findest du deinen Watchlist-Bericht (Coins & Aktien) vom {date_str}.\n"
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

    # 1. Alte Dateien (> 30 Tage) aufräumen
    cleanup_old_reports(REPORTS_DIR, RETENTION_DAYS)
    cleanup_old_reports(YOUTUBE_DIR, RETENTION_DAYS)

    # 2. Weg 1: Watchlist-PDF erstellen & per E-Mail senden
    pdf_path = REPORTS_DIR / f"{date_str}_Digital-News_v2.pdf"
    create_watchlist_pdf(pdf_path, date_str)
    send_email(pdf_path, date_str)

    # 3. Weg 2: YouTube-Textdatei erstellen (kein PDF)
    youtube_path = YOUTUBE_DIR / f"{date_str}_YouTube_Gesamtmarkt.md"
    create_youtube_text(youtube_path, date_str)


if __name__ == "__main__":
    main()
