from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QAbstractItemView
from desktop.styles.theme import configurer_tableau


def creer_tableau():
    tableau = QTableWidget()
    tableau.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tableau.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    tableau.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    configurer_tableau(tableau)
    return tableau


def remplir_tableau(tableau, donnees, colonnes):
    tableau.setUpdatesEnabled(False)
    try:
        tableau.setRowCount(0)
        tableau.setColumnCount(len(colonnes))
        tableau.setHorizontalHeaderLabels([titre for _, titre in colonnes])
        tableau.setRowCount(len(donnees))
        for i, element in enumerate(donnees):
            for j, (cle, _) in enumerate(colonnes):
                valeur = element.get(cle) if isinstance(element, dict) else None
                item = QTableWidgetItem('—' if valeur is None else str(valeur))
                item.setToolTip(item.text())
                tableau.setItem(i,j,item)
    finally:
        tableau.setUpdatesEnabled(True)
