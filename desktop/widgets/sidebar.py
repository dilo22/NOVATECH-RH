
from PySide6.QtCore import Signal
from desktop.styles.theme import appliquer_theme
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class Sidebar(QFrame):
    navigation_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setObjectName("sidebar")
        self.setFixedWidth(220)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 24, 14, 20)
        layout.setSpacing(8)

        titre = QLabel("NOVATECH RH")
        titre.setObjectName("sidebarTitle")
        layout.addWidget(titre)

        sous_titre = QLabel("Gestion des ressources humaines")
        sous_titre.setObjectName("sidebarSubtitle")
        sous_titre.setWordWrap(True)
        layout.addWidget(sous_titre)

        layout.addSpacing(28)

        self.boutons = {}

        pages = [
            ("dashboard", "Tableau de bord"),
            ("salaries", "Salariés"),
            ("organisation", "Organisation"),
            ("formations", "Formations"),
            ("assistant", "Assistant IA"),
        ]

        for cle, libelle in pages:
            bouton = QPushButton(libelle)
            bouton.setObjectName("sidebarButton")
            bouton.setCheckable(True)
            bouton.setMinimumHeight(42)

            bouton.clicked.connect(
                lambda checked=False, page=cle:
                    self.selectionner(page)
            )

            layout.addWidget(bouton)
            self.boutons[cle] = bouton

        layout.addStretch()

        version = QLabel("NOVATECH RH · v0.2")
        version.setObjectName("sidebarVersion")
        layout.addWidget(version)

        self.selectionner("salaries", emettre=False)
        appliquer_theme(self)

    def selectionner(self, page, emettre=True):
        if page not in self.boutons:
            return

        for cle, bouton in self.boutons.items():
            bouton.setChecked(cle == page)

        if emettre:
            self.navigation_requested.emit(page)
