from desktop.styles.theme import appliquer_theme, set_chargement

import json
from urllib.request import urlopen
from urllib.error import URLError, HTTPError

from desktop.widgets.fermeture import FermetureAvecWorkers
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem,
    QHeaderView, QComboBox, QMessageBox,
)


API_BASE = "http://127.0.0.1:8000/api/organisation"


class OrganisationWorker(QThread):
    resultat = Signal(dict)
    erreur = Signal(str)

    def run(self):
        try:
            donnees = {}

            for cle, endpoint in [
                ("sites", "/sites"),
                ("departements", "/departements"),
                ("postes", "/postes"),
            ]:
                if self.isInterruptionRequested():
                    return
                with urlopen(
                    API_BASE + endpoint,
                    timeout=10,
                ) as response:
                    donnees[cle] = json.load(response)

            if not self.isInterruptionRequested():
                self.resultat.emit(donnees)

        except (HTTPError, URLError, TimeoutError) as exc:
            self.erreur.emit(str(exc))
        except Exception as exc:
            self.erreur.emit(str(exc))


class Organisation(FermetureAvecWorkers, QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.donnees_postes = []
        self.worker = None

        self.construire_interface()
        appliquer_theme(self)
        self.charger_donnees()

    def creer_tableau(self, colonnes):
        tableau = QTableWidget()
        tableau.setColumnCount(len(colonnes))
        tableau.setHorizontalHeaderLabels(colonnes)
        tableau.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        tableau.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        tableau.setAlternatingRowColors(True)
        tableau.verticalHeader().setVisible(False)
        tableau.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        return tableau

    def construire_interface(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(18)

        entete = QHBoxLayout()

        titre = QLabel("Organisation RH")
        titre.setObjectName("titre")

        self.actualiser = QPushButton("Actualiser")
        self.actualiser.setMinimumWidth(150)
        self.actualiser.clicked.connect(self.charger_donnees)

        entete.addWidget(titre)
        entete.addStretch()
        entete.addWidget(self.actualiser)

        layout.addLayout(entete)

        description = QLabel(
            "Sites, départements et besoins en recrutement"
        )
        description.setObjectName("sousTitre")
        layout.addWidget(description)

        self.onglets = QTabWidget()

        self.table_sites = self.creer_tableau([
            "Code", "Ville", "Région",
            "Salariés", "Postes", "Ouverts",
        ])

        self.table_departements = self.creer_tableau([
            "Code", "Département",
            "Salariés", "Postes", "Ouverts",
        ])

        self.table_postes = self.creer_tableau([
            "Code", "Intitulé", "Département",
            "Site", "Statut", "Criticité",
            "Date cible", "Effectif cible",
        ])

        self.onglets.addTab(self.table_sites, "Sites")
        self.onglets.addTab(
            self.table_departements, "Départements"
        )

        page_postes = QWidget()
        layout_postes = QVBoxLayout(page_postes)

        filtres = QHBoxLayout()

        self.filtre_statut = QComboBox()
        self.filtre_statut.addItems([
            "Tous les statuts", "Ouvert", "Gele", "Pourvu"
        ])

        self.filtre_criticite = QComboBox()
        self.filtre_criticite.addItems([
            "Toutes les criticités",
            "Critique", "Haute", "Moyenne", "Faible",
        ])

        self.filtre_site = QComboBox()
        self.filtre_site.addItem("Tous les sites", "")

        filtres.addWidget(self.filtre_statut)
        filtres.addWidget(self.filtre_criticite)
        filtres.addWidget(self.filtre_site)

        layout_postes.addLayout(filtres)
        layout_postes.addWidget(self.table_postes)

        self.onglets.addTab(page_postes, "Postes ouverts")

        layout.addWidget(self.onglets, 1)
        self.onglets.currentChanged.connect(
            self.actualiser_compteur
        )

        self.statut = QLabel("Chargement...")
        self.statut.setObjectName("statut")
        layout.addWidget(self.statut)

        self.filtre_statut.currentIndexChanged.connect(
            self.filtrer_postes
        )
        self.filtre_criticite.currentIndexChanged.connect(
            self.filtrer_postes
        )
        self.filtre_site.currentIndexChanged.connect(
            self.filtrer_postes
        )

    def charger_donnees(self):
        if self.fermeture_en_cours():
            return
        if self.worker is not None:
            return

        set_chargement(self.actualiser, True)
        self.statut.setText("Chargement des données...")

        self.worker = OrganisationWorker(self)
        self.worker.resultat.connect(self.afficher_donnees)
        self.worker.erreur.connect(self.afficher_erreur)
        self.worker.finished.connect(self.fin_chargement)
        self.worker.start()

    def fin_chargement(self):
        worker = self.worker
        self.worker = None
        set_chargement(self.actualiser, False)
        if worker is not None:
            worker.deleteLater()

    def remplir_tableau(self, tableau, lignes, cles):
        tableau.setRowCount(len(lignes))

        for i, ligne in enumerate(lignes):
            for j, cle in enumerate(cles):
                valeur = ligne.get(cle)
                texte = "" if valeur is None else str(valeur)

                cellule = QTableWidgetItem(texte)
                cellule.setFlags(
                    cellule.flags()
                    & ~Qt.ItemFlag.ItemIsEditable
                )
                tableau.setItem(i, j, cellule)

    def afficher_donnees(self, donnees):
        if self.fermeture_en_cours():
            return
        sites = donnees["sites"]
        departements = donnees["departements"]
        self.donnees_postes = donnees["postes"]

        self.remplir_tableau(
            self.table_sites,
            sites,
            [
                "code_site", "ville", "region",
                "salaries", "postes_total", "postes_ouverts",
            ],
        )

        self.remplir_tableau(
            self.table_departements,
            departements,
            [
                "code_departement", "libelle",
                "salaries", "postes_total", "postes_ouverts",
            ],
        )

        site_selectionne = self.filtre_site.currentData()

        self.filtre_site.blockSignals(True)
        self.filtre_site.clear()
        self.filtre_site.addItem("Tous les sites", "")

        for site in sites:
            self.filtre_site.addItem(
                site["ville"], site["code_site"]
            )

        index = self.filtre_site.findData(site_selectionne)
        if index >= 0:
            self.filtre_site.setCurrentIndex(index)

        self.filtre_site.blockSignals(False)

        self.filtrer_postes()

    def filtrer_postes(self):
        statut = self.filtre_statut.currentText()
        criticite = self.filtre_criticite.currentText()
        site = self.filtre_site.currentData()

        postes = []

        for poste in self.donnees_postes:
            if (
                statut != "Tous les statuts"
                and poste["statut"] != statut
            ):
                continue

            if (
                criticite != "Toutes les criticités"
                and poste["criticite"] != criticite
            ):
                continue

            if site and poste["code_site"] != site:
                continue

            postes.append(poste)

        self.remplir_tableau(
            self.table_postes,
            postes,
            [
                "code_poste_source", "intitule",
                "departement", "site", "statut",
                "criticite", "date_cible",
                "effectif_cible",
            ],
        )

        self.actualiser_compteur()
    def actualiser_compteur(self, index=None):
        onglet = self.onglets.currentIndex()

        if onglet == 0:
            self.statut.setText(
                f"{self.table_sites.rowCount()} sites affichés."
            )

        elif onglet == 1:
            self.statut.setText(
                f"{self.table_departements.rowCount()} "
                "départements affichés."
            )

        elif onglet == 2:
            self.statut.setText(
                f"{self.table_postes.rowCount()} postes affichés "
                f"sur {len(self.donnees_postes)}."
            )

    def afficher_erreur(self, message):
        if self.fermeture_en_cours():
            return
        set_chargement(self.actualiser, False)
        self.statut.setText("Erreur de chargement.")
        QMessageBox.warning(
            self,
            "Erreur API Organisation",
            message,
        )
