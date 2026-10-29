
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.services.formations import (
    obtenir_catalogue,
    obtenir_formations_suivies,
    obtenir_statistiques_formations,
)


router = APIRouter(
    prefix="/api/formations",
    tags=["Formations RH"],
)


class CatalogueResponse(BaseModel):
    id: int
    intitule: str
    participations: int
    salaries: int
    cout_total_eur: Decimal


class FormationSuivieResponse(BaseModel):
    id_formation_source: str
    matricule: str
    nom: str
    prenom: str
    formation: str
    date_formation: date | None
    date_expiration: date | None
    resultat: str | None
    cout_eur: Decimal | None
    organisme: str | None


class RepartitionResponse(BaseModel):
    nombre: int
    resultat: str | None = None
    organisme: str | None = None


class GeneralesResponse(BaseModel):
    total_formations: int
    salaries_distincts: int
    types_formations: int
    cout_total_eur: Decimal


class StatistiquesResponse(BaseModel):
    generales: GeneralesResponse
    resultats: list[RepartitionResponse]
    organismes: list[RepartitionResponse]


@router.get(
    "/catalogue",
    response_model=list[CatalogueResponse],
)
def catalogue(db: Session = Depends(get_db)):
    return obtenir_catalogue(db)


@router.get(
    "/suivies",
    response_model=list[FormationSuivieResponse],
)
def formations_suivies(
    matricule: str | None = Query(default=None),
    resultat: str | None = Query(default=None),
    organisme: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return obtenir_formations_suivies(
        db,
        matricule=matricule,
        resultat=resultat,
        organisme=organisme,
    )


@router.get(
    "/statistiques",
    response_model=StatistiquesResponse,
)
def statistiques(db: Session = Depends(get_db)):
    return obtenir_statistiques_formations(db)
