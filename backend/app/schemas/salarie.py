
from datetime import date

from pydantic import BaseModel, ConfigDict


class SalarieResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str
    date_embauche: date | None = None
    statut_source: str | None = None


class SalariesPage(BaseModel):
    total: int
    page: int
    taille: int
    pages: int
    resultats: list[SalarieResponse]


class SuggestionSalarie(BaseModel):
    matricule: str
    nom: str
    prenom: str


class SuggestionsSalaries(BaseModel):
    total: int
    resultats: list[SuggestionSalarie]
