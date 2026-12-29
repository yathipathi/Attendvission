"""Brevo API first, SMTP on confirmed non-acceptance, and event reconciliation."""
import os
import json
import re
import smtplib
import ssl
import time
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from .runtime import data, cipher
from .models import Review

BASE = "https://api.brevo.com/v3"
STORE = data / "brevo.enc"


def configured():
    return bool((os.getenv("BREVO_API_KEY") and os.getenv("AV_SMTP_FROM")) or STORE.is_file())


def credentials():
    if os.getenv("BREVO_API_KEY") and os.getenv("AV_SMTP_FROM"):
        return {"api": os.environ["BREVO_API_KEY"], "sender": os.environ["AV_SMTP_FROM"]}
    return json.loads(cipher.decrypt(STORE.read_bytes()))


def client(config):
    return httpx.Client(base_url=BASE + "/", headers={"api-key": config["api"]},
                        timeout=12, trust_env=False)


def smtp_send(config, message=None):
    if not config.get("login") or not config.get("smtp"):
        return "Failed · SMTP fallback not configured"
    sending = False
    try:
        with smtplib.SMTP("smtp-relay.brevo.com", 587, timeout=12) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(config["login"], config["smtp"])
            if message is None:
                return "Credentials verified"
            sending = True
            smtp.send_message(message)
        return "Sent · Brevo SMTP"
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError):
        return "Failed · SMTP rejected message"
    except (OSError, smtplib.SMTPException):
        return "Unconfirmed · Brevo SMTP" if sending else "Failed · SMTP connection or login"


def tag(ticket):
    return "av-" + ticket[:24]


def send(config, address, subject, body, ticket):
    label = tag(ticket)
    sender = config["sender"]
    payload = dict(sender=dict(name="AttendVision", email=sender),
                   to=[dict(email=address)], subject=subject, textContent=body,
                   tags=[label])
    # Do not retry after a read/write timeout, disconnect or 5xx response.
    try:
        with client(config) as api:
            response = api.post("smtp/email", json=payload)
        if response.is_success:
            return "Sent · Brevo API"
        if response.status_code >= 500 or response.status_code == 408:
            return "Unconfirmed · Brevo API"
        if response.status_code not in (401, 405, 404):
            return f"Failed · Brevo API {response.status_code}"
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        pass
    except httpx.HTTPError:
        return "Unconfirmed · Brevo API"
    message = EmailMessage()
    message["From"] = f"AttendVision <{sender}>"
    message["To"] = address
    message["Subject"] = subject
    message["X-Mailin-Tag"] = label
    message.set_content(body)
    return smtp_send(config, message)


STATES = {
    "blocked": (5,"Failed"), "invalid": (5,"Failed"), "error": (5,"Failed"),
    "hardbounce": (5,"Bounced"), "delivered": (4,"Delivered"),
    "softbounce": (3,"Soft bounce"), "deferred": (2,"Deferred"),
    "requests": (1,"Sent"), "request": (1,"Sent"), "sent": (1,"Sent")
}


def reconcile(engine):
    if not configured():
        return
    with Session(engine) as s:
        pending = {tag(t): (t,status) for t,status in s.execute(
            select(Review.ticket, Review.mail).where(Review.ticket.isnot(None),
                                                     Review.expires > time.time()))
            if status and status.startswith(("Sent · Brevo", "Unconfirmed", "Deferred", "Soft bounce"))}
    if not pending:
        return
    latest = {}
    with client(credentials()) as api:
        for offset in range(0, 10000, 500):
            response = api.get("smtp/statistics/events",params=dict(days=2,limit=500,offset=offset,sort="desc"))
            response.raise_for_status()
            events = response.json().get("events", [])
            for event in events:
                labels = event.get("tag") or event.get("tags") or []
                if isinstance(labels,str):
                    labels = re.findall(r"av-[0-9a-f]{24}",labels)
                code = re.sub("[^a-z]","",event.get("event","").lower())
                for label in labels:
                    if label in pending and code in STATES:
                        latest[label] = max(latest.get(label,(0,"")),STATES[code])
            if len(events)<500:
                break
    with Session(engine) as s:
        for label, (_,state) in latest.items():
            ticket, old = pending[label]
            status = state + " · " + old.split(" · ")[-1]
            s.query(Review).filter_by(ticket=ticket,mail=old).update({"mail":status})
        s.commit()


def worker(engine, stop):
    while not stop.wait(60):
        try:
            reconcile(engine)
        except Exception:
            import logging
            logging.warning("Brevo event check unavailable. Retrying in one minute.")
