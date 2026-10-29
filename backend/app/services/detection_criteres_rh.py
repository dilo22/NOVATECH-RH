
import re
import unicodedata
import time
from threading import Lock
from sqlalchemy import text
from backend.app.db.session import engine
from functools import lru_cache

def normaliser_question(question: str) -> str:
    texte = unicodedata.normalize("NFKD", question.lower())

    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


MOTIFS_CRITERES = {
    "contrat": r"\b(cdi|cdd|alternance|interim|contrats?)\b",
    "competence": r"\b(competences?)\b",
    "niveau": r"\bniveaux?\b",
    "site": (
        r"\b(toulon|brest|paris|lyon|nantes|"
        r"bordeaux|lille|marseille|sites?)\b"
    ),
    "formation": (
        r"\b(formations?|reussi(?:e|s|es)?|"
        r"echoue(?:e|s|es)?)\b"
    ),
    "date": (
        r"\b(depuis|avant|apres|entre|pendant)\b"
        r"|\b(?:19|20)\d{2}\b"
    ),
    "departement": r"\bdepartements?\b",
    "poste": r"\bpostes?\b",
    "age": (
    r"\b(ages?|ans)\b"
    r"|\b(?:plus|moins)\s+de\s+\d+\s+ans\b"
    ),
    "genre": (
        r"\b(femmes?|hommes?|"
        r"feminin(?:e|s|es)?|masculin(?:e|s)?)\b"
    ),
    "absence": (
        r"\b(absences?|absents?|absentes?|"
        r"conges?|arrets?\s+maladie)\b"
    ),
    "remuneration": (
        r"\b(salaires?|remunerations?|"
        r"revenus?|bruts?|nets?)\b"
    ),
}

@lru_cache(maxsize=1)
def charger_competences() -> list[str]:
    with engine.connect() as connexion:
        return list(
            connexion.execute(
                text("""
                    SELECT libelle
                    FROM rh.competences
                    ORDER BY libelle
                """)
            ).scalars().all()
        )


@lru_cache(maxsize=1)
def charger_departements() -> list[str]:
    with engine.connect() as connexion:
        return list(
            connexion.execute(
                text("""
                    SELECT libelle
                    FROM rh.departements
                    ORDER BY libelle
                """)
            ).scalars().all()
        )



def desambiguiser_criteres(
    question: str,
    criteres: set[str]
) -> set[str]:
    """
    Désambiguïse uniquement les libellés présents
    à la fois dans les compétences et départements.

    Conserve tous les critères explicites distincts.
    En cas de doute, conserve les deux critères.
    """
    if not {"competence", "departement"}.issubset(criteres):
        return criteres

    texte = normaliser_question(question)

    competences = {
        normaliser_question(libelle)
        for libelle in charger_competences()
    }

    departements = {
        normaliser_question(libelle)
        for libelle in charger_departements()
    }

    libelles_communs = competences & departements

    def est_present(libelle: str) -> bool:
        motif = r"(?<!\w)" + re.escape(libelle) + r"(?!\w)"
        return bool(re.search(motif, texte))

    competences_exclusives = competences - departements
    departements_exclusifs = departements - competences

    # Une compétence distincte et un département distinct
    # doivent toujours être conservés.
    if (
        any(est_present(x) for x in competences_exclusives)
        and any(est_present(x) for x in departements_exclusifs)
    ):
        return criteres

    # Ne désambiguïser que si un libellé commun est présent.
    if not any(est_present(x) for x in libelles_communs):
        return criteres

    contexte_competence = bool(re.search(
        r"\b(maitrisent?|competences?|"
        r"possedent?|niveaux?)\b",
        texte
    ))

    contexte_departement = bool(re.search(
        r"\b(departements?|services?|"
        r"travaillent?\s+(?:en|dans|au|aux))\b",
        texte
    ))

    if contexte_competence and not contexte_departement:
        if not any(est_present(x) for x in departements_exclusifs):
            criteres.discard("departement")

    elif contexte_departement and not contexte_competence:
        if not any(est_present(x) for x in competences_exclusives):
            criteres.discard("competence")

    return criteres


def detecter_criteres_rh(question: str) -> set[str]:
    texte = normaliser_question(question)

    criteres = {
        critere
        for critere, motif in MOTIFS_CRITERES.items()
        if re.search(motif, texte)
    }

    # Détection des compétences réelles.
    for libelle in charger_competences():
        libelle_normalise = normaliser_question(libelle)

        motif = (
            r"(?<!\w)"
            + re.escape(libelle_normalise)
            + r"(?!\w)"
        )

        if re.search(motif, texte):
            criteres.add("competence")
            break

    # Détection des départements réels.
    for libelle in charger_departements():
        libelle_normalise = normaliser_question(libelle)

        motif = (
            r"(?<!\w)"
            + re.escape(libelle_normalise)
            + r"(?!\w)"
        )

        if re.search(motif, texte):
            criteres.add("departement")
            break

    return desambiguiser_criteres(question, criteres)
