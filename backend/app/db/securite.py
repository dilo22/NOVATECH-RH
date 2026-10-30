"""Moteur technique explicite, distinct du moteur RH. Aucun moteur créé à l'import."""
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.configuration import charger_url_backend
from backend.app.securite.commun import ErreurSecurite

ROOT = Path(__file__).resolve().parents[3]


def creer_moteur_technique():
    url = charger_url_backend(ROOT/'.env.backend')
    if (url.username!='novatech_runtime' or url.database!='novatech' or url.port!=5432
            or url.host not in ('localhost','127.0.0.1','::1')):
        raise ErreurSecurite('CONFIGURATION_TECHNIQUE_REFUSEE')
    return create_engine(url,echo=False,hide_parameters=True,pool_pre_ping=True,
        pool_size=3,max_overflow=2,pool_timeout=5,
        connect_args={'connect_timeout':5,
            'options':'-c default_transaction_read_only=off -c search_path=pg_catalog -c lock_timeout=5000 -c statement_timeout=15000'})


@contextmanager
def transaction_technique(moteur):
    """Commit uniquement à la sortie normale ; erreurs SQL expurgées."""
    try:
        with moteur.begin() as connexion:
            yield connexion
    except SQLAlchemyError:
        raise ErreurSecurite('TRANSACTION_TECHNIQUE_ECHOUEE') from None
