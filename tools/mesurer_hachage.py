"""Mesure scrypt sur la machine locale, sans afficher de secret ni d'empreinte.

Utilisation : .venv\\Scripts\\python.exe -B -m tools.mesurer_hachage
Ce programme ne crée aucun compte et n'accède à aucune base de données.
"""

import json
from statistics import median
from time import perf_counter

from backend.app.securite.mots_de_passe import (
    SCRYPT_DKLEN,
    SCRYPT_MAXMEM,
    SCRYPT_N,
    SCRYPT_P,
    SCRYPT_R,
    hacher_mot_de_passe,
    verifier_mot_de_passe,
)


def mesurer() -> dict:
    # Secret fictif de benchmark uniquement, sans lien avec un compte réel.
    secret_fictif = "Mesure-locale-fictive-2A!"
    hachages = []
    verifications = []
    for _ in range(3):
        debut = perf_counter()
        empreinte = hacher_mot_de_passe(secret_fictif)
        hachages.append(perf_counter() - debut)
        debut = perf_counter()
        if not verifier_mot_de_passe(secret_fictif, empreinte):
            raise RuntimeError("MESURE_VERIFICATION_ECHOUEE")
        verifications.append(perf_counter() - debut)
    return {
        "algorithme": "scrypt",
        "version_format": 1,
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "dklen": SCRYPT_DKLEN,
        "iterations": 3,
        "hachage_median_secondes": round(median(hachages), 4),
        "verification_mediane_secondes": round(median(verifications), 4),
        "memoire_theorique_par_calcul_mio": 128 * SCRYPT_N * SCRYPT_R // 1024**2,
        "limite_memoire_openssl_mio": SCRYPT_MAXMEM // 1024**2,
        "calculs_simultanes_maximum": 2,
    }


if __name__ == "__main__":
    print(json.dumps(mesurer(), indent=2, ensure_ascii=True))
