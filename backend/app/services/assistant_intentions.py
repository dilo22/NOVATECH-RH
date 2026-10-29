import json
import unicodedata
import urllib.request
import urllib.error

MODELE = "qwen2.5:3b"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

INTENTIONS_AUTORISEES = {
    "compter_salaries_affectes",
    "compter_postes_ouverts",
}

VILLES_AUTORISEES = {
    "toulon",
    "brest",
    "paris",
    "lyon",
    "nantes",
    "bordeaux",
    "lille",
    "marseille",
}

PROMPT_SYSTEME = """
Tu es un classificateur de questions RH.

Retourne uniquement un objet JSON :
{
  "intention": "...",
  "ville": null
}

Intentions possibles :
- compter_salaries_affectes
- compter_postes_ouverts
- non_autorisee

Règles :
- compter_salaries_affectes : nombre de salariés
  ayant une affectation enregistrée dans une ville.
- compter_postes_ouverts : nombre de postes
  au statut Ouvert dans une ville.
- Toute autre demande : non_autorisee.
- Une ville doit être explicitement mentionnée.
- Si aucune ville n'est mentionnée : non_autorisee.
- Ne génère jamais de SQL.
"""


def normaliser_valeur(valeur):
    if not isinstance(valeur, str):
        return None

    valeur = unicodedata.normalize("NFKD", valeur.lower())

    return "".join(
        caractere
        for caractere in valeur
        if not unicodedata.combining(caractere)
    ).strip()


def classifier_question(question: str) -> dict:
    resultat_refus = {
        "intention": "non_autorisee",
        "ville": None,
    }

    if not isinstance(question, str) or not question.strip():
        return resultat_refus.copy()

    payload = {
        "model": MODELE,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0,
            "num_predict": 120,
        },
        "messages": [
            {"role": "system", "content": PROMPT_SYSTEME},
            {"role": "user", "content": question},
        ],
    }

    requete = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            requete, timeout=120
        ) as reponse:
            resultat = json.load(reponse)

        contenu = resultat["message"]["content"]
        classification = json.loads(contenu)

    except (
        urllib.error.URLError,
        TimeoutError,
        ValueError,
        KeyError,
        TypeError,
    ):
        return resultat_refus.copy()

    if not isinstance(classification, dict):
        return resultat_refus.copy()

    intention = classification.get("intention")
    ville = normaliser_valeur(classification.get("ville"))

    if intention not in INTENTIONS_AUTORISEES:
        return resultat_refus.copy()

    if ville not in VILLES_AUTORISEES:
        return resultat_refus.copy()

    # La ville doit aussi apparaître dans la question d'origine.
    import re

    question_normalisee = normaliser_valeur(question)

    if not re.search(
        rf"\b{re.escape(ville)}\b",
        question_normalisee
    ):
        return resultat_refus.copy()

    return {
        "intention": intention,
        "ville": ville,
    }