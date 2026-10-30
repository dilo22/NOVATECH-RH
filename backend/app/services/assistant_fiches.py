"""Consultation déterministe locale : aucune fiche ni question envoyée à Ollama.

Mode de développement explicitement autorisé : utilisateur local unique,
données fictives, consultation sans authentification ni restriction de rôle.
Avant un usage partagé/réel, ajouter les permissions à l'entrée de ce service
ET aux routes exposant les mêmes données, avant l'appel au service de fiches.
"""
from datetime import date
import re

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.session import SessionLocal
from backend.app.services.fiche_salarie import obtenir_fiche_salarie


INTENTIONS = frozenset({"fiche", "competences", "formations", "affectation"})


def _valeur(valeur):
    return str(valeur) if valeur is not None and str(valeur).strip() else "non renseigné"


def _competences(fiche):
    libelles = dict.fromkeys(ligne.get("competence") for ligne in fiche.get("competences", [])
                             if ligne.get("competence"))
    return "Compétences enregistrées :\n" + (
        "\n".join(f"- {libelle}" for libelle in libelles)
        if libelles else "Aucune compétence enregistrée."
    )


def _formations(fiche):
    lignes = []
    for formation in fiche.get("formations", []):
        lignes.append(
            f"- {_valeur(formation.get('formation'))} ; "
            f"date : {_valeur(formation.get('date_formation'))} ; "
            f"expiration : {_valeur(formation.get('date_expiration'))}"
        )
    return "Formations suivies enregistrées :\n" + (
        "\n".join(lignes) if lignes else "Aucune formation enregistrée."
    )


def _affectations(fiche, reference: date):
    lignes = []
    incompletes = False
    for affectation in fiche.get("affectations", []):
        debut, fin = affectation.get("date_debut"), affectation.get("date_fin")
        if debut is None:
            incompletes = True
            continue
        if debut <= reference and (fin is None or fin >= reference):
            lignes.append(
                f"- Site : {_valeur(affectation.get('code_site'))} ; "
                f"département : {_valeur(affectation.get('code_departement'))} ; "
                f"début : {debut} ; fin : {fin if fin is not None else 'non renseignée'}"
            )
    resultat = f"Affectations actuelles au {reference} :\n" + (
        "\n".join(lignes) if lignes else "Aucune affectation actuelle identifiée."
    )
    if incompletes:
        resultat += "\nCertaines affectations sont indéterminables : date de début absente."
    return resultat


def executer_consultation_fiche(intention: str, matricule: str) -> dict:
    """Frontière unique pour ajouter ultérieurement les permissions utilisateur.

    Le filtrage de sortie est explicite : ne jamais sérialiser la fiche brute.
    Le service partagé et ses requêtes paramétrées restent inchangés.
    """
    if intention not in INTENTIONS or re.fullmatch(r"NV[0-9]{6}", matricule) is None:
        raise ValueError("Consultation individuelle non prise en charge.")
    try:
        with SessionLocal() as db:
            fiche = obtenir_fiche_salarie(db=db, matricule=matricule)
            # Date PostgreSQL : cohérence avec les autres calculs d'affectation.
            reference = db.scalar(text("SELECT CURRENT_DATE")) if (
                fiche is not None and intention in {"fiche", "affectation"}
            ) else None
    except SQLAlchemyError as erreur:
        raise RuntimeError("Consultation des fiches temporairement indisponible.") from erreur

    if fiche is None:
        reponse = f"Aucun salarié trouvé pour le matricule {matricule}."
    else:
        blocs = [f"Matricule : {matricule}"]
        if intention == "fiche":
            salarie = fiche.get("salarie", {})
            blocs.extend([f"Nom : {_valeur(salarie.get('nom'))}",
                          f"Prénom : {_valeur(salarie.get('prenom'))}"])
        if intention in {"fiche", "affectation"}:
            blocs.append(_affectations(fiche, reference))
        if intention in {"fiche", "competences"}:
            blocs.append(_competences(fiche))
        if intention in {"fiche", "formations"}:
            blocs.append(_formations(fiche))
        reponse = "\n\n".join(blocs)
    return {"modele": "PostgreSQL", "reponse": reponse,
            "tokens_generes": 0, "duree_secondes": 0}
