from datetime import date
from decimal import Decimal
from pydantic import BaseModel
from backend.app.schemas.fiche import SalarieFiche, AffectationFiche, CompetenceFiche, FormationFiche


class GeneralDetail(SalarieFiche):
    date_naissance: date | None
    genre: str | None
    email: str | None
    temps_travail_source: str | None


class ContratDetail(BaseModel):
    type_contrat: str
    date_debut: date
    date_fin: date | None
    heures_hebdo: Decimal | None
    statut_contrat: str | None
    salaire_annuel_eur: Decimal | None


class AbsenceDetail(BaseModel):
    motif: str
    date_debut: date
    date_fin: date
    validation: str | None


class EvaluationDetail(BaseModel):
    annee: int
    performance: int | None
    potentiel: int | None
    decision: str | None
    manager_matricule: str | None


class RemunerationDetail(BaseModel):
    annee: int
    salaire_brut_annuel: Decimal | None
    prime_annuelle: Decimal | None
    bande_salariale: str | None


class FicheDetaillee(BaseModel):
    salarie: GeneralDetail
    date_reference: date
    affectations: list[AffectationFiche]
    affectations_actuelles: list[AffectationFiche]
    competences: list[CompetenceFiche]
    formations: list[FormationFiche]
    contrats: list[ContratDetail]
    absences: list[AbsenceDetail]
    evaluations: list[EvaluationDetail]
    remunerations: list[RemunerationDetail]
