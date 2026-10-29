import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen2.5:3b"


def poser_question(question: str) -> dict:
    """
    Interroge le modèle Ollama local.
    Aucun accès à la base RH à cette étape.
    """

    question = question.strip()

    if not question:
        raise ValueError("La question ne peut pas être vide.")

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Tu es l'assistant IA de NOVATECH RH. "
                    "Réponds uniquement en français, clairement et brièvement. "
                    "Tu n'as pas encore accès aux données de l'entreprise. "
                    "N'invente jamais de statistiques ou d'informations RH."
                ),
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": 200,
        },
    }

    requete = Request(
        OLLAMA_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    try:
        with urlopen(requete, timeout=120) as response:
            resultat = json.load(response)

    except (HTTPError, URLError, TimeoutError) as erreur:
        raise RuntimeError(
            f"Impossible de communiquer avec Ollama : {erreur}"
        ) from erreur

    return {
        "modele": OLLAMA_MODEL,
        "reponse": resultat["message"]["content"],
        "tokens_generes": resultat.get("eval_count", 0),
        "duree_secondes": round(
            resultat.get("total_duration", 0) / 1_000_000_000, 2
        ),
    }