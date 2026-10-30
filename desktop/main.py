"""Fenêtre principale de NOVATECH RH — PySide6.

Conserve les modules existants : Sidebar, Dashboard, Organisation,
Formations, AssistantIA et la recherche de fiches par FastAPI.
"""
from desktop.styles.theme import appliquer_theme, set_chargement
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from desktop.widgets.fermeture import FermetureAvecWorkers
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QSizePolicy, QSplitter, QStackedWidget, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QAbstractItemView,
)
from pathlib import Path
from PySide6.QtGui import QIcon
from desktop.widgets.sidebar import Sidebar
from desktop.ui.dashboard import Dashboard
from desktop.ui.organisation import Organisation
from desktop.ui.formations import Formations
from desktop.ui.assistant import AssistantIA

from desktop.workers.fiches import FicheWorker
from desktop.widgets.tableaux import creer_tableau, remplir_tableau
from desktop.ui.fiche_salarie import FenetreFicheSalarie
from desktop.ui.explorateur import Explorateur

API_URL = "http://127.0.0.1:8000"


class RechercheWorker(FicheWorker):
    def __init__(self, matricule: str, parent=None):
        super().__init__(matricule, parent, detail=False)

    def ouvrir(self, url):
        return urlopen(url, timeout=10)


class FenetrePrincipale(FermetureAvecWorkers, QMainWindow):
    def __init__(self):
        super().__init__()
        icon_path = Path(__file__).resolve().parent / "assets" / "novatech.ico"
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowTitle("NOVATECH RH")
        #self.setWindowTitle("NOVATECH RH — Gestion intelligente des ressources humaines")
        self.resize(1280, 800)
        self.setMinimumSize(960, 620)
        self.worker = None
        self.page_ids = {}
        self.fenetres_fiches = {}
        self.matricule_affiche = None
        self.construire_interface()
        self.appliquer_style()
        self.statusBar().showMessage("NOVATECH RH  •  Application locale  •  Prêt")
        self.raccourci_recherche = QShortcut(QKeySequence("Ctrl+K"), self)
        self.raccourci_recherche.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.raccourci_recherche.activated.connect(self.focus_recherche)

    def construire_interface(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout_principal = QHBoxLayout(central)
        layout_principal.setContentsMargins(0, 0, 0, 0)
        layout_principal.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.navigation_requested.connect(self.changer_page)
        self.pages = QStackedWidget()

        # Page Salariés : conserve la recherche et les trois tableaux existants.
        page_salaries = QWidget()
        layout = QVBoxLayout(page_salaries)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(18)

        entete = QHBoxLayout()
        titres = QVBoxLayout()
        titres.setSpacing(5)
        titre = QLabel("Salariés")
        titre.setObjectName("titre")
        sous_titre = QLabel("Consultez les fiches individuelles et les données RH enregistrées.")
        sous_titre.setObjectName("sousTitre")
        sous_titre.setWordWrap(True)
        titres.addWidget(titre)
        titres.addWidget(sous_titre)
        entete.addLayout(titres, 1)
        badge = QLabel("BASE RH  •  LOCAL")
        badge.setObjectName("badgeLocal")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        entete.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(entete)

        carte_recherche = QFrame()
        carte_recherche.setObjectName("carte")
        bloc_recherche = QVBoxLayout(carte_recherche)
        bloc_recherche.setContentsMargins(22, 18, 22, 18)
        bloc_recherche.setSpacing(12)
        etiquette = QLabel("RECHERCHER UNE FICHE")
        etiquette.setObjectName("etiquette")
        bloc_recherche.addWidget(etiquette)
        recherche_layout = QHBoxLayout()
        recherche_layout.setSpacing(12)
        self.champ_matricule = QLineEdit()
        self.champ_matricule.setPlaceholderText("Matricule du salarié, par exemple NV000005")
        self.champ_matricule.setClearButtonEnabled(True)
        self.champ_matricule.setText("NV000005")
        self.champ_matricule.returnPressed.connect(self.rechercher)
        self.bouton_rechercher = QPushButton("Rechercher")
        self.bouton_rechercher.setObjectName("boutonPrincipal")
        self.bouton_rechercher.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_rechercher.clicked.connect(self.rechercher)
        recherche_layout.addWidget(self.champ_matricule, 1)
        recherche_layout.addWidget(self.bouton_rechercher)
        bloc_recherche.addLayout(recherche_layout)
        aide = QLabel("Astuce : Ctrl+K pour accéder rapidement à la recherche.")
        aide.setObjectName("aide")
        bloc_recherche.addWidget(aide)
        layout.addWidget(carte_recherche)

        self.statut = QLabel("Saisissez un matricule, puis cliquez sur Rechercher.")
        self.statut.setObjectName("statut")
        self.statut.setWordWrap(True)
        layout.addWidget(self.statut)

        carte_identite = QFrame()
        carte_identite.setObjectName("carte")
        identite_layout = QVBoxLayout(carte_identite)
        identite_layout.setContentsMargins(22, 16, 22, 16)
        identite_titre = QLabel("FICHE SALARIÉ")
        identite_titre.setObjectName("etiquette")
        self.identite = QLabel("Aucun salarié sélectionné")
        self.identite.setObjectName("identite")
        self.identite.setWordWrap(True)
        identite_layout.addWidget(identite_titre)
        identite_layout.addWidget(self.identite)
        layout.addWidget(carte_identite)

        self.onglets = QTabWidget()
        self.onglets.setDocumentMode(True)
        self.table_affectations = self.creer_tableau()
        self.table_competences = self.creer_tableau()
        self.table_formations = self.creer_tableau()
        self.onglets.addTab(self.table_affectations, "Affectations")
        self.onglets.addTab(self.table_competences, "Compétences")
        self.onglets.addTab(self.table_formations, "Formations")
        layout.addWidget(self.onglets, 1)

        # Les modules déjà développés restent inchangés.
        self.dashboard = Dashboard()
        self.explorateur = Explorateur()
        self.pages.addWidget(self.explorateur)
        self.explorateur.retour_dashboard.connect(lambda: self.changer_page('dashboard'))
        self.explorateur.ouvrir_salarie.connect(self.ouvrir_fiche)
        self.explorateur.ouvrir_rubrique.connect(self.ouvrir_explorateur)
        self.dashboard.explorer_demande.connect(self.ouvrir_explorateur)
        self.dashboard.recherche.salarie_selectionne.connect(self.ouvrir_fiche)
        for table in (self.table_affectations, self.table_competences, self.table_formations):
            table.cellDoubleClicked.connect(self.ouvrir_fiche_affichee)
        self.identite.setToolTip("Double-cliquez sur un tableau pour ouvrir la fiche détaillée.")
        self.page_organisation = Organisation()
        self.page_formations = Formations()
        self.page_assistant = AssistantIA()
        pages = [
            ("dashboard", self.dashboard),
            ("salaries", page_salaries),
            ("organisation", self.page_organisation),
            ("formations", self.page_formations),
            ("assistant", self.page_assistant),
        ]
        for cle, page in pages:
            self.page_ids[cle] = self.pages.addWidget(page)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.pages)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([240, 1040])
        layout_principal.addWidget(self.splitter)
        self.changer_page("dashboard")

    @staticmethod
    def creer_tableau():
        return creer_tableau()

    def changer_page(self, page):
        if page not in self.page_ids:
            return
        self.pages.setCurrentIndex(self.page_ids[page])
        self.sidebar.selectionner(page, emettre=False)
        if page == "dashboard":
            self.dashboard.afficher_premiere_fois()
        self.statusBar().showMessage(f"NOVATECH RH  •  {page.capitalize()}")

    def focus_recherche(self):
        if self.fermeture_en_cours():
            return
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.changer_page("dashboard")
        self.dashboard.recherche.champ.setFocus()
        self.dashboard.recherche.champ.selectAll()

    def ouvrir_explorateur(self, rubrique, filtres=None):
        if self.fermeture_en_cours():
            return
        self.pages.setCurrentWidget(self.explorateur)
        self.explorateur.ouvrir(rubrique, filtres)
        self.statusBar().showMessage('NOVATECH RH — Explorateur')

    def ouvrir_fiche_affichee(self, *args):
        if self.matricule_affiche:
            self.ouvrir_fiche(self.matricule_affiche)

    def ouvrir_fiche(self, matricule):
        import re
        if self.fermeture_en_cours() or re.fullmatch(r"NV[0-9]{6}", matricule) is None:
            return
        fenetre = self.fenetres_fiches.get(matricule)
        if fenetre is None:
            fenetre = FenetreFicheSalarie(matricule, self)
            self.fenetres_fiches[matricule] = fenetre
            fenetre.destroyed.connect(lambda objet=None, m=matricule: self.fenetres_fiches.pop(m, None))
        if not fenetre.fermeture_en_cours():
            if fenetre.isMinimized():
                fenetre.showNormal()
            else:
                fenetre.show()
            fenetre.raise_()
            fenetre.activateWindow()

    def closeEvent(self, event):
        self._fermeture_demandee = True
        self.dashboard.recherche.timer.stop()
        self.explorateur.timer.stop()
        for fenetre in list(self.fenetres_fiches.values()):
            fenetre.close()
        super().closeEvent(event)

    def rechercher(self):
        if self.fermeture_en_cours():
            return
        matricule = self.champ_matricule.text().strip().upper()
        if not matricule:
            QMessageBox.warning(self, "Recherche", "Veuillez saisir un matricule.")
            self.champ_matricule.setFocus()
            return
        if self.worker is not None:
            return
        self.champ_matricule.setText(matricule)
        set_chargement(self.bouton_rechercher, True)
        self.champ_matricule.setEnabled(False)
        self.statut.setText("Chargement de la fiche RH en cours...")
        self.statusBar().showMessage(f"Recherche de {matricule}...")
        self.worker = RechercheWorker(matricule, self)
        self.worker.resultat.connect(self.afficher_fiche)
        self.worker.erreur.connect(self.afficher_erreur)
        self.worker.finished.connect(self.fin_recherche)
        self.worker.start()

    def fin_recherche(self):
        worker = self.worker
        self.worker = None
        set_chargement(self.bouton_rechercher, False)
        self.champ_matricule.setEnabled(True)
        if worker is not None:
            worker.deleteLater()

    def afficher_erreur(self, message):
        if self.fermeture_en_cours():
            return
        self.statut.setText(message)
        self.identite.setText("Aucun salarié sélectionné")
        self.vider_tableaux()
        self.statusBar().showMessage(message, 8000)

    def vider_tableaux(self):
        for tableau in (
            self.table_affectations,
            self.table_competences,
            self.table_formations,
        ):
            tableau.setRowCount(0)
            tableau.setColumnCount(0)

    def afficher_fiche(self, fiche):
        if self.fermeture_en_cours():
            return
        salarie = fiche["salarie"]
        self.matricule_affiche = salarie.get("matricule")
        self.identite.setText(
            f"{salarie.get('prenom', '')} {salarie.get('nom', '')}"
            f"  —  {salarie.get('matricule', '')}"
        )
        affectations = fiche.get("affectations") or []
        competences = fiche.get("competences") or []
        formations = fiche.get("formations") or []
        self.remplir_tableau(self.table_affectations, affectations, [
            ("code_site", "Site"),
            ("code_departement", "Département"),
            ("date_debut", "Début"),
            ("date_fin", "Fin"),
            ("type_affectation", "Type"),
        ])
        self.remplir_tableau(self.table_competences, competences, [
            ("competence", "Compétence"),
            ("niveau", "Niveau"),
            ("validation", "Validation"),
            ("date_evaluation", "Évaluation"),
        ])
        self.remplir_tableau(self.table_formations, formations, [
            ("formation", "Formation"),
            ("date_formation", "Date"),
            ("date_expiration", "Expiration"),
            ("resultat", "Résultat"),
            ("organisme", "Organisme"),
        ])
        self.statut.setText(
            f"Fiche chargée  •  {len(affectations)} affectation(s)  •  "
            f"{len(competences)} compétence(s)  •  {len(formations)} formation(s)"
        )
        self.statusBar().showMessage("Fiche RH chargée avec succès", 5000)

    @staticmethod
    def remplir_tableau(tableau, donnees, colonnes):
        remplir_tableau(tableau, donnees, colonnes)

    def appliquer_style(self):
        appliquer_theme(self)


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        import sys

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "novatech.rh.desktop"
        )
    app = QApplication(sys.argv)
    app.setWindowIcon(
    QIcon(str(Path(__file__).resolve().parent / "assets" / "novatech.ico"))
)
    app.setStyle("Fusion")
    fenetre = FenetrePrincipale()
    fenetre.show()
    sys.exit(app.exec())
