from desktop.styles.theme import appliquer_theme, set_chargement

import json
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from desktop.widgets.fermeture import FermetureAvecWorkers
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QTabWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QLineEdit,
    QComboBox, QFrame,
)


API_BASE = "http://127.0.0.1:8000/api/formations"


class FormationsWorker(QThread):
    resultat = Signal(dict)
    erreur = Signal(str)

    def run(self):
        try:
            donnees = {}

            for cle, chemin in [
                ("catalogue", "/catalogue"),
                ("suivies", "/suivies"),
                ("statistiques", "/statistiques"),
            ]:
                if self.isInterruptionRequested():
                    return
                with urlopen(
                    API_BASE + chemin, timeout=20
                ) as response:
                    donnees[cle] = json.load(response)

            if not self.isInterruptionRequested():
                self.resultat.emit(donnees)

        except (HTTPError, URLError, TimeoutError) as exc:
            self.erreur.emit(str(exc))
        except Exception as exc:
            self.erreur.emit(str(exc))


class Formations(FermetureAvecWorkers, QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.worker = None
        self.donnees_suivies = []
        self.catalogue = []
        self.statistiques = {}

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
        layout.setSpacing(16)

        entete = QHBoxLayout()

        titre = QLabel("Formations RH")
        titre.setObjectName("titre")

        self.bouton_actualiser = QPushButton("Actualiser")
        self.bouton_actualiser.setMinimumWidth(150)
        self.bouton_actualiser.clicked.connect(
            self.charger_donnees
        )

        entete.addWidget(titre)
        entete.addStretch()
        entete.addWidget(self.bouton_actualiser)
        layout.addLayout(entete)

        description = QLabel(
            "Catalogue, historique et statistiques des formations"
        )
        description.setObjectName("sousTitre")
        layout.addWidget(description)

        self.onglets = QTabWidget()
        layout.addWidget(self.onglets, 1)

        # Onglet Catalogue
        self.table_catalogue = self.creer_tableau([
            "ID", "Formation", "Participations",
            "Salariés", "Coût total (€)",
        ])
        self.onglets.addTab(
            self.table_catalogue, "Catalogue"
        )

        # Onglet Formations suivies
        page_suivies = QWidget()
        layout_suivies = QVBoxLayout(page_suivies)

        filtres = QHBoxLayout()

        self.recherche_matricule = QLineEdit()
        self.recherche_matricule.setPlaceholderText(
            "Rechercher un matricule..."
        )
        self.recherche_matricule.setClearButtonEnabled(True)

        self.filtre_resultat = QComboBox()
        self.filtre_resultat.addItems([
            "Tous les résultats",
            "Reussie", "Echouee", "En cours",
        ])

        self.filtre_organisme = QComboBox()
        self.filtre_organisme.addItems([
            "Tous les organismes", "Interne", "Externe",
        ])

        filtres.addWidget(self.recherche_matricule, 2)
        filtres.addWidget(self.filtre_resultat, 1)
        filtres.addWidget(self.filtre_organisme, 1)

        layout_suivies.addLayout(filtres)

        self.table_suivies = self.creer_tableau([
            "Référence", "Matricule", "Salarié",
            "Formation", "Date", "Expiration",
            "Résultat", "Coût (€)", "Organisme",
        ])
        layout_suivies.addWidget(self.table_suivies)

        self.onglets.addTab(
            page_suivies, "Formations suivies"
        )

        # Onglet Statistiques
        page_stats = QWidget()
        layout_stats = QVBoxLayout(page_stats)
        layout_stats.setSpacing(18)

        grille = QGridLayout()
        self.cartes = {}

        indicateurs = [
            ("total_formations", "Formations suivies"),
            ("salaries_distincts", "Salariés concernés"),
            ("types_formations", "Types de formations"),
            ("cout_total_eur", "Coût total (€)"),
        ]

        for index, (cle, libelle) in enumerate(indicateurs):
            carte = QFrame()
            carte.setObjectName("carteFormation")
            contenu = QVBoxLayout(carte)
            contenu.setContentsMargins(20, 18, 20, 18)
            texte = QLabel(libelle)
            texte.setObjectName("carteTitre")

            valeur = QLabel("—")
            valeur.setObjectName("carteValeur")

            contenu.addWidget(texte)
            contenu.addWidget(valeur)

            grille.addWidget(
                carte, index // 2, index % 2
            )
            self.cartes[cle] = valeur

        layout_stats.addLayout(grille)

        self.table_resultats = self.creer_tableau([
            "Résultat", "Nombre",
        ])
        self.table_organismes = self.creer_tableau([
            "Organisme", "Nombre",
        ])

        layout_stats.addWidget(QLabel("Résultats"))
        layout_stats.addWidget(self.table_resultats)

        layout_stats.addWidget(QLabel("Organismes"))
        layout_stats.addWidget(self.table_organismes)

        self.onglets.addTab(page_stats, "Statistiques")

        # Statut
        self.statut = QLabel("Chargement...")
        self.statut.setObjectName("statut")
        layout.addWidget(self.statut)

        # Signaux
        self.recherche_matricule.textChanged.connect(
            self.filtrer_suivies
        )
        self.filtre_resultat.currentIndexChanged.connect(
            self.filtrer_suivies
        )
        self.filtre_organisme.currentIndexChanged.connect(
            self.filtrer_suivies
        )
        self.onglets.currentChanged.connect(
            self.actualiser_compteur
        )

    def charger_donnees(self):
        if self.fermeture_en_cours():
            return
        if self.worker is not None:
            return

        set_chargement(self.bouton_actualiser, True)
        self.statut.setText("Chargement des formations...")

        self.worker = FormationsWorker(self)
        self.worker.resultat.connect(self.afficher_donnees)
        self.worker.erreur.connect(self.afficher_erreur)
        self.worker.finished.connect(self.fin_chargement)
        self.worker.start()

    def fin_chargement(self):
        worker = self.worker
        self.worker = None
        set_chargement(self.bouton_actualiser, False)

        if worker is not None:
            worker.deleteLater()

    def remplir_tableau(self, tableau, lignes, cles):
        tableau.setRowCount(len(lignes))

        for i, ligne in enumerate(lignes):
            for j, cle in enumerate(cles):
                valeur = ligne.get(cle)
                texte = "—" if valeur is None else str(valeur)

                cellule = QTableWidgetItem(texte)
                cellule.setToolTip(texte)
                cellule.setFlags(
                    cellule.flags()
                    & ~Qt.ItemFlag.ItemIsEditable
                )
                tableau.setItem(i, j, cellule)

    def afficher_donnees(self, donnees):
        if self.fermeture_en_cours():
            return
        self.catalogue = donnees["catalogue"]
        self.donnees_suivies = donnees["suivies"]
        self.statistiques = donnees["statistiques"]

        self.remplir_tableau(
            self.table_catalogue,
            self.catalogue,
            [
                "id", "intitule", "participations",
                "salaries", "cout_total_eur",
            ],
        )

        generales = self.statistiques["generales"]

        for cle, label in self.cartes.items():
            valeur = generales.get(cle, 0)

            if cle == "cout_total_eur":
                label.setText(
                    f"{float(valeur):,.2f} €"
                    .replace(",", " ")
                )
            else:
                label.setText(str(valeur))

        self.remplir_tableau(
            self.table_resultats,
            self.statistiques["resultats"],
            ["resultat", "nombre"],
        )

        self.remplir_tableau(
            self.table_organismes,
            self.statistiques["organismes"],
            ["organisme", "nombre"],
        )

        self.filtrer_suivies()

    def filtrer_suivies(self):
        matricule = (
            self.recherche_matricule.text()
            .strip().lower()
        )
        resultat = self.filtre_resultat.currentText()
        organisme = self.filtre_organisme.currentText()

        lignes = []

        for formation in self.donnees_suivies:
            if matricule and matricule not in (
                formation["matricule"].lower()
            ):
                continue

            if (
                resultat != "Tous les résultats"
                and formation["resultat"] != resultat
            ):
                continue

            if (
                organisme != "Tous les organismes"
                and formation["organisme"] != organisme
            ):
                continue

            lignes.append({
                **formation,
                "salarie": (
                    f"{formation['prenom']} "
                    f"{formation['nom']}"
                ),
            })

        self.remplir_tableau(
            self.table_suivies,
            lignes,
            [
                "id_formation_source",
                "matricule",
                "salarie",
                "formation",
                "date_formation",
                "date_expiration",
                "resultat",
                "cout_eur",
                "organisme",
            ],
        )

        self.actualiser_compteur()

    def actualiser_compteur(self, index=None):
        onglet = self.onglets.currentIndex()

        if onglet == 0:
            self.statut.setText(
                f"{len(self.catalogue)} formations au catalogue."
            )
        elif onglet == 1:
            self.statut.setText(
                f"{self.table_suivies.rowCount()} "
                f"participations affichées sur "
                f"{len(self.donnees_suivies)}."
            )
        else:
            self.statut.setText(
                "Statistiques des formations."
            )

    def afficher_erreur(self, message):
        if self.fermeture_en_cours():
            return
        self.statut.setText(
            f"Erreur de chargement : {message}"
        )
        set_chargement(self.bouton_actualiser, False)
