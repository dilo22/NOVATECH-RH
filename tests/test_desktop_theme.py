"""Vérifications UI du thème, des dimensions et des signaux conservés."""
import os
from pathlib import Path
import unittest
from contextlib import ExitStack

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QAbstractItemView, QTabWidget

from test_desktop_workers import ReseauSimule, attendre_qt
from desktop.main import FenetrePrincipale
from desktop.styles.theme import set_chargement


class DesktopThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        for nom in ("segoeui.ttf", "segoeuib.ttf"):
            chemin = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / nom
            if chemin.exists():
                QFontDatabase.addApplicationFont(str(chemin))

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        ReseauSimule().installer(self.stack)
        self.fenetre = FenetrePrincipale()
        self.fenetre.show()
        attendre_qt(lambda: all(p.worker is None for p in (
            self.fenetre.dashboard, self.fenetre.page_organisation,
            self.fenetre.page_formations)))

    def tearDown(self):
        self.fenetre.close()
        self.fenetre.deleteLater()
        self.app.processEvents()

    def test_boutons_et_chargement_reversible(self):
        for bouton in (self.fenetre.bouton_rechercher,
                       self.fenetre.dashboard.bouton_actualiser,
                       self.fenetre.page_organisation.actualiser,
                       self.fenetre.page_formations.bouton_actualiser,
                       self.fenetre.page_assistant.bouton_nouveau,
                       self.fenetre.page_assistant.bouton_envoyer):
            with self.subTest(bouton=bouton.text()):
                texte = bouton.text()
                self.assertGreaterEqual(bouton.minimumHeight(), 42)
                self.assertFalse(bouton.icon().isNull())
                self.assertEqual(bouton.cursor().shape(), Qt.CursorShape.PointingHandCursor)
                set_chargement(bouton, True)
                self.assertFalse(bouton.isEnabled())
                self.assertIn("Chargement", bouton.text())
                set_chargement(bouton, False)
                self.assertTrue(bouton.isEnabled())
                self.assertEqual(bouton.text(), texte)

    def test_navigation_onglets_et_dimensions(self):
        fenetre = self.fenetre
        self.assertEqual(len(fenetre.dashboard.cartes), 6)
        for largeur, hauteur in ((960, 620), (1280, 800), (1600, 900)):
            fenetre.resize(largeur, hauteur)
            for cle in fenetre.page_ids:
                with self.subTest(taille=(largeur, hauteur), page=cle):
                    fenetre.changer_page(cle)
                    self.app.processEvents()
                    self.assertEqual((fenetre.width(), fenetre.height()), (largeur, hauteur))
                    self.assertEqual(fenetre.pages.currentIndex(), fenetre.page_ids[cle])
                    page = fenetre.pages.currentWidget()
                    self.assertGreater(page.width(), 600)
                    for onglets in page.findChildren(QTabWidget):
                        changements = []
                        def enregistrer(index):
                            changements.append(index)
                        onglets.currentChanged.connect(enregistrer)
                        try:
                            for index in range(onglets.count()):
                                onglets.setCurrentIndex(index)
                                self.assertEqual(onglets.currentIndex(), index)
                            self.assertTrue(changements)
                        finally:
                            onglets.currentChanged.disconnect(enregistrer)
                    action = {"dashboard": fenetre.dashboard.bouton_actualiser,
                              "salaries": fenetre.bouton_rechercher,
                              "organisation": fenetre.page_organisation.actualiser,
                              "formations": fenetre.page_formations.bouton_actualiser,
                              "assistant": fenetre.page_assistant.bouton_nouveau}[cle]
                    self.assertLessEqual(action.geometry().right(), action.parentWidget().width())
                    self.assertLessEqual(action.geometry().bottom(), action.parentWidget().height())

    def test_tableau_conserve_lecture_seule_et_defilement(self):
        tableau = self.fenetre.table_affectations
        self.assertEqual(tableau.editTriggers(), QAbstractItemView.EditTrigger.NoEditTriggers)
        self.assertEqual(tableau.verticalScrollMode(), QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.assertGreaterEqual(tableau.verticalHeader().defaultSectionSize(), 40)
        self.assertFalse(tableau.showGrid())
        self.assertTrue(tableau.alternatingRowColors())
        self.fenetre.remplir_tableau(tableau, [{"site": "Démonstration"}], [("site", "Site")])
        self.assertEqual(tableau.item(0, 0).text(), "Démonstration")
