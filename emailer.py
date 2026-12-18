"""Tiny SMTP helper.

Configure with environment variables (see .env.example). If MAIL_SERVER is not
set, emails are printed to the console instead, which is handy for local testing.
"""
import os
import smtplib
from email.message import EmailMessage


def send_email(to, subject, body):
    server = os.environ.get("MAIL_SERVER")
    if not server:
        if os.environ.get("HTTPS") == "1" or os.environ.get("APP_ENV") == "production":
            # Never write verification/reset links to production logs.
            print("[EMAIL NOT SENT] MAIL_SERVER is not configured.")
            return False
        print("\n" + "=" * 60)
        print(f"[DEV EMAIL] To: {to}\nSubject: {subject}\n\n{body}")
        print("=" * 60 + "\n")
        return True

    sender = os.environ.get("MAIL_FROM") or os.environ.get("MAIL_USERNAME")
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    port = int(os.environ.get("MAIL_PORT", "587"))
    username = os.environ.get("MAIL_USERNAME")
    password = os.environ.get("MAIL_PASSWORD")
    try:
        if os.environ.get("MAIL_USE_SSL") == "1":
            smtp = smtplib.SMTP_SSL(server, port, timeout=15)
        else:
            smtp = smtplib.SMTP(server, port, timeout=15)
            smtp.starttls()
        with smtp:
            if username and password:
                smtp.login(username, password)
            smtp.send_message(msg)
        return True
    except Exception as exc:  # network, auth, etc. Never crash a request over email.
        print(f"[EMAIL ERROR] {exc!r}")
        return False
