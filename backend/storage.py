import os, sqlite3, shutil
from contextlib import closing
from pathlib import Path
from datetime import datetime
from fastapi import HTTPException
from cryptography.fernet import Fernet


def directory(data):
    return Path(os.environ.get("AV_BACKUPS", data / "backups"))


def storage_info(engine, data):
    if engine.dialect.name != "sqlite":
        return {"external": True}
    folder = directory(data)
    files = [
        p
        for p in folder.glob("attendance-*.sqlite")
        if p.is_file() and not p.is_symlink()
    ]
    return dict(
        size=Path(engine.url.database).stat().st_size,
        free=shutil.disk_usage(data).free,
        backups=sorted([p.name for p in files], reverse=True),
    )


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def create_backup(engine, data):
    if engine.dialect.name != "sqlite":
        raise HTTPException(400, "Use PostgreSQL backups")
    folder = directory(data)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / ("attendance-manual-" + stamp() + ".sqlite")
    tmp = dest.with_suffix(".partial")
    with engine.connect() as src, closing(sqlite3.connect(tmp)) as target:
        src.connection.driver_connection.backup(target)
        if target.execute("pragma integrity_check").fetchone() != ("ok",):
            raise HTTPException(500, "Backup verification failed")
    tmp.replace(dest)
    return dest.name


def restore_copy(engine, data, name, key):
    if name not in storage_info(engine, data).get("backups", []):
        raise HTTPException(404, "Unknown backup")
    src = directory(data) / name
    dest = data / ("restored-" + stamp())
    try:
        with closing(
            sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            if db.execute("pragma integrity_check").fetchone() != ("ok",):
                raise ValueError()
            cipher = Fernet(key.read_bytes())
            for (face,) in db.execute(
                "select face from students where face is not null"
            ):
                cipher.decrypt(face.encode())
            dest.mkdir()
            with closing(sqlite3.connect(dest / "attendance.db")) as out:
                db.backup(out)
    except Exception:
        raise HTTPException(400, "Cannot verify this backup and key")
    return dest.name
