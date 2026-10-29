
from backend.app.services.detection_criteres_rh import (
    detecter_criteres_rh
)


# Combinaisons de critères autorisées pour les services existants.
COMBINAISONS_AUTORISEES = {
    frozenset(),
    frozenset({"contrat"}),
    frozenset({"competence"}),
    frozenset({"competence", "niveau"}),
    frozenset({"site"}),
    frozenset({"poste"}),
    frozenset({"poste", "site"}),
    frozenset({"formation"}),
    frozenset({"departement"}),
}


def verifier_politique_requete(question: str) -> dict:
    criteres = detecter_criteres_rh(question)

    autorisee = frozenset(criteres) in COMBINAISONS_AUTORISEES

    return {
        "autorisee": autorisee,
        "criteres": sorted(criteres),
        "raison": (
            "Combinaison de critères autorisée."
            if autorisee
            else "Combinaison de critères non prise en charge."
        ),
    }
