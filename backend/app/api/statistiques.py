
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.services.statistiques import (
    obtenir_statistiques,
)
from backend.app.services.statistiques import (
    repartition_par_site,
    repartition_par_departement,
)

router = APIRouter(
    prefix="/api/statistiques",
    tags=["Statistiques RH"],
)


class StatistiquesResponse(BaseModel):
    salaries: int
    sites: int
    departements: int
    formations_suivies: int
    competences_attribuees: int
    anomalies: int


@router.get(
    "",
    response_model=StatistiquesResponse,
)
def statistiques(db: Session = Depends(get_db)):
    return obtenir_statistiques(db)

class RepartitionSite(BaseModel):
    code_site: str
    ville: str
    salaries: int


class RepartitionDepartement(BaseModel):
    code_departement: str
    libelle: str
    salaries: int


@router.get(
    "/sites",
    response_model=list[RepartitionSite],
)
def statistiques_sites(
    db: Session = Depends(get_db),
):
    return repartition_par_site(db)


@router.get(
    "/departements",
    response_model=list[RepartitionDepartement],
)
def statistiques_departements(
    db: Session = Depends(get_db),
):
    return repartition_par_departement(db)
