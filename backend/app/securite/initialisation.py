"""Initialisation explicite du premier compte ; aucun appel automatique."""
from sqlalchemy import func, select, text

from backend.app.securite.commun import ErreurSecurite, exiger_transaction, normaliser_identifiant
from backend.app.securite.modeles import utilisateurs
from backend.app.securite.mots_de_passe import hacher_mot_de_passe


def creer_premier_administrateur(connexion, identifiant, mot_de_passe, *, longueur_minimale):
    """Retourne l'ID uniquement après écriture de l'événement dans le même savepoint.

    Le propriétaire de la transaction doit encore réussir son commit avant toute
    publication. Cette fonction ne réinitialise ni ne remplace aucun compte.
    """
    exiger_transaction(connexion)
    identifiant = normaliser_identifiant(identifiant)
    with connexion.begin_nested():
        if connexion.dialect.name == 'postgresql':
            connexion.execute(text('SELECT pg_advisory_xact_lock(782001,1)'))
        if connexion.execute(select(func.count()).select_from(utilisateurs)).scalar_one()!=0:
            raise ErreurSecurite('INITIALISATION_DEJA_EFFECTUEE')
        empreinte = hacher_mot_de_passe(mot_de_passe,min_longueur=longueur_minimale)
        uid = connexion.execute(utilisateurs.insert().values(identifiant=identifiant,
            mot_de_passe=empreinte,profil='administrateur',actif=True,
            changement_requis=True).returning(utilisateurs.c.id)).scalar_one()
        from backend.app.securite.evenements import journaliser_evenement
        journaliser_evenement(connexion,'compte.initialise',auteur_id=uid,cible_id=uid,
            changements={'profil':'administrateur','changement_requis':True})
        return uid
