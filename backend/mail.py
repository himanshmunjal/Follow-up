"""Send sign-in codes. Off until SMTP_HOST is set."""

import os
import smtplib
import ssl
from email.message import EmailMessage


def enabled():
    return bool(os.getenv("SMTP_HOST"))


def send(to, subject, text):
    message = EmailMessage()
    message["To"] = to
    message["From"] = os.getenv("MAIL_FROM") or os.getenv("SMTP_USER")
    message["Subject"] = subject
    message.set_content(text)
    host, port = os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT") or 587)
    secure = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=10, context=secure)
    else:
        server = smtplib.SMTP(host, port, timeout=10)
    with server:
        if port != 465:
            server.starttls(context=secure)
        if os.getenv("SMTP_USER"):
            server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD") or "")
        server.send_message(message)
