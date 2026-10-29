
import re
import unicodedata

from sqlalchemy import text
from backend.app.db.session import engine


REQUETE_COMPETENCES = text("""
    SELECT id, libelle
    FROM rh.competences
    ORDER BY libelle
""")


REQUETE_SALARIES_COMPETENCE = text("""
    SELECT COUNT(DISTINCT sc.salarie_id)
    FROM rh.salarie_competences sc
    JOIN rh.salaries s
        ON s.id = sc.salarie_id
    WHERE sc.competence_id = :competence_id
""")


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())

    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


def executer_question_competences(question: str):
    q = normaliser(question)

    # La question doit demander un comptage.
    if not re.search(
        r"\b(combien|nombre|total|effectif)\b", q
    ):
        return None

    # La question doit concerner des salariés.
    if not re.search(
        r"\b(salaries?|employes?|personnes?|effectifs?|personnel)\b",
        q
    ):
        return None

    # Vérifier que la question parle de compétences.
    if not re.search(
        r"\b(competences?|maitrise|maitrisent|maitrisant|"
        r"possedent|possede|possedant|possedants|"
        r"connaissent|connaissance|connaissances|"
        r"ont|ayant|detiennent|detenant)\b",
        q
    ):
        return None

    # Refuser les filtres non implémentés.
    exclusions = (
        r"\b(actuellement|aujourd.hui|actifs?|actives?)\b",
        r"\b(depuis|avant|apres|entre|pendant)\b",
        r"\b(niveau|niveaux|certifie|certifies|"
        r"certifiee|certifiees|validation)\b",
        r"\b(sans|par|avec|plus de|moins de|au moins)\b",
        r"\b(cdi|cdd|alternance|contrat|contrats)\b",
        r"\b(toulon|brest|paris|lyon|nantes|"
        r"bordeaux|lille|marseille)\b",
        r"\b(?:19|20)\d{2}\b",
    )

    if any(re.search(motif, q) for motif in exclusions):
        return None

    # Lire le référentiel réel de PostgreSQL.
    with engine.connect() as connexion:
        competences = connexion.execute(
            REQUETE_COMPETENCES
        ).fetchall()

    # Rechercher les compétences mentionnées dans la question.
    correspondances = []

    for competence_id, libelle in competences:
        libelle_normalise = normaliser(libelle)

        motif = (
            r"(?<!\w)"
            + re.escape(libelle_normalise)
            + r"(?!\w)"
        )

        if re.search(motif, q):
            correspondances.append(
                (competence_id, libelle)
            )

    # Une seule compétence doit être identifiée.
    if len(correspondances) != 1:
        return None

    competence_id, libelle = correspondances[0]

    # Refuser les questions qui mentionnent explicitement
    # plusieurs compétences.
    # Le contrôle précédent couvre les libellés complets
    # présents dans le référentiel.

    with engine.connect() as connexion:
        nombre = connexion.execute(
            REQUETE_SALARIES_COMPETENCE,
            {"competence_id": competence_id}
        ).scalar_one()

    return {
        "modele": "PostgreSQL",
        "reponse": (
            f"La base NOVATECH RH contient {nombre} "
            f"salariés distincts ayant la compétence "
            f"« {libelle} » enregistrée."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
        "competence": libelle,
    }
