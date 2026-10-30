"""Grammaire bornée ET, puis résolution non ambiguë dans les référentiels."""
import re

from sqlalchemy import text

from backend.app.schemas.recherche_rh import (
    AffectationCourante, ClauseRecherche, CompetenceCritere, ContratCritere,
    DemandeRecherche, FormationCritere, RechercheRH,
)
from backend.app.services.validation_couverture_rh import normaliser_formulation


class RechercheRefusee(ValueError):
    pass


def analyser_recherche(question: str) -> DemandeRecherche | None:
    """Chaque clause est reconnue en entier ; jamais de suppression de texte."""
    texte = normaliser_formulation(question)
    debut = re.fullmatch(r"(?P<mode>quels salaries|combien de salaries) (?P<corps>.+)", texte)
    if debut is None:
        return None
    # Séparer uniquement les débuts de clauses métier explicites. Un « et »
    # entre deux valeurs reste dans la valeur, qui devra être résolue entière.
    morceaux = re.split(
        r"\s+(?:et\s+)?(?=(?:travaillent\b|possedent\b|ont suivi\b|ont une\b"
        r"|en (?:cdi|cdd|alternance)\b|du departement\b))", debut["corps"]
    )
    clauses = []
    for morceau in morceaux:
        clause = _analyser_clause(morceau)
        if clause is None or any(c.famille == clause.famille for c in clauses):
            return None
        clauses.append(clause)
    return DemandeRecherche("liste" if debut["mode"] == "quels salaries" else "comptage", tuple(clauses))


def _analyser_clause(texte):
    for motif, famille in (
        (r"(?:travaillent en|travaillent dans le departement|du departement) (.+)", "departement"),
        (r"travaillent (?:a|sur le site de) (.+)", "site"),
    ):
        match = re.fullmatch(motif, texte)
        if match:
            return ClauseRecherche(famille, match[1])
    match = re.fullmatch(r"en (.+?)( en cours)?", texte)
    if match:
        return ClauseRecherche("contrat", match[1], "courant" if match[2] else "enregistre")
    match = re.fullmatch(r"possedent (?:la competence )?(.+)", texte)
    if match:
        valeur = match[1]
        niveau = re.fullmatch(r"(.+?) (?:au )?niveau ([1-5])(?: (ou superieur))?", valeur)
        if niveau:
            return ClauseRecherche("competence", niveau[1], niveau=int(niveau[2]),
                                   comparaison="minimum" if niveau[3] else "egal")
        return ClauseRecherche("competence", valeur)
    match = re.fullmatch(r"ont (suivi une formation|une formation enregistree)(?: intitulee (.+))?", texte)
    if match:
        return ClauseRecherche("formation", match[2],
                               "suivie_datee" if match[1] == "suivi une formation" else "enregistre")
    return None


def _resoudre(db, requete, valeur, famille):
    lignes = db.execute(text(requete)).all()
    trouves = [identifiant for identifiant, libelle in lignes
               if normaliser_formulation(libelle) == valeur]
    if len(trouves) != 1:
        raise RechercheRefusee(f"Valeur inconnue ou ambiguë pour le critère {famille}.")
    return trouves[0]


def resoudre_recherche(db, demande: DemandeRecherche) -> RechercheRH:
    """Résoudre tous les critères AVANT toute requête sur les salariés."""
    familles = [clause.famille for clause in demande.clauses]
    if not familles or len(familles) != len(set(familles)):
        raise RechercheRefusee("Critères absents ou répétés : demande ambiguë.")
    affectation = {}
    criteres = {}
    for clause in demande.clauses:
        if clause.famille == "departement":
            affectation["code_departement"] = _resoudre(db,
                "SELECT code_departement, libelle FROM rh.departements", clause.valeur, "département")
        elif clause.famille == "site":
            affectation["code_site"] = _resoudre(db,
                "SELECT code_site, ville FROM rh.sites", clause.valeur, "site")
        elif clause.famille == "contrat":
            valeur = _resoudre(db,
                "SELECT DISTINCT type_contrat, type_contrat FROM rh.contrats", clause.valeur, "contrat")
            criteres["contrat"] = ContratCritere(type_contrat=valeur, portee=clause.portee)
        elif clause.famille == "competence":
            identifiant = _resoudre(db,
                "SELECT id, libelle FROM rh.competences", clause.valeur, "compétence")
            criteres["competence"] = CompetenceCritere(competence_id=identifiant,
                niveau=clause.niveau, comparaison=clause.comparaison)
        elif clause.famille == "formation":
            identifiant = None if clause.valeur is None else _resoudre(db,
                "SELECT id, intitule FROM rh.catalogue_formations", clause.valeur, "formation")
            criteres["formation"] = FormationCritere(formation_id=identifiant, portee=clause.portee)
        else:
            raise RechercheRefusee("Critère non pris en charge.")
    if affectation:
        criteres["affectation"] = AffectationCourante(**affectation)
    return RechercheRH(mode=demande.mode, **criteres)
