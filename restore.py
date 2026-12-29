"""Restore a local backup into a new directory only."""

import sys, sqlite3, shutil
from contextlib import closing
from pathlib import Path
from cryptography.fernet import Fernet

if len(sys.argv) != 4:
    raise SystemExit("Usage: python restore.py BACKUP KEY NEW_DIRECTORY")
src, key, dest = map(Path, sys.argv[1:])
cipher = Fernet(key.read_bytes())
with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)) as db:
    if db.execute("pragma integrity_check").fetchone() != ("ok",):
        raise SystemExit("Backup failed integrity check")
    for (face,) in db.execute("select face from students where face is not null"):
        cipher.decrypt(face.encode())
    dest.mkdir()
    with closing(sqlite3.connect(dest / "attendance.db")) as out:
        db.backup(out)
    shutil.copyfile(key, dest / "key")
print("Verified and restored to", dest)
