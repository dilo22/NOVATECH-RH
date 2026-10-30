
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.session import get_db
from backend.app.models.salarie import Salarie
from backend.app.schemas.salarie import SuggestionsSalaries
from backend.app.services.recherche_salaries import chercher_suggestions
from backend.app.schemas.salarie import (
    SalarieResponse,
    SalariesPage,
)


router = APIRouter(
    prefix="/api/salaries",
    tags=["Salaries"],
)


@router.get("", response_model=SalariesPage)
def lister_salaries(
    page: int = Query(default=1, ge=1),
    taille: int = Query(default=20, ge=1, le=100),
    recherche: str | None = Query(default=None, max_length=100),
    statut: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    filtres = []

    if recherche and recherche.strip():
        terme = f"%{recherche.strip()}%"

        filtres.append(
            or_(
                Salarie.matricule.ilike(terme),
                Salarie.nom.ilike(terme),
                Salarie.prenom.ilike(terme),
            )
        )

    if statut:
        filtres.append(Salarie.statut_source == statut)

    total = db.scalar(
        select(func.count())
        .select_from(Salarie)
        .where(*filtres)
    ) or 0

    requete = (
        select(Salarie)
        .where(*filtres)
        .order_by(Salarie.id)
        .offset((page - 1) * taille)
        .limit(taille)
    )

    salaries = db.scalars(requete).all()

    return SalariesPage(
        total=total,
        page=page,
        taille=taille,
        pages=ceil(total / taille),
        resultats=[
            SalarieResponse.model_validate(s)
            for s in salaries
        ],
    )


@router.get("/suggestions", response_model=SuggestionsSalaries)
def suggestions(
    q: str = Query(default="", max_length=100),
    limite: int = Query(default=15, ge=1, le=15),
    db: Session = Depends(get_db),
):
    try:
        return chercher_suggestions(db, q, limite)
    except SQLAlchemyError as erreur:
        raise HTTPException(status_code=503, detail="Recherche indisponible") from erreur


@router.get("/{salarie_id}", response_model=SalarieResponse)
def obtenir_salarie(
    salarie_id: int,
    db: Session = Depends(get_db),
):
    salarie = db.get(Salarie, salarie_id)

    if salarie is None:
        raise HTTPException(
            status_code=404,
            detail="Salarie introuvable",
        )

    return SalarieResponse.model_validate(salarie)
