from desktop.widgets.recherche_salaries import RechercheSalaries
from desktop.styles.theme import appliquer_theme, set_chargement

import json
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from desktop.widgets.repartition import GraphiqueRepartition
from desktop.widgets.fermeture import FermetureAvecWorkers
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QScrollArea,
)


API_URL = "http://127.0.0.1:8000/api/statistiques"


class StatistiquesWorker(QThread):
    resultat = Signal(dict)
    erreur = Signal(str)

    
    def run(self):
        try:
            base = "http://127.0.0.1:8000/api/statistiques"

            donnees = {}

            for endpoint, cle in [
                ("", "globales"),
                ("/sites", "sites"),
                ("/departements", "departements"),
            ]:
                if self.isInterruptionRequested():
                    return
                with urlopen(
                    f"{base}{endpoint}",
                    timeout=10,
                ) as response:
                    donnees[cle] = json.load(response)

            if not self.isInterruptionRequested():
                self.resultat.emit(donnees)

        except HTTPError as exc:
            self.erreur.emit(
                f"Erreur API : HTTP {exc.code}"
            )

        except (URLError, TimeoutError):
            self.erreur.emit(
                "Connexion impossible. Verifiez FastAPI."
            )

        except Exception as exc:
            self.erreur.emit(str(exc))



class CarteStatistique(QFrame):
    def __init__(self, titre, parent=None):
        super().__init__(parent)

        self.setObjectName("carteStatistique")
        self.setMinimumHeight(135)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        self.titre = QLabel(titre)
        self.titre.setObjectName("carteTitre")

        self.valeur = QLabel("—")
        self.valeur.setObjectName("carteValeur")

        layout.addWidget(self.titre)
        layout.addWidget(self.valeur)
        layout.addStretch()

    def definir_valeur(self, valeur):
        self.valeur.setText(f"{valeur:,}".replace(",", " "))


class Dashboard(FermetureAvecWorkers, QWidget):
    explorer_demande = Signal(str)
    def __init__(self, parent=None):
        super().__init__(parent)

        self.worker = None
        self.chargement_initial = False

        self.construire_interface()
        self.appliquer_style()

    
    def construire_interface(self):
        # Conteneur principal de la page
        layout_externe = QVBoxLayout(self)
        layout_externe.setContentsMargins(0, 0, 0, 0)
        layout_externe.setSpacing(0)

        # Zone de defilement
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        contenu = QWidget()
        contenu.setObjectName("dashboardContenu")

        layout = QVBoxLayout(contenu)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(20)

        # En-tete
        entete = QHBoxLayout()
        titres = QVBoxLayout()

        titre = QLabel("Tableau de bord RH")
        titre.setObjectName("dashboardTitre")

        sous_titre = QLabel(
            "Vue d'ensemble des donnees NOVATECH RH"
        )
        sous_titre.setObjectName("dashboardSousTitre")

        titres.addWidget(titre)
        titres.addWidget(sous_titre)

        self.bouton_actualiser = QPushButton("Actualiser")
        self.bouton_actualiser.clicked.connect(
            self.charger_statistiques
        )

        entete.addLayout(titres, 1)
        entete.addWidget(self.bouton_actualiser)

        layout.addLayout(entete)

        self.recherche = RechercheSalaries(self)
        layout.addWidget(self.recherche)

        # Six cartes statistiques
        grille = QGridLayout()
        grille.setSpacing(16)

        indicateurs = [
            ("salaries", "Salariés"),
            ("sites", "Sites"),
            ("departements", "Départements"),
            ("formations_suivies", "Formations suivies"),
            ("competences_attribuees", "Compétences attribuées"),
            ("anomalies", "Anomalies documentées"),
        ]

        self.cartes = {}

        for index, (cle, libelle) in enumerate(indicateurs):
            carte = CarteStatistique(libelle)
            carte.voir_plus = QPushButton('Voir plus →')
            carte.voir_plus.setObjectName('voirPlus')
            carte.voir_plus.setAccessibleName('Voir plus : '+libelle)
            rubrique = {'formations_suivies':'formations','competences_attribuees':'competences'}.get(cle,cle)
            carte.voir_plus.clicked.connect(lambda checked=False, r=rubrique: self.explorer_demande.emit(r))
            carte.layout().addWidget(carte.voir_plus, 0, Qt.AlignmentFlag.AlignLeft)

            ligne = index // 3
            colonne = index % 3

            grille.addWidget(carte, ligne, colonne)
            self.cartes[cle] = carte

        for colonne in range(3):
            grille.setColumnStretch(colonne, 1)

        layout.addLayout(grille)

        # Graphiques de repartition
        self.graphique_sites = GraphiqueRepartition(
            "Répartition des salariés par site"
        )

        self.graphique_departements = GraphiqueRepartition(
            "Répartition des salariés par département"
        )

        layout.addWidget(self.graphique_sites)
        layout.addWidget(self.graphique_departements)

        # Statut de chargement
        self.statut = QLabel(
            "Les statistiques seront chargees depuis PostgreSQL."
        )
        self.statut.setObjectName("dashboardStatut")

        layout.addWidget(self.statut)
        layout.addStretch()

        # Installation de la zone defilante
        scroll.setWidget(contenu)
        layout_externe.addWidget(scroll)


    def charger_statistiques(self):
        if self.fermeture_en_cours():
            return
        if self.worker is not None:
            return

        set_chargement(self.bouton_actualiser, True)
        self.statut.setText("Chargement des statistiques...")

        worker = StatistiquesWorker(self)
        self.worker = worker

        worker.resultat.connect(self.afficher_statistiques)
        worker.erreur.connect(self.afficher_erreur)
        worker.finished.connect(self.fin_chargement)

        worker.start()

    def afficher_statistiques(self, donnees):
        if self.fermeture_en_cours():
            return
        globales = donnees["globales"]

        for cle, carte in self.cartes.items():
            if cle in globales:
                carte.definir_valeur(globales[cle])

        self.graphique_sites.afficher_donnees(
            donnees["sites"],
            "ville",
        )

        self.graphique_departements.afficher_donnees(
            donnees["departements"],
            "libelle",
        )

        self.statut.setText(
            "Statistiques actualisées depuis PostgreSQL."
        )

    def afficher_erreur(self, message):
        if self.fermeture_en_cours():
            return
        self.statut.setText(message)

    def fin_chargement(self):
        worker = self.worker
        self.worker = None
        set_chargement(self.bouton_actualiser, False)

        if worker is not None:
            worker.deleteLater()

    def afficher_premiere_fois(self):
        if not self.chargement_initial:
            self.chargement_initial = True
            self.charger_statistiques()

    def appliquer_style(self):
        appliquer_theme(self)
