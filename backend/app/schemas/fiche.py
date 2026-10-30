from datetime import date
from pydantic import BaseModel, ConfigDict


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


