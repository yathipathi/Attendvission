"""Local Brevo setup. Secrets never appear in command arguments or logs."""
from getpass import getpass
from email.message import EmailMessage
import json
import re
import httpx
from backend import brevo
from backend.runtime import data, cipher


def main():
    saved = data / "gmail-address.txt"
    default = saved.read_text().strip() if saved.exists() else ""
    sender = input(f"Verified Brevo sender [{default}]: ").strip() or default
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", sender):
        print("Invalid email address.")
        return
    existing = brevo.credentials() if brevo.STORE.exists() else {}
    login = input("Brevo SMTP login (leave blank for API only): ").strip()
    smtp = getpass("SMTP key (hidden): ").strip() if login else ""
    prompt = "API key (Enter to keep saved key): " if existing else "API key (hidden): "
    config = dict(sender=sender, api=getpass(prompt).strip() or existing.get("api",""))
    if login:
        config.update(login=login,smtp=smtp)
    elif existing.get("smtp"):
        config.update(login=existing["login"],smtp=existing["smtp"])
    if not all(config.values()) or config["api"] == config.get("smtp"):
        print("Enter both different keys and the SMTP login.")
        return
    try:
        with brevo.client(config) as api:
            r = api.get("smtp/statistics/events", params={"limit":1})
            r.raise_for_status()
    except httpx.HTTPStatusError as exc:
        print("Brevo API check failed. Check key, IP authorization and permissions. HTTP",exc.response.status_code)
        return
    except Exception:
        print("Could not verify the API connection. Check your network and key.")
        return
    print("API event access verified. Confirm the sender in Brevo and test sending below.")
    if config.get("smtp") and brevo.smtp_send(config)!="Credentials verified":
        print("SMTP verification failed. Check the SMTP login, SMTP key and port 587.")
        return
    tmp = brevo.STORE.with_suffix(".partial")
    tmp.write_bytes(cipher.encrypt(json.dumps(config).encode()))
    tmp.replace(brevo.STORE)
    if not config.get("smtp"):
        print("API saved encrypted. SMTP fallback pending.")
        return
    print("Both credentials verified and saved locally. AttendVision will use Brevo.")
    if input(f"Send two test emails to {sender} only (API and SMTP)? Type YES: ").strip()!="YES":
        return
    msg = EmailMessage()
    msg["From"] = msg["To"] = sender
    msg["Subject"] = "AttendVision SMTP test"
    msg.set_content("SMTP fallback test. No student data included.")
    print(brevo.smtp_send(config,msg))
    with brevo.client(config) as api:
        response=api.post("smtp/email",json={"sender":{"email":sender},"to":[{"email":sender}],
            "subject":"AttendVision API test","textContent":"API test. No student data included."})
    print("API accepted" if response.is_success else "API rejected",response.status_code)
    print("Check Brevo transactional logs and your inbox for both messages.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("Setup stopped.")
    except Exception:
        print("Setup or test interrupted. Check your connection and Brevo logs before retrying.")
