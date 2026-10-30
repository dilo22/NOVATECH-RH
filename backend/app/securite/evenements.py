"""Journal technique strict : aucune charge libre ni donnee RH acceptee.

Les fonctions recoivent une transaction technique deja ouverte. Le journal
fait partie de cette transaction ; une indisponibilite n'est jamais masquee.
"""
from collections.abc import Mapping

from sqlalchemy import insert
from sqlalchemy.exc import SQLAlchemyError

from backend.app.securite.commun import ErreurSecurite, exiger_transaction, maintenant
from backend.app.securite.modeles import evenements


_ACTIONS = frozenset({
    "compte.initialise", "session.creee", "session.revoquee",
    "sessions.revoquees", "connexion.echec", "connexion.reussie",
    "connexion.limitee",
})
_MOTIFS = frozenset({"identifiants_invalides", "compte_inactif", "limite_atteinte"})


def _identifiant_technique(valeur):
    if valeur is not None and (type(valeur) is not int or valeur < 1):
        raise ErreurSecurite("journal_identifiant_invalide")
    return valeur


def _changements_autorises(action, changements):
    if changements is None:
        changements = {}
    if not isinstance(changements, Mapping):
        raise ErreurSecurite("journal_changements_invalides")
    champs = {
        "compte.initialise": {"profil", "changement_requis"},
        "sessions.revoquees": {"nombre"},
        "connexion.echec": {"motif"},
    }.get(action, set())
    if not set(changements).issubset(champs):
        raise ErreurSecurite("journal_champs_interdits")
    resultat = dict(changements)
    if "profil" in resultat and resultat["profil"] != "administrateur":
        raise ErreurSecurite("journal_valeur_invalide")
    if "changement_requis" in resultat and type(resultat["changement_requis"]) is not bool:
        raise ErreurSecurite("journal_valeur_invalide")
    if "nombre" in resultat and (type(resultat["nombre"]) is not int or not 0 <= resultat["nombre"] <= 2**31 - 1):
        raise ErreurSecurite("journal_valeur_invalide")
    if "motif" in resultat and (not isinstance(resultat["motif"], str) or resultat["motif"] not in _MOTIFS):
        raise ErreurSecurite("journal_valeur_invalide")
    return resultat


def journaliser_evenement(connexion, action, *, auteur_id=None, cible_id=None, changements=None):
    """Insere un evenement atomique, sans texte libre ni identifiant humain."""
    exiger_transaction(connexion)
    if not isinstance(action, str) or action not in _ACTIONS:
        raise ErreurSecurite("journal_action_interdite")
    auteur_id = _identifiant_technique(auteur_id)
    cible_id = _identifiant_technique(cible_id)
    changements = _changements_autorises(action, changements)
    try:
        with connexion.begin_nested():
            connexion.execute(insert(evenements).values(
                auteur_id=auteur_id, cible_id=cible_id, action=action,
                date_evenement=maintenant(connexion), changements=changements,
            ))
    except SQLAlchemyError:
        # Ne pas reproduire la requete, ses parametres ou l'erreur serveur.
        raise ErreurSecurite("journal_indisponible") from None
