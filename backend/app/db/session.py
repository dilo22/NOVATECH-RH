
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.configuration import charger_url_backend

# Racine du projet NOVATECH-RH
ROOT = Path(__file__).resolve().parents[3]

# Aucun repli vers les identifiants ETL privilégiés de .env.
DATABASE_URL = charger_url_backend(ROOT / ".env.backend")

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
