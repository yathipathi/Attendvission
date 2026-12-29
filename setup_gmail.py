"""Interactive local Gmail setup. Never put the app password on the command line."""
from getpass import getpass
import re
import smtplib
import ssl
from backend.runtime import cipher, data

def main():
    saved = data / "gmail-address.txt"
    if saved.exists():
        sender = saved.read_text(encoding="utf-8").strip().lower()
        print("AttendVision sender: " + sender)
    else:
        sender = input("Dedicated AttendVision Gmail address: ").strip().lower()
    if not re.fullmatch(r"[a-z0-9.]+@gmail\.com", sender):
        raise SystemExit("Please enter the dedicated Gmail address.")
    password = getpass("Google app password (hidden): ").replace(" ", "")
    if len(password) != 16 or not password.isascii():
        raise SystemExit("Use a 16-character Google app password.")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=15) as client:
        client.login(sender, password)
    target = data / "gmail.enc"
    temp = target.with_suffix(".partial")
    temp.write_bytes(cipher.encrypt((sender+"\n"+password).encode()))
    temp.replace(target)
    print("Gmail sign-in verified. No email sent.")

if __name__ == "__main__":
    main()
