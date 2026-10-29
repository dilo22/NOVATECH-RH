
import re
import unicodedata

from sqlalchemy import text
from backend.app.db.session import engine


REQUETE_CONTRATS = text("""
    SELECT COUNT(DISTINCT c.salarie_id)
    FROM rh.contrats c
    JOIN rh.salaries s
        ON s.id = c.salarie_id
    WHERE UPPER(TRIM(c.type_contrat)) = :type_contrat
""")


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


def executer_question_contrats(question: str):
    q = normaliser(question)

    # Accepter uniquement une demande de comptage
    if not re.search(
        r"\b(combien|nombre|total|effectif)\b", q
    ):
        return None

    # La question doit concerner des salariés
    if not re.search(
        r"\b(salaries?|employes?|personnel|effectifs?)\b", q
    ):
        return None

    # Détecter les types de contrat
    types = re.findall(
        r"\b(CDI|CDD|alternance)\b",
        q,
        flags=re.IGNORECASE
    )

    types = set(type_contrat.upper() for type_contrat in types)

    # Une seule catégorie par question
    if len(types) != 1:
        return None

    type_contrat = next(iter(types))

    # Refuser les filtres non implémentés
    exclusions = (
        r"\b(actuellement|aujourd.hui|actifs?|actives?)\b",
        r"\b(depuis|avant|apres|entre|pendant)\b",
        r"\b(salaires?|remunerations?|moyenne|moyen)\b",
        r"\b(sans|par|avec|ayant)\b",
        r"\b(toulon|brest|paris|lyon|nantes|"
        r"bordeaux|lille|marseille)\b",
        r"\b(?:19|20)\d{2}\b",
    )

    if any(re.search(motif, q) for motif in exclusions):
        return None

    with engine.connect() as connexion:
        nombre = connexion.execute(
            REQUETE_CONTRATS,
            {"type_contrat": type_contrat}
        ).scalar_one()

    return {
        "modele": "PostgreSQL",
        "reponse": (
            f"La base NOVATECH RH contient {nombre} "
            f"salariés distincts ayant un contrat "
            f"de type {type_contrat} enregistré."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
    }
