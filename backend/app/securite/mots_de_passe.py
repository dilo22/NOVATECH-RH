"""Hachage local, sans dépendance externe et sans journalisation des secrets.

Le format enregistré porte la version et tous les paramètres cryptographiques.
Les paramètres acceptés restent une liste fermée : une empreinte corrompue ne
peut pas demander un calcul arbitrairement coûteux. La politique de longueur est
provisoire pour la sous-phase 2A ; ce module n'active aucune route HTTP.
"""

import base64
import binascii
import hashlib
import hmac
import re
import secrets
from threading import BoundedSemaphore


SCRYPT_N = 2**17
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 256 * 1024 * 1024
TAILLE_SEL = 16
LONGUEUR_MINIMALE_PROVISOIRE = 12
LONGUEUR_MAXIMALE = 1024
TAILLE_UTF8_MAXIMALE = 4096

# Deux calculs consomment environ 256 Mio, hors surcoût OpenSSL/Python.
_CALCULS = BoundedSemaphore(2)
_PARAMETRES = (str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), str(SCRYPT_DKLEN))
_BASE64URL = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)


class ErreurMotDePasse(ValueError):
    """Erreur à message constant, ne contenant jamais le mot de passe."""


def _encoder_secret(mot_de_passe: str) -> bytes:
    if not isinstance(mot_de_passe, str):
        raise ErreurMotDePasse("MOT_DE_PASSE_TYPE_INVALIDE")
    if len(mot_de_passe) > LONGUEUR_MAXIMALE:
        raise ErreurMotDePasse("MOT_DE_PASSE_TROP_LONG")
    try:
        secret = mot_de_passe.encode("utf-8")
    except UnicodeError:
        raise ErreurMotDePasse("MOT_DE_PASSE_ENCODAGE_INVALIDE") from None
    if len(secret) > TAILLE_UTF8_MAXIMALE:
        raise ErreurMotDePasse("MOT_DE_PASSE_TROP_LONG")
    return secret


def _base64url(valeur: bytes) -> str:
    return base64.urlsafe_b64encode(valeur).decode("ascii").rstrip("=")


def _decoder_base64url(valeur: str, taille: int) -> bytes:
    # La longueur et la représentation canonique interdisent les variantes
    # ambiguës, le remplissage arbitraire et les charges surdimensionnées.
    longueur = (taille * 8 + 5) // 6
    if len(valeur) != longueur or _BASE64URL.fullmatch(valeur) is None:
        raise ValueError("EMPREINTE_INVALIDE")
    contenu = base64.b64decode(
        valeur + "=" * (-len(valeur) % 4), altchars=b"-_", validate=True
    )
    if len(contenu) != taille or _base64url(contenu) != valeur:
        raise ValueError("EMPREINTE_INVALIDE")
    return contenu


def _calculer(secret: bytes, sel: bytes) -> bytes:
    try:
        with _CALCULS:
            return hashlib.scrypt(
                secret,
                salt=sel,
                n=SCRYPT_N,
                r=SCRYPT_R,
                p=SCRYPT_P,
                dklen=SCRYPT_DKLEN,
                maxmem=SCRYPT_MAXMEM,
            )
    except (ValueError, MemoryError, OverflowError):
        raise ErreurMotDePasse("HACHAGE_INDISPONIBLE") from None


def hacher_mot_de_passe(
    mot_de_passe: str, min_longueur: int = LONGUEUR_MINIMALE_PROVISOIRE
) -> str:
    """Crée une empreinte scrypt versionnée avec un nouveau sel de 128 bits.

    Aucun mot de passe n'est normalisé : espaces, casse et accents font partie
    du secret. Une politique plus exigeante peut augmenter ``min_longueur``.
    """
    if (
        not isinstance(min_longueur, int)
        or isinstance(min_longueur, bool)
        or not LONGUEUR_MINIMALE_PROVISOIRE <= min_longueur <= LONGUEUR_MAXIMALE
    ):
        raise ErreurMotDePasse("POLITIQUE_MOT_DE_PASSE_INVALIDE")
    secret = _encoder_secret(mot_de_passe)
    if len(mot_de_passe) < min_longueur:
        raise ErreurMotDePasse("MOT_DE_PASSE_TROP_COURT")
    sel = secrets.token_bytes(TAILLE_SEL)
    derive = _calculer(secret, sel)
    return "$".join(("scrypt", "v1", *_PARAMETRES, _base64url(sel), _base64url(derive)))


def verifier_mot_de_passe(mot_de_passe: str, empreinte: str) -> bool:
    """Refuse toute empreinte malformée ou de paramètres inconnus.

    La comparaison est constante pour deux dérivés de même longueur. La
    limitation des tentatives et le masquage des comptes inexistants relèvent
    du service d'authentification ; cette fonction ne révèle aucune exception
    contenant les secrets et n'enregistre rien.
    """
    if not isinstance(empreinte, str) or len(empreinte) > 128:
        return False
    parties = empreinte.split("$")
    if len(parties) != 8 or parties[:2] != ["scrypt", "v1"]:
        return False
    if tuple(parties[2:6]) != _PARAMETRES:
        return False
    try:
        sel = _decoder_base64url(parties[6], TAILLE_SEL)
        attendu = _decoder_base64url(parties[7], SCRYPT_DKLEN)
        obtenu = _calculer(_encoder_secret(mot_de_passe), sel)
    except (ErreurMotDePasse, ValueError, binascii.Error):
        return False
    return hmac.compare_digest(obtenu, attendu)
