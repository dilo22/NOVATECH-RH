"""Sessions opaques internes, sans branchement aux endpoints existants.

Le jeton aleatoire n'est retourne qu'a sa creation. Seule son empreinte est
stockee ; chaque validation relit l'etat courant du compte et ses permissions.
"""
import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import re
import secrets

from sqlalchemy import insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from backend.app.securite.commun import ErreurSecurite, exiger_transaction, maintenant
from backend.app.securite.evenements import journaliser_evenement
from backend.app.securite.modeles import profil_permissions, sessions, utilisateurs


@dataclass(frozen=True)
class SessionCreee:
    jeton: str = field(repr=False)
    expiration: datetime


@dataclass(frozen=True)
class IdentiteSession:
    utilisateur_id: int
    profil: str
    permissions: frozenset[str]
    changement_requis: bool


def empreinte_jeton(jeton):
    if not isinstance(jeton, str) or re.fullmatch(r"[A-Za-z0-9_-]{43}", jeton) is None:
        raise ErreurSecurite("session_invalide")
    brut = base64.urlsafe_b64decode(jeton + "=")
    if len(brut) != 32 or base64.urlsafe_b64encode(brut).decode("ascii").rstrip("=") != jeton:
        raise ErreurSecurite("session_invalide")
    return sha256(jeton.encode("ascii")).hexdigest()


def _utilisateur(connexion, utilisateur_id):
    if type(utilisateur_id) is not int or utilisateur_id < 1:
        raise ErreurSecurite("compte_invalide")
    ligne = connexion.execute(select(
        utilisateurs.c.id, utilisateurs.c.actif, utilisateurs.c.profil,
        utilisateurs.c.changement_requis,
    ).where(utilisateurs.c.id == utilisateur_id).with_for_update()).mappings().first()
    if ligne is None:
        raise ErreurSecurite("session_invalide")
    return ligne


def _horodate(valeur):
    return valeur if valeur.tzinfo is not None else valeur.replace(tzinfo=timezone.utc)


def creer_session(connexion, utilisateur_id, politique):
    exiger_transaction(connexion)
    try:
        with connexion.begin_nested():
            compte = _utilisateur(connexion, utilisateur_id)
            if not compte["actif"]:
                raise ErreurSecurite("session_invalide")
            reference = maintenant(connexion)
            expiration = reference + politique.duree_maximale
            jeton = secrets.token_urlsafe(32)
            connexion.execute(insert(sessions).values(
                empreinte=empreinte_jeton(jeton), utilisateur_id=utilisateur_id,
                cree_le=reference, expire_le=expiration, dernier_acces=reference, revoquee=False,
            ))
            journaliser_evenement(connexion, "session.creee", auteur_id=utilisateur_id, cible_id=utilisateur_id)
            return SessionCreee(jeton, expiration)
    except SQLAlchemyError:
        raise ErreurSecurite("sessions_indisponibles") from None


def _session_et_compte(connexion, empreinte):
    # Lecture d'identite avant verrouillage, puis ordre de verrous identique aux
    # creations/revocations globales : utilisateur, ensuite session.
    utilisateur_id = connexion.scalar(select(sessions.c.utilisateur_id).where(sessions.c.empreinte == empreinte))
    if utilisateur_id is None:
        raise ErreurSecurite("session_invalide")
    compte = _utilisateur(connexion, utilisateur_id)
    ligne = connexion.execute(select(sessions).where(
        sessions.c.empreinte == empreinte, sessions.c.utilisateur_id == utilisateur_id,
    ).with_for_update()).mappings().first()
    if ligne is None:
        raise ErreurSecurite("session_invalide")
    return ligne, compte


def valider_session(connexion, jeton, politique, actualiser=True):
    exiger_transaction(connexion)
    empreinte = empreinte_jeton(jeton)
    if type(actualiser) is not bool:
        raise ErreurSecurite("session_option_invalide")
    try:
        with connexion.begin_nested():
            ligne, compte = _session_et_compte(connexion, empreinte)
            reference = maintenant(connexion)
            creation, dernier, expiration = (_horodate(ligne[k]) for k in ("cree_le", "dernier_acces", "expire_le"))
            if (not compte["actif"] or ligne["revoquee"] or creation > reference
                    or dernier < creation or dernier > reference or expiration <= creation
                    or reference >= min(expiration, creation + politique.duree_maximale)
                    or reference >= dernier + politique.inactivite):
                raise ErreurSecurite("session_invalide")
            droits = frozenset(connexion.scalars(select(profil_permissions.c.permission).where(
                profil_permissions.c.profil == compte["profil"],
            )))
            if actualiser:
                connexion.execute(update(sessions).where(sessions.c.empreinte == empreinte).values(dernier_acces=reference))
            return IdentiteSession(compte["id"], compte["profil"], droits, compte["changement_requis"])
    except SQLAlchemyError:
        raise ErreurSecurite("sessions_indisponibles") from None


def revoquer_session(connexion, jeton):
    exiger_transaction(connexion)
    empreinte = empreinte_jeton(jeton)
    try:
        with connexion.begin_nested():
            if connexion.scalar(select(sessions.c.utilisateur_id).where(sessions.c.empreinte == empreinte)) is None:
                return False
            ligne, compte = _session_et_compte(connexion, empreinte)
            if ligne["revoquee"]:
                return False
            connexion.execute(update(sessions).where(sessions.c.empreinte == empreinte).values(revoquee=True))
            journaliser_evenement(connexion, "session.revoquee", auteur_id=compte["id"], cible_id=compte["id"])
            return True
    except SQLAlchemyError:
        raise ErreurSecurite("sessions_indisponibles") from None


def revoquer_sessions_utilisateur(connexion, utilisateur_id, auteur_id):
    exiger_transaction(connexion)
    try:
        with connexion.begin_nested():
            _utilisateur(connexion, utilisateur_id)
            resultat = connexion.execute(update(sessions).where(
                sessions.c.utilisateur_id == utilisateur_id, sessions.c.revoquee.is_(False),
            ).values(revoquee=True))
            nombre = resultat.rowcount
            journaliser_evenement(connexion, "sessions.revoquees", auteur_id=auteur_id,
                                 cible_id=utilisateur_id, changements={"nombre": nombre})
            return nombre
    except SQLAlchemyError:
        raise ErreurSecurite("sessions_indisponibles") from None
