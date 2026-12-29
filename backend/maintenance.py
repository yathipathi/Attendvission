import os, time, sqlite3, logging, threading
from pathlib import Path
from contextlib import asynccontextmanager, closing
from datetime import date
from sqlalchemy.orm import Session
from fastapi import HTTPException

attempts = {}
guard = threading.Lock()


def throttle(host):
    now = time.monotonic()
    with guard:
        recent = [t for t in attempts.get(host, []) if now - t < 60]
        if len(recent) >= 30:
            raise HTTPException(429, "Too many sign-ins. Wait one minute.")
        attempts[host] = recent + [now]


def snapshot(engine, data):
    if engine.dialect.name != "sqlite" or engine.url.database in (None, ":memory:"):
        return
    directory = Path(os.environ.get("AV_BACKUPS", data / "backups"))
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"attendance-{date.today()}.sqlite"
    if dest.exists():
        return
    tmp = dest.with_suffix(".partial")
    with engine.connect() as src, closing(sqlite3.connect(tmp)) as target:
        src.connection.driver_connection.backup(target)
        if target.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("Invalid backup")
    tmp.replace(dest)
    for old in sorted(directory.glob("attendance-????-??-??.sqlite"))[:-7]:
        old.unlink()


def lifespan(engine, data, cleanup_callback, startup=None):
    @asynccontextmanager
    async def manage(app):
        if startup:
            startup()
        stop = threading.Event()

        def worker():
            while not stop.is_set():
                try:
                    with Session(engine) as session:
                        cleanup_callback(session)
                except Exception:
                    logging.exception("Attendance maintenance failed")
                stop.wait(3600)

        thread = threading.Thread(target=worker, daemon=True)
        from .brevo import worker as track_mail
        tracker = threading.Thread(target=track_mail, args=(engine,stop), daemon=True)
        tracker.start()
        thread.start()
        try:
            yield
        finally:
            stop.set()
            tracker.join(timeout=2)
            thread.join(timeout=5)

    return manage
