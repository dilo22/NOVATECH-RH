"""Politique explicite et horloge de base pour les services internes."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re

from sqlalchemy import text


class ErreurSecurite(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class PolitiqueSecurite:
    # Aucun défaut : les paramètres provisoires ne sont pas activés implicitement.
    inactivite: timedelta
    duree_maximale: timedelta
    max_echecs: int
    fenetre_echecs: timedelta

    def __post_init__(self):
        if (not all(isinstance(v,timedelta) and v.total_seconds()>0
                    for v in (self.inactivite,self.duree_maximale,self.fenetre_echecs))
                or self.inactivite>self.duree_maximale
                or type(self.max_echecs) is not int or not 1<=self.max_echecs<=100):
            raise ErreurSecurite('POLITIQUE_INVALIDE')


def exiger_transaction(connexion):
    if not connexion.in_transaction():
        raise ErreurSecurite('TRANSACTION_REQUISE')


def date_utc(valeur):
    # SQLite ne préserve pas les fuseaux : les fixtures stockent explicitement UTC.
    if isinstance(valeur,str):
        valeur = datetime.fromisoformat(valeur)
    if not isinstance(valeur,datetime):
        raise ErreurSecurite('HORLOGE_INVALIDE')
    return valeur.replace(tzinfo=timezone.utc) if valeur.tzinfo is None else valeur.astimezone(timezone.utc)


def maintenant(connexion):
    exiger_transaction(connexion)
    return date_utc(connexion.execute(text('SELECT clock_timestamp()')).scalar_one())


def normaliser_identifiant(valeur):
    if not isinstance(valeur,str) or not valeur.isascii():
        raise ErreurSecurite('IDENTIFIANT_INVALIDE')
    normalise = valeur.strip().lower()
    if re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,63}',normalise) is None:
        raise ErreurSecurite('IDENTIFIANT_INVALIDE')
    return normalise
