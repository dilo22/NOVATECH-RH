"""Écarter les URL nominatives des journaux d'accès Uvicorn standards."""
import logging


class FiltreAccesRH(logging.Filter):
    def filter(self, record):
        # Uvicorn transmet (client, méthode, chemin complet, version, statut).
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            chemin = str(record.args[2]).split('?', 1)[0]
            if chemin.startswith(('/api/salaries', '/api/fiches/', '/api/explorateur/')):
                return False
        return True


def proteger_journal_acces():
    journal = logging.getLogger('uvicorn.access')
    if not any(isinstance(f, FiltreAccesRH) for f in journal.filters):
        journal.addFilter(FiltreAccesRH())
