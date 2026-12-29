"""Send private, short-lived registration checks using Brevo or configured SMTP."""
import hashlib
from . import brevo
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit
from dotenv import dotenv_values
from .runtime import data, cipher
import time

for key, value in dotenv_values(data / "mail.env", interpolate=False).items():
    if key in {"AV_PUBLIC_URL","AV_SMTP_HOST","AV_SMTP_FROM","AV_SMTP_USER","AV_SMTP_PASSWORD","AV_SMTP_PORT"} and value:
        os.environ.setdefault(key, value)



def public_url():
    try:
        expiry, url = (data / "mobile-session.txt").read_text().split()
        if time.time() < float(expiry) and re.fullmatch(r"https://[a-z0-9-]+[.]trycloudflare[.]com",url):
            return url
    except (ValueError,OSError):
        pass
    return (os.getenv("AV_PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL","")).rstrip("/")


def mail_ready():
    return bool(public_url().startswith("https://") and (brevo.configured() or (data / "gmail.enc").is_file() or
        (os.getenv("AV_SMTP_HOST") and os.getenv("AV_SMTP_FROM"))))


def deliver(address, token):
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", address):
        return "Missing or invalid student email"
    base = public_url()
    host = os.getenv("AV_SMTP_HOST")
    sender = os.getenv("AV_SMTP_FROM")
    user = os.getenv("AV_SMTP_USER")
    password = os.getenv("AV_SMTP_PASSWORD")
    port = int(os.getenv("AV_SMTP_PORT", "587"))
    if not brevo.configured() and (data / "gmail.enc").exists():
        sender, password = cipher.decrypt((data / "gmail.enc").read_bytes()).decode().split("\n")
        user, host, port = sender, "smtp.gmail.com", 465
    if not brevo.configured() and (not host or not sender):
        return "SMTP not configured"
    origin = urlsplit(base)
    if origin.scheme != "https" or not origin.hostname or origin.path or origin.query or origin.fragment or origin.username:
        return "Public HTTPS address required"
    message = EmailMessage()
    message["To"] = address
    message["Subject"] = "AttendVision registration approved"
    message.set_content(
        "Your face registration has been approved. Test it now using your private link. It expires after 24 hours or when temporary access ends, whichever comes first. "
        "This does not mark attendance. Please do not forward this email.\n\n"
        + base + "/#verify=" + token + "\n\nContact your lecturer if you did not register."
    )
    if brevo.configured():
        return brevo.send(brevo.credentials(),address,str(message["Subject"]),
                          message.get_content(),hashlib.sha256(token.encode()).hexdigest())
    message["From"] = sender
    context = ssl.create_default_context()
    with (smtplib.SMTP_SSL(host, port, timeout=10, context=context) if port == 465
          else smtplib.SMTP(host, port, timeout=10)) as smtp:
        if port != 465:
            smtp.starttls(context=context)
        if user:
            smtp.login(user, password)
        smtp.send_message(message)
    return "Accepted by mail server"
