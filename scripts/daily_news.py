import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from fpdf import FPDF


def create_pdf(output_path: Path, date_str: str) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Helvetica", size=12)

    sections = [
        ("Coins / Krypto", "Platzhalter für aktuelle Krypto-News und Watchlist-Signale."),
        ("Aktien / Watchlist", "Platzhalter für Aktien-News und Trade-Liste."),
        ("Gold & Rohstoffe", "Platzhalter für Gold- und Rohstoff-Updates."),
        ("Elon Musk / Tech", "Platzhalter für aktuelle Meldungen zu Tesla, SpaceX, X & AI."),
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
    print(f"PDF erstellt: {output_path}")


def send_email(pdf_path: Path, date_str: str) -> None:
    smtp_user = (os.environ.get("SMTP_USER") or "").strip()
    smtp_pass = (os.environ.get("SMTP_APP_PASSWORD") or "").replace(" ", "").strip()
    email_to = (os.environ.get("EMAIL_TO") or "").strip()

    if not all([smtp_user, smtp_pass, email_to]):
        print("E-Mail-Secrets nicht vollständig gesetzt – E-Mail-Versand übersprungen.")
        return

    msg = EmailMessage()
    msg["Subject"] = f"Digital-News {date_str}"
    msg["From"] = smtp_user
    msg["To"] = email_to
    msg.set_content(
        f"Hallo,\n\nim Anhang findest du den Digital-News-Bericht vom {date_str}.\n"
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
    output_path = Path("reports") / f"{date_str}_Digital-News_v2.pdf"
    create_pdf(output_path, date_str)
    send_email(output_path, date_str)


if __name__ == "__main__":
    main()
