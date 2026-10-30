"""Chargement partagé, sans journalisation du contenu individuel."""
import json
from http.client import HTTPException
from urllib.request import urlopen
from urllib.parse import quote
from urllib.error import HTTPError, URLError
from PySide6.QtCore import QThread, Signal


class FicheWorker(QThread):
    resultat = Signal(dict)
    erreur = Signal(str)

    def __init__(self, matricule, parent=None, detail=True):
        super().__init__(parent)
        self.matricule = matricule
        self.detail = detail

    def run(self):
        url = 'http://127.0.0.1:8000/api/fiches/' + quote(self.matricule, safe='')
        if self.detail:
            url += '/detail'
        try:
            with self.ouvrir(url) as reponse:
                fiche = json.load(reponse)
            if not isinstance(fiche, dict) or not isinstance(fiche.get('salarie'), dict):
                raise ValueError()
            if self.detail and fiche['salarie'].get('matricule') != self.matricule:
                raise ValueError()
            if self.detail:
                for cle in ('contrats','affectations','affectations_actuelles','competences',
                            'formations','absences','evaluations','remunerations'):
                    if not isinstance(fiche.get(cle), list) or not all(isinstance(l,dict) for l in fiche[cle]):
                        raise ValueError()
            if not self.isInterruptionRequested():
                self.resultat.emit(fiche)
        except HTTPError as erreur:
            self.erreur.emit('Salarié introuvable.' if erreur.code == 404 else f'Erreur HTTP : {erreur.code}')
        except (URLError, OSError, HTTPException):
            self.erreur.emit('Connexion impossible ou délai dépassé.')
        except (ValueError, KeyError, TypeError):
            self.erreur.emit('Fiche reçue invalide ou matricule différent.')

    def ouvrir(self, url):
        return urlopen(url, timeout=15)
