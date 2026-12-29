import os, secrets
from pathlib import Path
from argon2 import PasswordHasher
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

on_render = os.getenv("RENDER") == "true" or bool(os.getenv("RENDER_EXTERNAL_URL"))
if on_render:
    if not os.getenv("AV_KEY_FILE") or not Path(os.environ["AV_KEY_FILE"]).is_file():
        raise RuntimeError("Mount the persistent attendance key and set AV_KEY_FILE")
    if not os.getenv("DATABASE_URL", "").startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
        raise RuntimeError("Render requires a PostgreSQL DATABASE_URL")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")

root = Path(__file__).resolve().parents[1]
data = Path(os.getenv("AV_HOME", root / "private"))
data.mkdir(exist_ok=True, parents=True)
key = Path(os.getenv("AV_KEY_FILE", data / "key"))
if not key.exists():
    if (data / "attendance.db").exists() or os.getenv("AV_KEY_FILE"):
        raise RuntimeError("Restore the matching key before startup")
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
cipher = Fernet(key.read_bytes().strip())
secret = secrets.token_bytes(48)
ph = PasswordHasher()
database_url = os.getenv("DATABASE_URL")
profile = os.getenv("AV_DATABASE", "local")
if profile not in ("local", "neon"):
    raise RuntimeError("AV_DATABASE must be local or neon")
if profile == "neon" and not database_url:
    database_url = dotenv_values(root / ".env.local", interpolate=False).get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Neon connection missing")
db_url = make_url(database_url or f"sqlite:///{data}/attendance.db")
if db_url.drivername in ("postgres", "postgresql"):
    db_url = db_url.set(drivername="postgresql+psycopg")
options = {}
if db_url.drivername == "postgresql+psycopg":
    options = dict(pool_size=3, max_overflow=2,
                   connect_args={"prepare_threshold": None, "connect_timeout": 15})
engine = create_engine(db_url, hide_parameters=True, pool_pre_ping=True, **options)
