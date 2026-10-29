"""Assistant IA NOVATECH RH — interface PySide6, compatible avec desktop.main."""
from desktop.styles.theme import appliquer_theme, set_chargement

import html
import requests

from desktop.widgets.fermeture import FermetureAvecWorkers
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QFrame, QSizePolicy,
)

API_URL = "http://127.0.0.1:8000/api/assistant/question"


class AssistantWorker(QThread):
    reponse_recue = Signal(str, str)
    erreur = Signal(str)

    def __init__(self, question: str, parent=None):
        super().__init__(parent)
        self.question = question

    def run(self):
        try:
            response = requests.post(
                API_URL, json={"question": self.question}, timeout=120
            )
            response.raise_for_status()
            donnees = response.json()
            if not isinstance(donnees, dict) or not isinstance(donnees.get("reponse"), str):
                raise ValueError("Format de réponse inattendu de l'API.")
            self.reponse_recue.emit(
                donnees["reponse"], str(donnees.get("modele") or "Assistant RH")
            )
        except requests.Timeout:
            self.erreur.emit("Le serveur met trop de temps à répondre (120 secondes).")
        except requests.ConnectionError:
            self.erreur.emit("Connexion impossible. Vérifiez que FastAPI est démarré sur le port 8000.")
        except requests.HTTPError as exc:
            self.erreur.emit(f"Erreur HTTP : {exc.response.status_code if exc.response is not None else 'inconnue'}")
        except (requests.RequestException, ValueError) as exc:
            self.erreur.emit(f"Erreur lors de la requête : {exc}")


class BulleMessage(QFrame):
    def __init__(self, texte: str, auteur: str, source: str = "", parent=None):
        super().__init__(parent)
        utilisateur = auteur == "Vous"
        self.setObjectName("bulleUtilisateur" if utilisateur else "bulleAssistant")
        self.setMaximumWidth(720)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(7)

        titre = QLabel(auteur)
        titre.setObjectName("auteurMessage")
        layout.addWidget(titre)

        corps = QLabel(texte)
        corps.setTextFormat(Qt.TextFormat.PlainText)
        corps.setWordWrap(True)
        corps.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        corps.setObjectName("corpsMessage")
        layout.addWidget(corps)

        if source:
            provenance = QLabel(f"Source : {source}")
            provenance.setObjectName("sourceMessage")
            provenance.setWordWrap(True)
            layout.addWidget(provenance)


