
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

# Racine du projet NOVATECH-RH
ROOT = Path(__file__).resolve().parents[3]

# Charger la configuration locale
load_dotenv(ROOT / ".env")

required = [
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
]

missing = [key for key in required if not os.getenv(key)]

if missing:
    raise RuntimeError(
        "Variables de configuration manquantes : "
        + ", ".join(missing)
    )

# URL PostgreSQL compatible avec psycopg 3
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT")),
    database=os.getenv("DB_NAME"),
)

# Moteur SQLAlchemy
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    connect_args={
        "options": "-c default_transaction_read_only=on"
    },
)

# Fabrique de sessions
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


def get_db():
    """Fournit une session puis la ferme automatiquement."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
