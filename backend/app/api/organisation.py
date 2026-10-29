
from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.services.organisation import (
    obtenir_sites,
    obtenir_departements,
    obtenir_postes_ouverts,
)


router = APIRouter(
    prefix="/api/organisation",
    tags=["Organisation RH"],
)


class SiteResponse(BaseModel):
    code_site: str
    ville: str
    region: str | None
    salaries: int
    postes_total: int
    postes_ouverts: int


class DepartementResponse(BaseModel):
    code_departement: str
    libelle: str
    salaries: int
    postes_total: int
    postes_ouverts: int


class PosteOuvertResponse(BaseModel):
    code_poste_source: str
    intitule: str
    code_departement: str | None
    departement: str | None
    code_site: str | None
    site: str | None
    statut: str | None
    criticite: str | None
    date_cible: date | None
    effectif_cible: int | None


@router.get("/sites", response_model=list[SiteResponse])
def lister_sites(db: Session = Depends(get_db)):
    return obtenir_sites(db)


@router.get(
    "/departements",
    response_model=list[DepartementResponse],
)
def lister_departements(db: Session = Depends(get_db)):
    return obtenir_departements(db)


@router.get(
    "/postes",
    response_model=list[PosteOuvertResponse],
)
def lister_postes(
    statut: str | None = Query(default=None),
    criticite: str | None = Query(default=None),
    code_site: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return obtenir_postes_ouverts(
        db,
        statut=statut,
        criticite=criticite,
        code_site=code_site,
    )
