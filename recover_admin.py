"""Offline local administrator recovery. Stop AttendVision first."""

from getpass import getpass
from app import User, Session, engine, select, ph, commit

with Session(engine) as s:
    user = s.scalar(select(User).where(User.admin == True))
    if not user:
        raise SystemExit("Run setup_admin.py first.")
    password = getpass("New administrator password (8+ characters) ")
    if not 8 <= len(password) <= 128 or password != getpass("Repeat password "):
        raise SystemExit("Passwords must match and be at least 8 characters.")
    user.password = ph.hash(password)
    commit(s, user, "Local administrator password recovery")
    print("Password updated.")