class AssistantIA(FermetureAvecWorkers, QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.construire_interface()
        self.appliquer_style()

    def construire_interface(self):
        principal = QVBoxLayout(self)
        principal.setContentsMargins(28, 26, 28, 24)
        principal.setSpacing(16)

        entete = QHBoxLayout()
        titres = QVBoxLayout()
        titres.setSpacing(4)
        titre = QLabel("Assistant IA")
        titre.setObjectName("assistantTitre")
        sous_titre = QLabel("Interrogez les données RH ou posez une question générale")
        sous_titre.setObjectName("assistantSousTitre")
        titres.addWidget(titre)
        titres.addWidget(sous_titre)
        entete.addLayout(titres, 1)
        self.bouton_nouveau = QPushButton("Nouvelle conversation")
        self.bouton_nouveau.setObjectName("boutonSecondaire")
        self.bouton_nouveau.clicked.connect(self.nouvelle_conversation)
        entete.addWidget(self.bouton_nouveau)
        principal.addLayout(entete)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setObjectName("conversationScroll")
        self.zone = QWidget()
        self.zone.setObjectName("zoneConversation")
        self.messages = QVBoxLayout(self.zone)
        self.messages.setContentsMargins(16, 20, 16, 20)
        self.messages.setSpacing(14)
        self.messages.addStretch(1)
        self.scroll.setWidget(self.zone)
        principal.addWidget(self.scroll, 1)

        suggestions = QHBoxLayout()
        suggestions.setSpacing(8)
        for question, titre_bouton in [
            ("Combien de salariés travaillent en Finance ?", "Effectif Finance"),
            ("Combien de salariés en CDI ?", "Contrats CDI"),
            ("Combien de salariés maîtrisent Logistique ?", "Compétence Logistique"),
        ]:
            bouton = QPushButton(titre_bouton)
            bouton.setObjectName("boutonSuggestion")
            bouton.clicked.connect(lambda _checked=False, q=question: self.suggerer_question(q))
            suggestions.addWidget(bouton)
        suggestions.addStretch(1)
        principal.addLayout(suggestions)

        saisie_layout = QHBoxLayout()
        saisie_layout.setSpacing(10)
        self.saisie = QLineEdit()
        self.saisie.setPlaceholderText("Posez votre question RH...")
        self.saisie.setMinimumHeight(46)
        self.saisie.returnPressed.connect(self.envoyer_question)
        self.bouton_envoyer = QPushButton("Envoyer")
        self.bouton_envoyer.setObjectName("boutonEnvoyer")
        self.bouton_envoyer.setMinimumHeight(46)
        self.bouton_envoyer.clicked.connect(self.envoyer_question)
        saisie_layout.addWidget(self.saisie, 1)
        saisie_layout.addWidget(self.bouton_envoyer)
        principal.addLayout(saisie_layout)

        self.statut = QLabel("Prêt · Connexion locale à FastAPI")
        self.statut.setObjectName("assistantStatut")
        principal.addWidget(self.statut)
        self.ajouter_message(
            "Assistant IA",
            "Bienvenue dans NOVATECH RH. Vous pouvez consulter les données RH disponibles ou poser une question générale.",
        )

    def suggerer_question(self, question):
        if self.fermeture_en_cours():
            return
        if self.worker is not None:
            return
        self.saisie.setText(question)
        self.envoyer_question()

    def envoyer_question(self):
        if self.fermeture_en_cours():
            return
        question = self.saisie.text().strip()
        if not question or self.worker is not None:
            return
        self.ajouter_message("Vous", question)
        self.saisie.clear()
        self.saisie.setEnabled(False)
        set_chargement(self.bouton_envoyer, True)
        self.statut.setText("L'assistant prépare sa réponse...")

        self.worker = AssistantWorker(question, self)
        self.worker.reponse_recue.connect(self.afficher_reponse)
        self.worker.erreur.connect(self.afficher_erreur)
        self.worker.finished.connect(self.terminer_requete)
        self.worker.start()

    def ajouter_message(self, auteur, message, source=""):
        bulle = BulleMessage(message, auteur, source, self.zone)
        ligne = QHBoxLayout()
        ligne.setContentsMargins(0, 0, 0, 0)
        if auteur == "Vous":
            ligne.addStretch(1)
            ligne.addWidget(bulle, 4)
        else:
            ligne.addWidget(bulle, 4)
            ligne.addStretch(1)
        self.messages.insertLayout(self.messages.count() - 1, ligne)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.defiler_en_bas)

    def defiler_en_bas(self):
        barre = self.scroll.verticalScrollBar()
        barre.setValue(barre.maximum())

    def afficher_reponse(self, reponse, source):
        if self.fermeture_en_cours():
            return
        self.ajouter_message("Assistant IA", reponse, source)

    def afficher_erreur(self, erreur):
        if self.fermeture_en_cours():
            return
        self.ajouter_message("Erreur", erreur)
        self.statut.setText("Erreur de connexion ou de traitement")

    def terminer_requete(self):
        worker = self.worker
        self.worker = None
        self.saisie.setEnabled(True)
        set_chargement(self.bouton_envoyer, False)
        if self.statut.text().startswith("L'assistant"):
            self.statut.setText("Prêt · Connexion locale à FastAPI")
        self.saisie.setFocus()
        if worker is not None:
            worker.deleteLater()

    def nouvelle_conversation(self):
        if self.fermeture_en_cours():
            return
        if self.worker is not None:
            return
        while self.messages.count() > 1:
            element = self.messages.takeAt(0)
            ligne = element.layout()
            if ligne is not None:
                while ligne.count():
                    enfant = ligne.takeAt(0)
                    widget = enfant.widget()
                    if widget is not None:
                        widget.deleteLater()
                ligne.deleteLater()
        self.ajouter_message("Assistant IA", "Nouvelle conversation. Comment puis-je vous aider ?")
        self.statut.setText("Prêt · Connexion locale à FastAPI")
        self.saisie.setFocus()

    def appliquer_style(self):
        appliquer_theme(self)
