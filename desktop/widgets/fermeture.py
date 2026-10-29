"""Fermeture différée des fenêtres qui possèdent des requêtes QThread.

Les appels réseau bloquants ne sont pas annulables immédiatement. La fenêtre
reste vivante et sa boucle Qt continue jusqu'à la fin effective des workers.
"""
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QMainWindow


class FermetureAvecWorkers:
    def fermeture_en_cours(self):
        widget = self
        while widget is not None:
            if getattr(widget, "_fermeture_demandee", False):
                return True
            widget = widget.parentWidget()
        return False

    def _workers_actifs(self):
        # Tous les workers ont un parent Qt et restent référencés jusqu'à
        # finished. Inclure les pages, même celles qui ne sont pas visibles.
        return [worker for worker in self.findChildren(QThread)
                if worker.isRunning()]

    def _afficher_attente_fermeture(self):
        message = (
            "Fermeture en cours — attente de la fin des requêtes réseau. "
            "La fenêtre se fermera automatiquement."
        )
        if isinstance(self, QMainWindow):
            self.centralWidget().setEnabled(False)
            self.statusBar().showMessage(message)
        else:
            self.setEnabled(False)
            self.statut.setText(message)

    def closeEvent(self, event):
        actifs = self._workers_actifs()
        if actifs:
            event.ignore()
            self._fermeture_demandee = True
            self._afficher_attente_fermeture()
            for worker in actifs:
                # Coopératif : n'interrompt pas une lecture réseau en cours.
                worker.requestInterruption()
            if not hasattr(self, "_timer_fermeture"):
                self._timer_fermeture = QTimer(self)
                self._timer_fermeture.setInterval(50)
                self._timer_fermeture.timeout.connect(self._verifier_fermeture)
            self._timer_fermeture.start()
            return
        if hasattr(self, "_timer_fermeture"):
            self._timer_fermeture.stop()
        super().closeEvent(event)

    def _verifier_fermeture(self):
        if self._workers_actifs():
            self._afficher_attente_fermeture()
        else:
            self._timer_fermeture.stop()
            self.close()
