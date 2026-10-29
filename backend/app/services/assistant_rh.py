
import re
import unicodedata

from sqlalchemy import text
from backend.app.db.session import engine


REQUETE_STATISTIQUES = text("""
    SELECT
        (SELECT COUNT(*) FROM rh.salaries) AS salaries,
        (SELECT COUNT(*) FROM rh.sites) AS sites,
        (SELECT COUNT(*) FROM rh.departements) AS departements,
        (SELECT COUNT(*) FROM rh.formations_suivies) AS formations_suivies,
        (SELECT COUNT(*) FROM rh.salarie_competences) AS competences_attribuees,
        (SELECT COUNT(*) FROM rh.anomalies_import) AS anomalies
""")


INDICATEURS = {
    "salaries": {
        "mots": ["salarie", "employe", "personnel", "effectif"],
        "libelle": "salariés enregistrés",
    },
    "sites": {
        "mots": ["site", "implantation"],
        "libelle": "sites",
    },
    "departements": {
        "mots": ["departement"],
        "libelle": "départements",
    },
    "formations_suivies": {
        "mots": ["formation"],
        "libelle": "enregistrements de formations suivies",
    },
    "competences_attribuees": {
        "mots": ["competence"],
        "libelle": "compétences attribuées",
    },
    "anomalies": {
        "mots": ["anomalie", "erreur import"],
        "libelle": "anomalies d'import",
    },
}


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


def detecter_indicateur(question: str):
    q = normaliser(question)

    # La question doit demander un comptage.
    if not re.search(
        r"\b(combien|nombre|total|quantite|effectif)\b",
        q
    ):
        return None

    # Exclure les questions qui contiennent des critères
    # ou des restrictions non pris en charge.
    exclusions = (
        r"\b(par|sans|avec|ayant|dont|seulement|uniquement)\b",
        r"\b(actif|active|actifs|actives|actuellement|aujourd.hui)\b",
        r"\b(ouvert|ouverte|ouverts|ouvertes|pourvu|pourvus|"
        r"pourvue|pourvues|gele|geles|gelee|gelees)\b",
        r"\b(reussi|reussie|reussis|reussies|"
        r"echoue|echouee|echoues|echouees|en cours)\b",
        r"\b(interne|internes|externe|externes)\b",
        r"\b(travaille|travaillent|travaillant|"
        r"affecte|affectes|affectee|affectees|affectation)\b",
        r"\b(contrat|contrats|cdi|cdd|alternance|"
        r"salaire|salaires|remuneration|remunerations|"
        r"prime|primes)\b",
        r"\b(moyenne|moyen|mediane|minimum|maximum|"
        r"pourcentage|taux|somme|montant)\b",
        r"\b(avant|apres|depuis|entre|pendant)\b",
        r"\b(?:19|20)\d{2}\b",

        # Compétences spécifiques et niveaux.
        r"\b(sql|python|linux|sap|power\s*bi)\b",
        r"\b(niveau|niveaux|certifie|certifies|"
        r"certifiee|certifiees|validation)\b",

        # Verbes exprimant une possession ou une maîtrise.
        r"\b(ont|possede|possedent|possedant|"
        r"maitrise|maitrisent|connaissent)\b",
    )

    if any(re.search(motif, q) for motif in exclusions):
        return None

    # Rejeter les questions ciblant une ville.
    villes = (
        "toulon", "brest", "paris", "lyon",
        "nantes", "bordeaux", "lille", "marseille"
    )

    if any(
        re.search(rf"\b{ville}\b", q)
        for ville in villes
    ):
        return None

    correspondances = []

    for indicateur, configuration in INDICATEURS.items():
        for mot in configuration["mots"]:
            if re.search(
                rf"\b{re.escape(mot)}s?\b",
                q
            ):
                correspondances.append(indicateur)
                break

    # Une question doit viser exactement un indicateur.
    if len(correspondances) != 1:
        return None

    return correspondances[0]


def obtenir_reponse_statistique(question: str):
    indicateur = detecter_indicateur(question)

    if indicateur is None:
        return None

    with engine.connect() as connexion:
        statistiques = connexion.execute(
            REQUETE_STATISTIQUES
        ).mappings().one()

    valeur = statistiques[indicateur]
    libelle = INDICATEURS[indicateur]["libelle"]

    return {
        "modele": "PostgreSQL",
        "reponse": (
            f"La base NOVATECH RH contient {valeur} {libelle}."
        ),
        "tokens_generes": 0,
        "duree_secondes": 0,
        "source": "rh",
    }
