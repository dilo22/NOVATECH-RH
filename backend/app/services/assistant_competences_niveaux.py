
import re
import unicodedata

from sqlalchemy import text
from backend.app.db.session import engine


REQUETE_COMPETENCES = text("""
    SELECT id, libelle
    FROM rh.competences
    ORDER BY libelle
""")

REQUETE_NIVEAU = text("""
    SELECT COUNT(DISTINCT sc.salarie_id)
    FROM rh.salarie_competences sc
    JOIN rh.salaries s ON s.id = sc.salarie_id
    WHERE sc.competence_id = :competence_id
      AND (
          (:comparaison = 'exact' AND sc.niveau = :niveau)
          OR
          (:comparaison = 'minimum' AND sc.niveau >= :niveau)
      )
""")


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(
        c for c in texte
        if not unicodedata.combining(c)
    )


def executer_question_competences_niveaux(question: str):
    q = normaliser(question).strip()

    if not re.search(
        r"\b(combien|nombre|total|effectif)\b", q
    ):
        return None

    if not re.search(
        r"\b(salaries?|employes?|personnes?|personnel|effectifs?)\b",
        q
    ):
        return None

    # Refuser les filtres supplémentaires.
    exclusions = (
        r"\b(actuellement|aujourd.hui|actifs?|actives?)\b",
        r"\b(depuis|avant|apres|entre|pendant)\b",
        r"\b(cdi|cdd|alternance|contrats?)\b",
        r"\b(toulon|brest|paris|lyon|nantes|bordeaux|lille|marseille)\b",
        r"\b(certifie|certifies|certifiee|certifiees|validation)\b",
        r"\b(?:19|20)\d{2}\b",
    )

    if any(re.search(motif, q) for motif in exclusions):
        return None

    # Refuser les comparaisons strictes ou ambiguës.
    if re.search(
        r"\b(inferieur|inferieure|moins de|maximum|au plus|"
        r"superieur a|superieure a|plus de)\b",
        q
    ):
        return None

    if re.search(r"(?<![<>])(?:>|<|<=)(?![=])", q):
        return None

    # Refuser explicitement "niveau 4 ou plus".
    if re.search(r"\bniveau\s*[1-5]\s+ou\s+plus\b", q):
        return None

    # Identifier le mode de comparaison.
    minimum = bool(
        re.search(
            r"\b(au moins|minimum|"
            r"superieur(?:e)?\s+ou\s+egal(?:e)?)\b",
            q
        )
        or ">=" in q
    )

    # Extraire un niveau exact ou minimum.
    motif_niveau = (
        r"\bniveau\s*(?:de\s*)?"
        r"(?:(?:au\s+moins|minimum)\s*)?"
        r"(?:>=\s*)?"
        r"([1-5])\b"
    )

    correspondance_niveau = re.search(motif_niveau, q)

    if correspondance_niveau is None:
        return None

    niveau = int(correspondance_niveau.group(1))

    # Refuser plusieurs niveaux mentionnés.
    # Refuser plusieurs mentions de "niveau".
    if len(re.findall(r"\bniveaux?\b", q)) != 1:
        return None

    # Refuser les questions mentionnant plusieurs valeurs de niveau.
    # Exemples : "niveau 4 ou 5", "niveau 4 et 5".
    if re.search(
        r"\bniveaux?\s*(?:de\s*)?[1-5]\s+(?:et|ou)\s+[1-5]\b",
        q
    ):
        return None

    # Reconnaître le cas "niveau au moins 4".
    if re.search(r"\bniveau\s+au\s+moins\s+[1-5]\b", q):
        minimum = True

    # Refuser les nombres de niveau invalides.
    if re.search(r"\bniveau\s*(?:de\s*)?[06-9]\b", q):
        return None

    with engine.connect() as connexion:
        competences = connexion.execute(
            REQUETE_COMPETENCES
        ).fetchall()

        correspondances = []

        for competence_id, libelle in competences:
            motif = (
                r"(?<!\w)"
                + re.escape(normaliser(libelle))
                + r"(?!\w)"
            )

            if re.search(motif, q):
                correspondances.append(
                    (competence_id, libelle)
                )

        if len(correspondances) != 1:
            return None

        competence_id, libelle = correspondances[0]

        nombre = connexion.execute(
            REQUETE_NIVEAU,
            {
                "competence_id": competence_id,
                "niveau": niveau,
                "comparaison": "minimum" if minimum else "exact",
            }
        ).scalar_one()

    condition = (
        f"au moins une évaluation de niveau {niveau} ou supérieur"
        if minimum
        else f"au moins une évaluation de niveau {niveau}"
    )

    return {
        "modele": "PostgreSQL",
        "reponse": (
            f"La base NOVATECH RH contient {nombre} "
            f"salariés distincts ayant la compétence "
            f"« {libelle} » avec {condition} enregistrée."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
        "competence": libelle,
        "niveau": niveau,
        "comparaison": "minimum" if minimum else "exact",
    }
