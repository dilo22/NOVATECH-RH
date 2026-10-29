from desktop.styles.theme import appliquer_theme

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)


class GraphiqueRepartition(QFrame):
    def __init__(self, titre, parent=None):
        super().__init__(parent)

        self.setObjectName("graphiqueRepartition")

        self.layout_principal = QVBoxLayout(self)
        self.layout_principal.setContentsMargins(18, 18, 18, 18)
        self.layout_principal.setSpacing(10)

        titre_label = QLabel(titre)
        titre_label.setObjectName("graphiqueTitre")
        self.layout_principal.addWidget(titre_label)

        self.conteneur = QWidget()
        self.layout_barres = QVBoxLayout(self.conteneur)
        self.layout_barres.setSpacing(8)
        self.layout_barres.setContentsMargins(0, 0, 0, 0)

        self.layout_principal.addWidget(self.conteneur)

        appliquer_theme(self)

    def afficher_donnees(self, donnees, cle_libelle):
        while self.layout_barres.count():
            element = self.layout_barres.takeAt(0)
            widget = element.widget()

            if widget:
                widget.deleteLater()

        maximum = max(1, max(
            (item["salaries"] for item in donnees),
            default=1,
        ))

        for item in donnees:
            ligne = QWidget()
            layout = QHBoxLayout(ligne)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(10)

            libelle = QLabel(str(item[cle_libelle]))
            libelle.setMinimumWidth(120)
            libelle.setMaximumWidth(220)
            libelle.setWordWrap(True)
            libelle.setToolTip(str(item[cle_libelle]))

            barre = QProgressBar()
            barre.setRange(0, maximum)
            barre.setValue(item["salaries"])
            barre.setTextVisible(False)

            valeur = QLabel(str(item["salaries"]))
            valeur.setMinimumWidth(48)
            valeur.setAlignment(
                Qt.AlignmentFlag.AlignRight
            )

            layout.addWidget(libelle)
            layout.addWidget(barre, 1)
            layout.addWidget(valeur)

            self.layout_barres.addWidget(ligne)
