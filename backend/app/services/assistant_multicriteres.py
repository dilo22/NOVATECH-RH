"""Mode local, utilisateur unique, données fictives, sans authentification.

Ne transmet ni question ni résultat à Ollama. Ajouter les futures permissions
ici avant les lectures, ainsi qu'aux autres routes RH, pour un usage partagé.
"""
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.session import SessionLocal
from backend.app.services.validation_recherche_rh import (
    RechercheRefusee, analyser_recherche, resoudre_recherche,
)
from backend.app.services.recherche_rh import executer_recherche


def traiter_recherche_multicriteres(question: str) -> dict | None:
    demande = analyser_recherche(question)
    if demande is None:
        return None
    try:
        with SessionLocal() as db:
            recherche = resoudre_recherche(db, demande)
            resultat = executer_recherche(db, recherche)
    except RechercheRefusee as erreur:
        return _reponse("Système RH", str(erreur))
    except SQLAlchemyError as erreur:
        raise RuntimeError("Recherche RH temporairement indisponible.") from erreur
    texte = f"{resultat.total} salariés correspondent aux critères demandés."
    if recherche.mode == "liste":
        if resultat.salaries:
            texte += "\n\n" + "\n".join(
                f"- {s.matricule} — {s.nom} {s.prenom}" for s in resultat.salaries)
        texte += f"\n\n{len(resultat.salaries)} affichés sur {resultat.total}."
        if resultat.total > len(resultat.salaries):
            texte += f" Liste tronquée à {recherche.limite} salariés."
    return _reponse("PostgreSQL", texte)


def _reponse(modele, texte):
    return {"modele": modele, "reponse": texte, "tokens_generes": 0, "duree_secondes": 0}
