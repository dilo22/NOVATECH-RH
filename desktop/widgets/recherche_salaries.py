"""Recherche bornée et asynchrone : deux workers maximum, dernière saisie prioritaire."""
import html
import json
import re
import unicodedata
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import URLError
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QEvent, QSize
from PySide6.QtGui import QTextDocument, QAbstractTextDocumentLayout
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLineEdit, QLabel, QListWidget, QListWidgetItem,
    QStyledItemDelegate, QStyle, QStyleOptionViewItem,
)
from desktop.widgets.fermeture import FermetureAvecWorkers
from desktop.styles.theme import appliquer_theme


def surligner(texte, saisie):
    # Maintenir la correspondance entre caractères originaux et normalisés.
    normalise, positions = '', []
    for index, caractere in enumerate(texte):
        morceaux = ''.join(c for c in unicodedata.normalize('NFD', caractere.lower())
                           if not '\u0300' <= c <= '\u036f')
        normalise += morceaux
        positions.extend([index] * len(morceaux))
    tokens = re.findall(r'[^\W_]+', ''.join(c for c in unicodedata.normalize('NFD', saisie.lower())
                          if not '\u0300' <= c <= '\u036f'))
    marques = set()
    for token in tokens:
        for match in re.finditer(r'(?<![^\W_])' + re.escape(token), normalise):
            marques.update(range(positions[match.start()], positions[match.end()-1]+1))
    return ''.join(f'<b>{html.escape(c)}</b>' if i in marques else html.escape(c)
                   for i, c in enumerate(texte))


class SuggestionDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        contenu = index.data(Qt.ItemDataRole.UserRole + 1)
        opt.text = ''
        opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        document = QTextDocument()
        document.setDefaultFont(opt.font)
        document.setHtml(contenu)
        document.setTextWidth(opt.rect.width()-20)
        painter.save()
        painter.translate(opt.rect.left()+10, opt.rect.top()+5)
        document.documentLayout().draw(painter, QAbstractTextDocumentLayout.PaintContext())
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(300, 50)


class SuggestionsWorker(QThread):
    resultat = Signal(int, dict)
    erreur = Signal(int, str)

    def __init__(self, generation, saisie, parent):
        super().__init__(parent)
        self.generation, self.saisie = generation, saisie

    def run(self):
        try:
            url = 'http://127.0.0.1:8000/api/salaries/suggestions?' + urlencode({'q': self.saisie, 'limite': 15})
            with urlopen(url, timeout=10) as reponse:
                donnees = json.load(reponse)
            if not isinstance(donnees, dict) or not isinstance(donnees.get('resultats'), list):
                raise ValueError()
            if type(donnees.get('total')) is not int or donnees['total'] < len(donnees['resultats']):
                raise ValueError()
            for ligne in donnees['resultats']:
                if not all(isinstance(ligne.get(c), str) for c in ('matricule','nom','prenom')):
                    raise ValueError()
                if re.fullmatch(r'NV[0-9]{6}',ligne['matricule']) is None:
                    raise ValueError()
            if not self.isInterruptionRequested():
                self.resultat.emit(self.generation, donnees)
        except (URLError, OSError, HTTPException, ValueError, TypeError, AttributeError):
            self.erreur.emit(self.generation, 'Recherche indisponible. Vérifiez la connexion locale.')


