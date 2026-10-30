"""Thème Qt partagé, sans ressource ni dépendance externe."""
from PySide6.QtCore import Qt, QSize, QPointF
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QLabel, QPushButton, QTableView, QTabWidget,
)


QSS = """
QWidget { font-family: "Segoe UI"; font-size: 13px; color: #172033; }
QMainWindow, QWidget#dashboardContenu { background: #F3F6FB; }
QLabel { background: transparent; }
QLabel#titre, QLabel#dashboardTitre, QLabel#assistantTitre {
    font-size: 28px; font-weight: 700; color: #172033;
}
QLabel#sousTitre, QLabel#dashboardSousTitre, QLabel#assistantSousTitre,
QLabel#statut, QLabel#dashboardStatut, QLabel#assistantStatut,
QLabel#carteTitre, QLabel#aide, QLabel#sourceMessage { color: #64748B; }
QLabel#etiquette { color: #64748B; font-size: 11px; font-weight: 700; }
QLabel#identite { font-size: 20px; font-weight: 600; }
QLabel#carteValeur { color: #172033; font-size: 32px; font-weight: 700; }
QLabel#badgeLocal {
    background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0;
    border-radius: 8px; padding: 8px 12px; font-size: 11px; font-weight: 600;
}
QFrame#carte, QFrame#carteStatistique, QFrame#carteFormation,
QFrame#graphiqueRepartition {
    background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px;
}
QLabel#graphiqueTitre { font-size: 15px; font-weight: 600; }
QPushButton {
    background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px;
    padding: 9px 16px; font-weight: 600;
}
QPushButton:hover { background: #EFF6FF; border-color: #93B4F5; color: #1D4ED8; }
QPushButton:pressed { background: #DBEAFE; border-color: #2563EB; }
QPushButton:focus { border: 2px solid #2563EB; padding: 8px 15px; }
QPushButton#boutonPrincipal, QPushButton#boutonEnvoyer {
    background: #2563EB; border-color: #2563EB; color: #FFFFFF;
}
QPushButton#boutonPrincipal:hover, QPushButton#boutonEnvoyer:hover {
    background: #1D4ED8; border-color: #1D4ED8;
}
QPushButton#boutonPrincipal:pressed, QPushButton#boutonEnvoyer:pressed { background: #1E40AF; }
QPushButton:disabled, QPushButton#boutonPrincipal:disabled, QPushButton#boutonEnvoyer:disabled {
    background: #E2E8F0; color: #64748B; border-color: #E2E8F0;
}
QPushButton#boutonSuggestion { background: #EFF6FF; color: #1D4ED8; border-color: #DBEAFE; }
QPushButton#boutonSuggestion:hover { background: #DBEAFE; }
QPushButton#voirPlus { background: transparent; color: #2563EB; border: 1px solid transparent; padding: 4px 6px; }
QPushButton#voirPlus:hover { background: #EFF6FF; }
QPushButton#voirPlus:focus { border-color: #2563EB; }
QLineEdit, QComboBox {
    background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px;
    padding: 10px 12px; selection-background-color: #2563EB;
}
QLineEdit:focus, QComboBox:focus { border-color: #2563EB; }
QLineEdit:disabled, QComboBox:disabled { background: #F1F5F9; color: #64748B; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: #FFFFFF; selection-background-color: #DBEAFE; selection-color: #172033; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; top: 8px; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: #E8EEF7; color: #64748B; border: 1px solid transparent;
    border-radius: 8px; padding: 10px 18px; margin: 0 6px 0 0; font-weight: 600;
}
QTabBar::tab:hover { background: #DBEAFE; color: #1D4ED8; }
QTabBar::tab:selected { background: #2563EB; color: #FFFFFF; border-color: #2563EB; }
QTabBar::tab:focus { border: 1px solid #142238; }
QTableView {
    background: #FFFFFF; alternate-background-color: #F8FAFD;
    border: 1px solid #E2E8F0; border-radius: 8px;
    selection-background-color: #DBEAFE; selection-color: #172033;
    gridline-color: #E2E8F0;
}
QTableView::item { padding: 6px 10px; border-bottom: 1px solid #F1F5F9; }
QTableView::item:focus { border: 1px solid #2563EB; }
QHeaderView::section {
    background: #F1F5F9; color: #475569; border: none;
    border-bottom: 1px solid #E2E8F0; padding: 12px 10px; font-weight: 600;
}
QTableCornerButton::section { background: #F1F5F9; border: none; }
QScrollArea { border: none; background: #F3F6FB; }
QScrollBar:vertical { background: #F1F5F9; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #CBD5E1; border-radius: 5px; min-height: 32px; }
QScrollBar:horizontal { background: #F1F5F9; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: #CBD5E1; border-radius: 5px; min-width: 32px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QProgressBar { background: #E8EEF7; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }
QProgressBar::chunk { background: #2563EB; border-radius: 4px; }
QScrollArea#conversationScroll { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; }
QWidget#zoneConversation { background: #FFFFFF; }
QFrame#bulleUtilisateur { background: #EFF6FF; border: 1px solid #DBEAFE; border-radius: 12px; }
QFrame#bulleAssistant { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; }
QLabel#auteurMessage { color: #1D4ED8; font-weight: 600; }
QLabel#corpsMessage { font-size: 14px; }
QLabel#sourceMessage { font-size: 11px; }
QStatusBar { background: #FFFFFF; color: #64748B; border-top: 1px solid #E2E8F0; padding: 4px; }
QFrame#sidebar { background: #142238; border: none; }
QLabel#sidebarTitle { color: #FFFFFF; font-size: 19px; font-weight: 700; }
QLabel#sidebarSubtitle, QLabel#sidebarVersion { color: #B0C0D5; font-size: 12px; }
QPushButton#sidebarButton {
    background: transparent; color: #CBD5E1; border: 1px solid transparent;
    border-radius: 8px; padding: 12px; text-align: left;
}
QPushButton#sidebarButton:hover { background: #21334E; color: #FFFFFF; }
QPushButton#sidebarButton:checked { background: #2563EB; color: #FFFFFF; }
QPushButton#sidebarButton:pressed { background: #1D4ED8; }
QPushButton#sidebarButton:focus { border-color: #93C5FD; }
QSplitter::handle { background: #E2E8F0; width: 1px; }
QToolTip { background: #142238; color: #FFFFFF; border: none; padding: 6px; }
QWidget#ficheGeneral, QWidget#ficheRubrique { background: #FFFFFF; }
QListWidget#suggestionsSalaries { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; }
QListWidget#suggestionsSalaries::item:selected { background: #DBEAFE; color: #172033; }
QListWidget#suggestionsSalaries::item:hover { background: #EFF6FF; }
"""


