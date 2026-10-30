"""Critères internes ; aucun champ SQL libre ni champ métier implicite."""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


@dataclass(frozen=True)
class ClauseRecherche:
    famille: Literal["departement", "site", "contrat", "competence", "formation"]
    valeur: str | None = None
    portee: Literal["enregistre", "courant", "suivie_datee"] = "enregistre"
    niveau: int | None = None
    comparaison: Literal["egal", "minimum"] = "egal"


@dataclass(frozen=True)
class DemandeRecherche:
    mode: Literal["comptage", "liste"]
    clauses: tuple[ClauseRecherche, ...]


class Critere(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AffectationCourante(Critere):
    code_departement: str | None = None
    code_site: str | None = None

    @model_validator(mode="after")
    def verifier(self):
        if self.code_departement is None and self.code_site is None:
            raise ValueError("Affectation sans critère")
        return self


class ContratCritere(Critere):
    type_contrat: str
    portee: Literal["enregistre", "courant"] = "enregistre"


class CompetenceCritere(Critere):
    competence_id: int = Field(gt=0)
    niveau: int | None = Field(default=None, ge=1, le=5)
    comparaison: Literal["egal", "minimum"] = "egal"

    @model_validator(mode="after")
    def verifier(self):
        if self.niveau is None and self.comparaison != "egal":
            raise ValueError("Comparaison sans niveau")
        return self


class FormationCritere(Critere):
    formation_id: int | None = Field(default=None, gt=0)
    portee: Literal["enregistre", "suivie_datee"] = "enregistre"


class RechercheRH(Critere):
    mode: Literal["comptage", "liste"]
    affectation: AffectationCourante | None = None
    contrat: ContratCritere | None = None
    competence: CompetenceCritere | None = None
    formation: FormationCritere | None = None
    limite: int = Field(default=50, ge=1, le=50)

    @model_validator(mode="after")
    def verifier(self):
        if all(getattr(self, nom) is None for nom in ("affectation", "contrat", "competence", "formation")):
            raise ValueError("Recherche sans critère")
        return self


class SalarieRecherche(Critere):
    matricule: str
    nom: str
    prenom: str


class ResultatRecherche(Critere):
    total: int = Field(ge=0)
    salaries: tuple[SalarieRecherche, ...] = ()
