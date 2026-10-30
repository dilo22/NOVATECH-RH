
from fastapi import FastAPI, HTTPException
from backend.app.api.explorateur import router as explorateur_router
from backend.app.privacy import proteger_journal_acces
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from backend.app.api.salaries import router as salaries_router
from backend.app.db.session import engine
from backend.app.api.fiches import router as fiches_router
from backend.app.api.statistiques import router as statistiques_router
from backend.app.api.organisation import (
    router as organisation_router,
)
from backend.app.api.assistant import router as assistant_router
from backend.app.api.formations import (
    router as formations_router,
)

proteger_journal_acces()

app = FastAPI(
    title="NOVATECH RH API",
    description="Backend local de gestion et d'analyse RH",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)
app.include_router(salaries_router)
app.include_router(explorateur_router)
app.include_router(fiches_router)
app.include_router(statistiques_router)
app.include_router(organisation_router)
app.include_router(formations_router)
app.include_router(assistant_router)
@app.get("/")
def accueil():
    return {
        "application": "NOVATECH RH",
        "version": "0.1.0",
        "statut": "operationnel",
    }


@app.get("/api/health")
def verifier_sante():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

        return {
            "api": "operationnelle",
            "database": "connectee",
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Connexion a la base de donnees indisponible",
        )
