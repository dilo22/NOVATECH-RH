"""Compteurs internes de connexion ; politique explicite, aucune route active.

Le verrou PostgreSQL est transactionnel et couvre le compte toutes origines
confondues. L'appelant doit conserver la meme transaction entre verification
du compteur, verification du mot de passe et enregistrement du resultat.
"""
from dataclasses import dataclass
from hashlib import sha256
import ipaddress

from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import SQLAlchemyError

from backend.app.securite.commun import (
    ErreurSecurite, exiger_transaction, maintenant, normaliser_identifiant,
)
from backend.app.securite.modeles import tentatives


@dataclass(frozen=True)
class EtatTentative:
    echecs: int
    bloquee: bool


def cle_compte(identifiant):
    normalise = normaliser_identifiant(identifiant)
    return sha256(("novatech:compte:v1:" + normalise).encode("ascii")).hexdigest()


def cle_origine(adresse):
    """Empreinte d'origine preparee ; aucun quota d'origine n'est active."""
    try:
        normalisee = ipaddress.ip_address(adresse).compressed
    except (ValueError, TypeError):
        raise ErreurSecurite("origine_invalide") from None
    return sha256(("novatech:origine:v1:" + normalisee).encode("ascii")).hexdigest()


def _verrouiller(connexion, cle):
    if connexion.dialect.name == "postgresql":
        numero = int.from_bytes(bytes.fromhex(cle[:16]), "big", signed=True)
        connexion.execute(text("SELECT pg_catalog.pg_advisory_xact_lock(:numero)"), {"numero": numero})
    elif connexion.dialect.name != "sqlite":
        raise ErreurSecurite("dialecte_non_pris_en_charge")


def _etat(connexion, cle, politique):
    _verrouiller(connexion, cle)
    reference = maintenant(connexion)
    ligne = connexion.execute(select(tentatives).where(tentatives.c.cle == cle).with_for_update()).mappings().first()
    if ligne is None:
        return EtatTentative(0, False), reference, False
    debut = ligne["fenetre"]
    if debut.tzinfo is None:
        debut = debut.replace(tzinfo=reference.tzinfo)
    if debut > reference or ligne["echecs"] < 0:
        raise ErreurSecurite("compteur_incoherent")
    if reference >= debut + politique.fenetre_echecs:
        return EtatTentative(0, False), reference, True
    echecs = ligne["echecs"]
    return EtatTentative(echecs, echecs >= politique.max_echecs), debut, True


def verifier_tentative(connexion, identifiant, politique):
    """Verrouille jusqu'a fin de transaction ; aucun compteur n'est cree."""
    exiger_transaction(connexion)
    cle = cle_compte(identifiant)
    try:
        etat, _, _ = _etat(connexion, cle, politique)
        return etat
    except SQLAlchemyError:
        raise ErreurSecurite("tentatives_indisponibles") from None


def enregistrer_echec(connexion, identifiant, politique):
    exiger_transaction(connexion)
    cle = cle_compte(identifiant)
    try:
        with connexion.begin_nested():
            etat, debut, existe = _etat(connexion, cle, politique)
            if etat.bloquee:
                return etat
            nombre = etat.echecs + 1
            valeurs = {"echecs": nombre, "fenetre": debut}
            if existe:
                connexion.execute(update(tentatives).where(tentatives.c.cle == cle).values(**valeurs))
            else:
                connexion.execute(insert(tentatives).values(cle=cle, **valeurs))
            return EtatTentative(nombre, nombre >= politique.max_echecs)
    except SQLAlchemyError:
        raise ErreurSecurite("tentatives_indisponibles") from None


def reinitialiser_tentatives(connexion, identifiant):
    exiger_transaction(connexion)
    cle = cle_compte(identifiant)
    try:
        with connexion.begin_nested():
            _verrouiller(connexion, cle)
            connexion.execute(delete(tentatives).where(tentatives.c.cle == cle))
    except SQLAlchemyError:
        raise ErreurSecurite("tentatives_indisponibles") from None