class RechercheSalaries(FermetureAvecWorkers, QWidget):
    salarie_selectionne = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.generation = 0
        self.workers = {}
        self.attente = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.champ = QLineEdit()
        self.champ.setMaxLength(100)
        self.champ.setPlaceholderText('Rechercher un salarié par nom, prénom ou matricule…  Ctrl+K')
        self.champ.setAccessibleName('Recherche globale de salariés')
        self.champ.setClearButtonEnabled(True)
        self.statut = QLabel('')
        self.statut.setObjectName('statut')
        self.liste = QListWidget()
        self.liste.setObjectName('suggestionsSalaries')
        self.liste.setItemDelegate(SuggestionDelegate(self.liste))
        self.liste.setMaximumHeight(220)
        self.liste.setAccessibleName('Suggestions de salariés')
        self.liste.hide()
        layout.addWidget(self.champ)
        layout.addWidget(self.statut)
        layout.addWidget(self.liste)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.demarrer)
        self.champ.textChanged.connect(self.modifie)
        self.champ.installEventFilter(self)
        self.liste.installEventFilter(self)
        self.liste.itemClicked.connect(self.selectionner)
        appliquer_theme(self)

    def modifie(self, texte):
        self.generation += 1
        self.timer.stop()
        self.attente = None
        self.liste.clear()
        self.liste.hide()
        for worker in self.workers.values():
            worker.requestInterruption()
        self.statut.setText('')
        if texte.strip() and not self.fermeture_en_cours():
            self.timer.start()

    def demarrer(self):
        if self.fermeture_en_cours() or not self.champ.text().strip():
            return
        if len(self.workers) >= 2:
            self.attente = self.generation
            self.statut.setText('Recherche en attente…')
            return
        generation = self.generation
        worker = SuggestionsWorker(generation, self.champ.text(), self)
        self.workers[generation] = worker
        worker.resultat.connect(self.afficher)
        worker.erreur.connect(self.echec)
        worker.finished.connect(self.termine)
        self.statut.setText('Recherche en cours…')
        worker.start()

    def termine(self):
        worker = self.sender()
        self.workers.pop(worker.generation, None)
        worker.deleteLater()
        if self.attente == self.generation:
            self.attente = None
            self.demarrer()

    def afficher(self, generation, donnees):
        if generation != self.generation or self.fermeture_en_cours():
            return
        self.liste.clear()
        for ligne in donnees['resultats'][:15]:
            item = QListWidgetItem(f"{ligne['nom']} {ligne['prenom']} — {ligne['matricule']}")
            item.setToolTip(item.text())
            item.setData(Qt.ItemDataRole.UserRole, ligne['matricule'])
            item.setData(Qt.ItemDataRole.UserRole+1,
                         surligner(ligne['nom']+' '+ligne['prenom'], self.champ.text())+
                         '<br><span style="color:#64748B">'+surligner(ligne['matricule'],self.champ.text())+'</span>')
            self.liste.addItem(item)
        self.statut.setText(f"{donnees.get('total', self.liste.count())} correspondance(s) — {self.liste.count()} affichée(s)"
                            if self.liste.count() else 'Aucun salarié trouvé.')
        self.liste.setVisible(self.liste.count() > 0)
        self.liste.setFixedHeight(min(220, max(54, self.liste.count()*50+6)))
        self.liste.setCurrentRow(0)

    def echec(self, generation, message):
        if generation == self.generation and not self.fermeture_en_cours():
            self.statut.setText(message)
            self.liste.hide()

    def selectionner(self, item):
        if item is not None and not self.fermeture_en_cours():
            matricule = item.data(Qt.ItemDataRole.UserRole)
            self.generation += 1
            self.attente = None
            self.timer.stop()
            self.liste.hide()
            self.salarie_selectionne.emit(matricule)

    def eventFilter(self, objet, evenement):
        if evenement.type() == QEvent.Type.KeyPress:
            touche = evenement.key()
            if touche == Qt.Key.Key_Escape:
                self.generation += 1
                self.attente = None
                self.timer.stop()
                self.liste.hide()
                self.champ.setFocus()
                return True
            if touche in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.liste.isVisible():
                pas = 1 if touche == Qt.Key.Key_Down else -1
                self.liste.setCurrentRow(max(0, min(self.liste.count()-1,self.liste.currentRow()+pas)))
                return True
            if touche in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.liste.isVisible():
                self.selectionner(self.liste.currentItem())
                return True
        return super().eventFilter(objet, evenement)
