import re
import unicodedata

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from backend.app.services.assistant_execution import executer_intention_rh
from backend.app.services.ollama_service import poser_question
from backend.app.services.assistant_rh import obtenir_reponse_statistique
from backend.app.services.assistant_rh_avance import executer_question_avancee
from backend.app.services.assistant_contrats import executer_question_contrats
from backend.app.services.assistant_competences import executer_question_competences
from backend.app.services.assistant_competences_niveaux import (
    executer_question_competences_niveaux
)
from backend.app.services.assistant_departements import (
    executer_question_departements
)
from backend.app.services.validation_couverture_rh import (
    valider_consultation_fiche,
    valider_couverture_question,
    est_formulation_generale_couverte,
    contient_reference_interne,
)
from backend.app.services.assistant_fiches import executer_consultation_fiche
from backend.app.services.assistant_multicriteres import traiter_recherche_multicriteres
router = APIRouter(
    prefix="/api/assistant",
    tags=["Assistant IA"]
)


class QuestionAssistant(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def est_question_donnees_rh(question: str) -> bool:
    if contient_reference_interne(question):
        return True
    texte = unicodedata.normalize("NFKD", question.lower())
    texte = "".join(
        c for c in texte
        if not unicodedata.combining(c)
    )

    # Indicateurs et demandes quantitatives
    indicateurs = (
        r"\b(combien|nombre|total|effectif|liste|"
        r"quels|quelles|qui|moyenne|moyen|moyenne|"
        r"repartition|statistique|statistiques|"
        r"montant|somme|pourcentage|taux)\b"
    )

    # Données propres à NOVATECH RH
    objets_rh = (
        r"\b(salaries?|employes?|personnel|sites?|"
        r"departements?|postes?|formations?|"
        r"competences?|affectations?|contrats?|"
        r"absences?|remunerations?|anomalies?|"
        r"salaires?|paies?|primes?|evaluations?|"
        r"recrutements?|effectifs?)\b"
    )

    # Références à l'organisation ou à sa base
    contexte = (
        r"\b(novatech|notre|nos|base|entreprise)\b"
    )

    demande_rh = bool(
        re.search(indicateurs, texte)
        and re.search(objets_rh, texte)
    )

    contexte_rh = bool(
        re.search(contexte, texte)
        and re.search(objets_rh, texte)
    )

    return demande_rh or contexte_rh


def question_necessite_traitement_special(question: str) -> bool:
    """
    Détecte certaines questions RH qui nécessitent
    des requêtes SQL spécialisées non encore implémentées.
    """
    texte = unicodedata.normalize("NFKD", question.lower())
    texte = "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )
    if re.search(r"\b(sql|python|linux|power\s*bi|competences?)\b",texte):
        if re.search(
            r"\b(niveau|niveaux|certifie|certifies|"
            r"certifiee|certifiees|validation)\b",
            texte
        ):
            return True

    # Plusieurs statuts de formation demandés ensemble
    if (
        re.search(r"\bformations?\b", texte)
        and re.search(r"\breussi(?:e|s|es)?\b", texte)
        and re.search(r"\bechoue(?:e|s|es)?\b", texte)
    ):
        return True

    # Affectations filtrées par une période
    if (
        re.search(r"\b(affecte|affectes|affectation|affectations)\b", texte)
        and re.search(
            r"\b(depuis|avant|apres|entre|pendant)\b"
            r"|\b(?:19|20)\d{2}\b",
            texte
        )
    ):
        return True

    # Postes ouverts avec un filtre de criticité
    if (
        re.search(r"\bpostes?\b", texte)
        and re.search(r"\b(criticite|critique|elevee|faible)\b", texte)
    ):
        return True

    # Salariés filtrés par type de contrat
    if (
        re.search(r"\b(salaries?|employes?|effectifs?|personnel)\b", texte)
        and re.search(r"\b(cdi|cdd|interim|alternance)\b", texte)
    ):
        return True

    return False

def question_rh_multicriteres_non_supportee(question: str) -> bool:
    texte = unicodedata.normalize("NFKD", question.lower())
    texte = "".join(
        c for c in texte
        if not unicodedata.combining(c)
    )

    competence = bool(re.search(
        r"\b(sql|python|linux|power\s*bi|competences?)\b",
        texte
    ))

    contrat = bool(re.search(
        r"\b(cdi|cdd|alternance|interim|contrats?)\b",
        texte
    ))

    formation = bool(re.search(
        r"\b(formations?|reussi(?:e|s|es)?|"
        r"echoue(?:e|s|es)?)\b",
        texte
    ))

    # Compétence + contrat : requête combinée non implémentée.
    if competence and contrat:
        return True

    # Compétence + formation : requête combinée non implémentée.
    if competence and formation:
        return True

    return False

@router.post("/question")
def question_assistant(donnees: QuestionAssistant):
    question = donnees.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="La question ne peut pas être vide."
        )
    try:
        consultation = valider_consultation_fiche(question)
        if consultation is not None:
            return executer_consultation_fiche(**consultation)
        # Cette frontière précède TOUS les services de réponse SQL et Ollama.
        # Aucun échec de service ne déclenche un autre calcul ou une génération.
        couverture = valider_couverture_question(question)
        if couverture["couverte"]:
            services = {
                "niveaux": executer_question_competences_niveaux,
                "contrats": executer_question_contrats,
                "competences": executer_question_competences,
                "departements": executer_question_departements,
                "avancee": executer_question_avancee,
                "statistiques": obtenir_reponse_statistique,
                "intention": executer_intention_rh,
            }
            reponse = services[couverture["service"]](couverture["question"])
            if reponse is not None:
                return reponse
        else:
            # Une recherche entièrement reconnue n'est jamais réinterprétée
            # par un service historique moins précis ou par Ollama.
            reponse_multicriteres = traiter_recherche_multicriteres(question)
            if reponse_multicriteres is not None:
                return reponse_multicriteres
            if est_question_generale(question):
                return poser_question(question)

        return {
            "modele": "Système RH",
            "reponse": (
                "Cette demande n'est pas prise en charge : sa couverture "
                "complète n'est pas garantie. Aucune réponse sur les données "
                "RH ne sera produite en ignorant une condition. "
                "Veuillez reformuler une question simple et explicite."
            ),
            "tokens_generes": 0,
            "duree_secondes": 0,
        }
    except ValueError as erreur:
        raise HTTPException(
            status_code=400,
            detail=str(erreur)
        ) from erreur

    except RuntimeError as erreur:
        raise HTTPException(
            status_code=503,
            detail=str(erreur)
        ) from erreur



def est_question_generale(question: str) -> bool:
    return est_formulation_generale_couverte(question)