def icone_action(nom, couleur="#2563EB"):
    """Petites icônes vectorielles dessinées avec Qt, nettes en haute densité."""
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    peintre = QPainter(pixmap)
    peintre.setRenderHint(QPainter.RenderHint.Antialiasing)
    peintre.scale(2, 2)
    peintre.setPen(QPen(QColor(couleur), 1.7, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if nom == "actualiser":
        peintre.drawArc(4, 4, 12, 12, 35 * 16, 285 * 16)
        peintre.drawPolyline(QPolygonF([QPointF(16, 3), QPointF(16, 8), QPointF(11, 8)]))
    elif nom == "rechercher":
        peintre.drawEllipse(3, 3, 10, 10)
        peintre.drawLine(12, 12, 17, 17)
    elif nom == "nouveau":
        peintre.drawLine(10, 4, 10, 16)
        peintre.drawLine(4, 10, 16, 10)
    else:
        peintre.drawPolyline(QPolygonF([QPointF(8, 4), QPointF(14, 10), QPointF(8, 16)]))
    peintre.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def configurer_tableau(tableau):
    tableau.setShowGrid(False)
    tableau.setAlternatingRowColors(True)
    tableau.setWordWrap(False)
    tableau.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    tableau.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    tableau.verticalHeader().setVisible(False)
    tableau.verticalHeader().setDefaultSectionSize(42)
    entete = tableau.horizontalHeader()
    entete.setMinimumHeight(44)
    entete.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    entete.setMinimumSectionSize(100)
    entete.setDefaultSectionSize(150)
    entete.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    entete.setStretchLastSection(True)


def appliquer_theme(racine):
    palette = racine.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#F3F6FB"))
    racine.setPalette(palette)
    racine.setAutoFillBackground(True)
    racine.setStyleSheet(QSS)
    for bouton in racine.findChildren(QPushButton):
        bouton.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton.setMinimumHeight(30 if bouton.objectName()=='voirPlus' else 42)
        bouton.setAccessibleName(bouton.text())
        texte = bouton.text().lower()
        action = next((a for a in ("actualiser", "rechercher", "nouveau", "envoyer")
                       if a in texte or (a == "nouveau" and "nouvelle" in texte)), None)
        if action:
            bouton.setMinimumWidth(150 if action == "actualiser" else 120)
            bouton.setIcon(icone_action(action, "#FFFFFF" if bouton.objectName() in
                                       ("boutonPrincipal", "boutonEnvoyer") else "#2563EB"))
            bouton.setIconSize(QSize(18, 18))
    for onglets in racine.findChildren(QTabWidget):
        onglets.setDocumentMode(True)
        onglets.tabBar().setExpanding(False)
        onglets.setUsesScrollButtons(True)
    for tableau in racine.findChildren(QTableView):
        configurer_tableau(tableau)
    for label in racine.findChildren(QLabel):
        if label.objectName() in ("sousTitre", "assistantSousTitre", "dashboardSousTitre",
                                  "statut", "assistantStatut", "dashboardStatut", "carteTitre"):
            label.setWordWrap(True)


def set_chargement(bouton, actif):
    if bouton.property("texteRepos") is None:
        bouton.setProperty("texteRepos", bouton.text())
    bouton.setText("Chargement…" if actif else bouton.property("texteRepos"))
    bouton.setEnabled(not actif)
    bouton.setAccessibleDescription("Chargement en cours" if actif else "")
