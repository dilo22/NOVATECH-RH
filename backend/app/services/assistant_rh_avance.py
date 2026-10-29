
import re
import unicodedata

from sqlalchemy import text
from backend.app.db.session import engine


VILLES = (
    "toulon", "brest", "paris", "lyon",
    "nantes", "bordeaux", "lille", "marseille",
)


def normaliser(chaine: str) -> str:
    chaine = unicodedata.normalize("NFKD", chaine.lower())

    return "".join(
        caractere
        for caractere in chaine
        if not unicodedata.combining(caractere)
    )


def trouver_ville(question: str):
    q = normaliser(question)

    correspondances = [
        ville for ville in VILLES
        if re.search(rf"\b{re.escape(ville)}\b", q)
    ]

    if len(correspondances) == 1:
        return correspondances[0]

    return None


def executer_question_avancee(question: str):
    q = normaliser(question)

    if not re.search(
        r"\b(combien|nombre|total)\b", q
    ):
        return None

    # Exclure les questions qui nécessitent un autre calcul.
    exclusions = (
        r"\b(actuellement|aujourd.hui|en ce moment|"
        r"a ce jour|en poste|presents?)\b",
        r"\b(salaire|salaires|remuneration|remunerations|"
        r"prime|primes|moyenne|moyen|mediane|"
        r"pourcentage|taux)\b",
        r"\b(pourvu|pourvus|pourvue|pourvues|"
        r"gele|geles|gelee|gelees)\b",
        r"\b(avant|apres|depuis|entre|pendant)\b",
    )

    if any(re.search(motif, q) for motif in exclusions):
        return None

    requete = None
    parametres = {}
    description = None

    # 1. Salariés sans aucune affectation enregistrée
    if (
        re.search(r"\b(salaries?|employes?)\b", q)
        and re.search(r"\bsans affectation\b", q)
    ):
        if trouver_ville(q) is not None:
            return None

        requete = text("""
            SELECT COUNT(*)
            FROM rh.salaries s
            WHERE NOT EXISTS (
                SELECT 1
                FROM rh.affectations a
                WHERE a.salarie_id = s.id
            )
        """)

        description = "salariés sans affectation enregistrée"

    # 2. Postes ouverts par ville
    elif (
        re.search(r"\bpostes?\b", q)
        and re.search(r"\b(ouvert|ouverte|ouverts|ouvertes)\b", q)
    ):
        ville = trouver_ville(q)

        if ville is None:
            return None

        requete = text("""
            SELECT COUNT(*)
            FROM rh.postes_ouverts p
            JOIN rh.sites s
                ON s.code_site = p.code_site
            WHERE p.statut = 'Ouvert'
              AND LOWER(s.ville) = :ville
        """)

        parametres = {"ville": ville}
        description = f"postes ouverts à {ville.title()}"

    # 3. Salariés ayant une affectation enregistrée par ville
    elif (
        re.search(r"\b(salaries?|employes?)\b", q)
        and re.search(
            r"\b(affecte|affectes|affectee|affectees|"
            r"affectation|affectations)\b",
            q
        )
    ):
        ville = trouver_ville(q)

        if ville is None:
            return None

        requete = text("""
            SELECT COUNT(DISTINCT a.salarie_id)
            FROM rh.affectations a
            JOIN rh.sites s
                ON s.code_site = a.code_site
            WHERE LOWER(s.ville) = :ville
        """)

        parametres = {"ville": ville}
        description = (
            f"salariés ayant une affectation enregistrée "
            f"à {ville.title()}"
        )

    # 4. Enregistrements de formations réussies
    elif (
        re.search(r"\bformations?\b", q)
        and re.search(
            r"\b(reussi|reussie|reussis|reussies)\b", q
        )
    ):
        # Ne pas confondre les formations et les salariés.
        if re.search(
            r"\b(salaries?|employes?|personnes?|personnel)\b",
            q
        ):
            return None

        if trouver_ville(q) is not None:
            return None

        requete = text("""
            SELECT COUNT(*)
            FROM rh.formations_suivies
            WHERE resultat = 'Reussie'
        """)

        description = "enregistrements de formations réussies"

    if requete is None:
        return None

    with engine.connect() as connexion:
        valeur = connexion.execute(
            requete,
            parametres
        ).scalar_one()

    return {
        "modele": "PostgreSQL",
        "reponse": (
            f"La base NOVATECH RH contient "
            f"{valeur} {description}."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
    }
