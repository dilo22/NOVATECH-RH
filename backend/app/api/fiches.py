
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.services.fiche_salarie import (
    obtenir_fiche_salarie,
)


from backend.app.schemas.fiche import (
    SalarieFiche, AffectationFiche, CompetenceFiche, FormationFiche, FicheResponse,
)
from backend.app.schemas.fiche_detaillee import FicheDetaillee
from backend.app.services.fiche_detaillee import obtenir_fiche_detaillee
from sqlalchemy.exc import SQLAlchemyError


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


@router.get("/{matricule}/detail", response_model=FicheDetaillee)
def consulter_fiche_detaillee(matricule: str, db: Session = Depends(get_db)):
    import re
    if re.fullmatch(r"NV[0-9]{6}", matricule) is None:
        raise HTTPException(status_code=422, detail="Matricule invalide")
    try:
        fiche = obtenir_fiche_detaillee(db, matricule)
    except SQLAlchemyError as erreur:
        raise HTTPException(status_code=503, detail="Fiche indisponible") from erreur
    if fiche is None:
        raise HTTPException(status_code=404, detail="Salarie introuvable")
    return fiche
