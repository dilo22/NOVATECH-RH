
import re
import unicodedata

from sqlalchemy import text

from backend.app.db.session import engine
from backend.app.services.assistant_intentions import (
    classifier_question,
    INTENTIONS_AUTORISEES,
    VILLES_AUTORISEES,
)


# Requêtes SQL prédéfinies et autorisées
REQUETES = {
    "compter_salaries_affectes": text("""
        SELECT COUNT(DISTINCT a.salarie_id)
        FROM rh.affectations a
        JOIN rh.sites s
            ON s.code_site = a.code_site
        WHERE LOWER(s.ville) = :ville
    """),

    "compter_postes_ouverts": text("""
        SELECT COUNT(*)
        FROM rh.postes_ouverts p
        JOIN rh.sites s
            ON s.code_site = p.code_site
        WHERE LOWER(s.ville) = :ville
          AND p.statut = 'Ouvert'
    """),
}


def normaliser_texte(texte: str) -> str:
    """Normalise les accents et les majuscules."""
    texte = unicodedata.normalize("NFKD", texte.lower())

    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


def intention_coherente(question: str, intention: str) -> bool:
    """
    Vérifie que l'intention proposée par l'IA correspond
    réellement à la question de l'utilisateur.
    """

    if not isinstance(question, str):
        return False

    texte = normaliser_texte(question)

    # Exclure les demandes nécessitant d'autres calculs SQL
    exclusions = (
        r"\b(actuellement|aujourd.hui|en ce moment|"
        r"a ce jour|en poste|presents?)\b",

        r"\b(pourvus?|pourvues?|geles?|gelees?|"
        r"vacants?|vacantes?)\b",

        r"\b(salaires?|remunerations?|paies?|primes?|"
        r"revenus?|couts?|budgets?)\b",

        r"\b(moyenne|moyen|mediane|minimum|maximum|"
        r"pourcentage|taux)\b",
    )

    for motif in exclusions:
        if re.search(motif, texte):
            return False

    # Intention 1 : salariés ayant une affectation enregistrée
    if intention == "compter_salaries_affectes":

        personnes = re.search(
            r"\b(salaries?|employes?|effectifs?|personnel)\b",
            texte
        )

        affectation = re.search(
            r"\b(affecte|affectes|affectee|affectees|"
            r"affecter|affectation|affectations|"
            r"travaillent|travaillant|travaille|"
            r"site|implantation)\b",
            texte
        )

        return bool(personnes and affectation)

    # Intention 2 : postes au statut Ouvert
    if intention == "compter_postes_ouverts":

        poste = re.search(
            r"\bpostes?\b",
            texte
        )

        ouvert = re.search(
            r"\b(ouvert|ouverte|ouverts|ouvertes)\b",
            texte
        )

        return bool(poste and ouvert)

    # Toute autre intention est refusée
    return False


def executer_intention_rh(question: str):
    """
    1. Classifier la question avec Qwen2.5.
    2. Vérifier l'intention et la ville.
    3. Contrôler la cohérence métier.
    4. Exécuter uniquement une requête SQL prédéfinie.
    5. Retourner une réponse structurée.
    """

    classification = classifier_question(question)

    intention = classification.get("intention")
    ville = classification.get("ville")

    # Vérifier que l'intention est autorisée
    if intention not in INTENTIONS_AUTORISEES:
        return None

    # Vérifier que la ville est autorisée
    if ville not in VILLES_AUTORISEES:
        return None

    # Vérifier la cohérence de la classification IA
    if not intention_coherente(question, intention):
        return None

    # Récupérer exclusivement une requête prédéfinie
    requete = REQUETES.get(intention)

    if requete is None:
        return None

    # Exécution SQL paramétrée
    with engine.connect() as connexion:
        nombre = connexion.execute(
            requete,
            {"ville": ville}
        ).scalar_one()

    # Construire la réponse selon l'intention
    if intention == "compter_salaries_affectes":

        description = (
            f"salariés ayant une affectation enregistrée "
            f"à {ville.title()}"
        )

    elif intention == "compter_postes_ouverts":

        description = (
            f"postes ouverts à {ville.title()}"
        )

    else:
        return None

    return {
        "modele": "PostgreSQL + Qwen2.5",
        "reponse": (
            f"La base NOVATECH RH contient "
            f"{nombre} {description}."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
        "intention": intention,
        "ville": ville,
    }
