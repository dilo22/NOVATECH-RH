
import re

from sqlalchemy import text

from backend.app.db.session import engine
from backend.app.services.detection_criteres_rh import (
    normaliser_question,
    charger_departements,
)
from backend.app.services.validation_couverture_rh import (
    valider_couverture_departement
)

def executer_question_departements(question: str):
    """
    Répond uniquement aux demandes simples
    d'effectif actuel par département.

    Retourne None si la question n'est pas reconnue.
    """
    validation = valider_couverture_departement(question)

    if not validation["couverte"]:
        return None
    texte_question = normaliser_question(question)

    # Limiter le service aux questions de comptage.
    if not re.search(
        r"\b(combien|nombre|effectif)\b",
        texte_question
    ):
        return None

    departements_trouves = []

    for libelle in charger_departements():
        libelle_normalise = normaliser_question(libelle)

        motif = (
            r"(?<!\w)"
            + re.escape(libelle_normalise)
            + r"(?!\w)"
        )

        if re.search(motif, texte_question):
            departements_trouves.append(libelle)

    # Ne pas choisir arbitrairement entre plusieurs départements.
    if len(departements_trouves) != 1:
        return None

    departement = departements_trouves[0]

    # Exiger un contexte explicite de département.
    # Cela évite de confondre la compétence Logistique
    # avec le département Logistique.
    contexte_departement = bool(re.search(
        r"\b(departements?|services?|"
        r"travaillent?\s+(?:en|dans|au|aux))\b",
        texte_question
    ))

    if not contexte_departement:
        return None

    requete = text("""
        SELECT COUNT(DISTINCT a.salarie_id)
        FROM rh.affectations a
        JOIN rh.departements d
          ON d.code_departement = a.code_departement
        WHERE d.libelle = :departement
          AND a.date_debut <= CURRENT_DATE
          AND (
              a.date_fin IS NULL
              OR a.date_fin >= CURRENT_DATE
          )
    """)

    with engine.connect() as connexion:
        effectif = connexion.execute(
            requete,
            {"departement": departement}
        ).scalar_one()

    return {
        "reponse": (
            f"La base NOVATECH RH contient "
            f"{effectif} salariés distincts actuellement "
            f"affectés au département « {departement} »."
        ),
        "modele": "PostgreSQL"
    }
