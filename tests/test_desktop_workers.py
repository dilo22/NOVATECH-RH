"""Vrais widgets et QThread, réseau simulé ; aucune donnée RH réelle.

Exécution : python -B -m unittest discover -s tests -p test_desktop_workers.py -v
"""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from contextlib import ExitStack
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import requests
from PySide6.QtCore import QCoreApplication, QEvent, QThread, QTimer, Qt, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox
from shiboken6 import isValid

from desktop.main import FenetrePrincipale
from desktop.ui.assistant import AssistantIA, AssistantWorker
from desktop.ui.dashboard import Dashboard
from desktop.ui.organisation import Organisation
from desktop.ui.formations import Formations


class ReseauSimule:
    def __init__(self, lent=False, erreur=False):
        self.liberer = threading.Event()
        if not lent:
            self.liberer.set()
        self.erreur = erreur
        self.appels = []

    def attendre(self, url):
        self.appels.append(str(url))
        if not self.liberer.wait(5):
            raise TimeoutError("Délai du réseau simulé")
        if self.erreur:
            raise TimeoutError("Erreur réseau simulée")

    def ouvrir(self, url, timeout):
        self.attendre(url)
        if "/fiches/" in url:
            donnees = {"salarie": {"matricule": "TEST", "prenom": "Test", "nom": "Local"},
                       "affectations": [], "competences": [], "formations": []}
        elif url.endswith("/formations/statistiques"):
            donnees = {"generales": {"total_formations": 0, "salaries_distincts": 0,
                                     "types_formations": 0, "cout_total_eur": 0},
                       "resultats": [], "organismes": []}
        elif url.endswith("/statistiques"):
            donnees = dict.fromkeys(("salaries", "sites", "departements",
                                    "formations_suivies", "competences_attribuees", "anomalies"), 0)
        else:
            donnees = []
        return io.BytesIO(json.dumps(donnees).encode())

    def poster(self, url, **kwargs):
        try:
            self.attendre(url)
        except TimeoutError as erreur:
            raise requests.Timeout(str(erreur)) from erreur
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"reponse": "Réponse locale simulée", "modele": "Test"}).encode()
        return response

    def installer(self, stack):
        for module in ("desktop.main", "desktop.ui.dashboard", "desktop.ui.organisation", "desktop.ui.formations"):
            stack.enter_context(patch(module + ".urlopen", side_effect=self.ouvrir))
        stack.enter_context(patch("desktop.ui.assistant.requests.post", side_effect=self.poster))


def attendre_qt(condition, delai=5):
    limite = time.monotonic() + delai
    while not condition():
        if time.monotonic() > limite:
            raise AssertionError("La condition Qt n'a pas été atteinte")
        QApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        time.sleep(0.002)
    QApplication.processEvents()


def scenario_fermeture_application():
    """Sous-processus : vraie boucle QApplication et destruction finale."""
    app = QApplication([])
    messages = []
    qInstallMessageHandler(lambda kind, context, message: messages.append(message))
    reseau = ReseauSimule(lent=True)
    with ExitStack() as stack:
        reseau.installer(stack)
        fenetre = FenetrePrincipale()
        fenetre.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        fenetre.show()
        fenetre.rechercher()
        fenetre.page_assistant.saisie.setText("Question de test")
        fenetre.page_assistant.envoyer_question()
        attendre_qt(lambda: len(reseau.appels) == 5)
        workers = fenetre.findChildren(QThread)
        assert len(workers) == 5 and all(w.isRunning() for w in workers)
        termines = []
        for worker in workers:
            worker.finished.connect(lambda: termines.append(True))
        assert not fenetre.close()
        assert fenetre.isVisible()
        assert "Fermeture" in fenetre.statusBar().currentMessage()
        # Une deuxième fermeture ne doit pas contourner l'attente.
        assert not fenetre.close()
        battements = []
        timer = QTimer()
        timer.timeout.connect(lambda: battements.append(True))
        timer.start(10)
        QTimer.singleShot(150, reseau.liberer.set)
        garde = QTimer()
        garde.setSingleShot(True)
        garde.timeout.connect(app.quit)
        garde.start(5000)
        app.exec()
        assert len(termines) == 5, "L'application a quitté avant la fin des threads"
        assert len(battements) >= 3, "La boucle graphique était bloquée"
        assert not isValid(fenetre), "La fenêtre n'a pas été détruite"
        assert not any("QThread: Destroyed" in m for m in messages), messages
        print("FERMETURE_VERIFIEE_5_WORKERS")


class DesktopWorkersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def test_http_400_422_500_503_et_absence_response(self):
        for code in (400, 422, 500, 503, None):
            with self.subTest(code=code):
                response = requests.Response() if code else None
                if response is not None:
                    response.status_code = code
                messages = []
                worker = AssistantWorker("test")
                worker.erreur.connect(messages.append)
                with patch("desktop.ui.assistant.requests.post", side_effect=requests.HTTPError(response=response)):
                    worker.run()
                self.assertEqual(messages, [f"Erreur HTTP : {code if code else 'inconnue'}"])

    def test_http_statuts_affiches_dans_la_page(self):
        page = AssistantIA()
        try:
            for code in (400, 422, 500, 503):
                with self.subTest(code=code):
                    response = requests.Response()
                    response.status_code = code
                    response.url = "http://test.local/assistant"
                    with patch("desktop.ui.assistant.requests.post", return_value=response):
                        page.saisie.setText("Test HTTP")
                        page.envoyer_question()
                        attendre_qt(lambda: page.worker is None)
                    self.assertIn(f"Erreur HTTP : {code}",
                                  [label.text() for label in page.findChildren(QLabel)])
        finally:
            page.close()
            page.deleteLater()

    def test_navigation_actualisations_recherches_et_reponses(self):
        with ExitStack() as stack:
            reseau = ReseauSimule()
            reseau.installer(stack)
            fenetre = FenetrePrincipale()
            try:
                fenetre.show()
                for _ in range(3):
                    attendre_qt(lambda: not any(w.isRunning() for w in fenetre.findChildren(QThread)))
                    attendre_qt(lambda: all(p.worker is None for p in (
                        fenetre, fenetre.dashboard, fenetre.page_organisation,
                        fenetre.page_formations, fenetre.page_assistant)))
                    for cle in fenetre.page_ids:
                        fenetre.changer_page(cle)
                        self.assertEqual(fenetre.pages.currentIndex(), fenetre.page_ids[cle])
                    fenetre.rechercher()
                    fenetre.dashboard.charger_statistiques()
                    fenetre.page_organisation.charger_donnees()
                    fenetre.page_formations.charger_donnees()
                    fenetre.page_assistant.saisie.setText("Test")
                    fenetre.page_assistant.envoyer_question()
                    # Aucun double démarrage, même avant livraison de finished.
                    courant = fenetre.page_organisation.worker
                    fenetre.page_organisation.charger_donnees()
                    self.assertIs(fenetre.page_organisation.worker, courant)
                attendre_qt(lambda: all(p.worker is None for p in (
                    fenetre, fenetre.dashboard, fenetre.page_organisation,
                    fenetre.page_formations, fenetre.page_assistant)))
                self.assertIn("Test Local", fenetre.identite.text())
                self.assertTrue(fenetre.bouton_rechercher.isEnabled())
                self.assertTrue(fenetre.page_assistant.bouton_envoyer.isEnabled())
                self.assertTrue(fenetre.page_organisation.actualiser.isEnabled())
            finally:
                reseau.liberer.set()
                fenetre.close()
                attendre_qt(lambda: not fenetre.isVisible())
                fenetre.deleteLater()

    def test_fermeture_pages_autonomes_requete_lente_et_erreurs_tardives(self):
        for classe in (Dashboard, Organisation, Formations, AssistantIA):
            for erreur in (False, True):
                with self.subTest(page=classe.__name__, erreur=erreur), ExitStack() as stack:
                    reseau = ReseauSimule(lent=True, erreur=erreur)
                    reseau.installer(stack)
                    avertir = stack.enter_context(patch.object(QMessageBox, "warning"))
                    page = classe()
                    page.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                    page.show()
                    if isinstance(page, Dashboard):
                        page.afficher_premiere_fois()
                    if isinstance(page, AssistantIA):
                        page.saisie.setText("Test")
                        page.envoyer_question()
                    try:
                        attendre_qt(lambda: len(reseau.appels) == 1)
                        worker = page.worker
                        self.assertTrue(worker.isRunning())
                        self.assertFalse(page.close())
                        self.assertTrue(page.isVisible())
                        self.assertIs(page.worker, worker)
                        self.assertTrue(worker.isInterruptionRequested())
                        statut = page.statut.text()
                        page.afficher_erreur("Erreur tardive")
                        self.assertEqual(page.statut.text(), statut)
                        avertir.assert_not_called()
                    finally:
                        reseau.liberer.set()
                        attendre_qt(lambda: not isValid(page))
                    self.assertFalse(isValid(worker))
                    # Les pages à plusieurs endpoints ne poursuivent pas leur lot.
                    self.assertEqual(len(reseau.appels), 1)

    def test_fermeture_application_avec_cinq_threads_actifs(self):
        resultat = subprocess.run(
            [sys.executable, "-B", "-c",
             "import sys; sys.path.insert(0, 'tests'); "
             "from test_desktop_workers import scenario_fermeture_application; "
             "scenario_fermeture_application()"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True,
            text=True, timeout=15,
        )
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
        self.assertIn("FERMETURE_VERIFIEE_5_WORKERS", resultat.stdout)


if __name__ == "__main__":
    unittest.main()
