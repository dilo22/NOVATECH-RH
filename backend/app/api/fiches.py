
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.services.fiche_salarie import (
    obtenir_fiche_salarie,
)


class SalarieFiche(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str
    date_embauche: date | None = None
    statut_source: str | None = None


class AffectationFiche(BaseModel):
    id_affectation_source: str
    code_site: str
    code_departement: str
    date_debut: date
    date_fin: date | None = None
    type_affectation: str | None = None


class CompetenceFiche(BaseModel):
    competence: str
    niveau: int | None = None
    validation: str | None = None
    date_evaluation: date | None = None


class FormationFiche(BaseModel):
    formation: str
    date_formation: date | None = None
    date_expiration: date | None = None
    resultat: str | None = None
    organisme: str | None = None


class FicheResponse(BaseModel):
    salarie: SalarieFiche
    affectations: list[AffectationFiche]
    competences: list[CompetenceFiche]
    formations: list[FormationFiche]


router = APIRouter(
    prefix="/api/fiches",
    tags=["Fiches RH"],
)


@router.get(
    "/{matricule}",
    response_model=FicheResponse,
)
def consulter_fiche(
    matricule: str,
    db: Session = Depends(get_db),
):
    fiche = obtenir_fiche_salarie(
        db=db,
        matricule=matricule,
    )

    if fiche is None:
        raise HTTPException(
            status_code=404,
            detail="Salarie introuvable",
        )

    return fiche
