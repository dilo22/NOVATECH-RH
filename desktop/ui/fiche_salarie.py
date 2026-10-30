from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPushButton, QTabWidget, QScrollArea,
)
from desktop.widgets.fermeture import FermetureAvecWorkers
from desktop.widgets.tableaux import creer_tableau, remplir_tableau
from desktop.workers.fiches import FicheWorker
from desktop.styles.theme import appliquer_theme, set_chargement


class FenetreFicheSalarie(FermetureAvecWorkers, QMainWindow):
    def __init__(self, matricule, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.matricule = matricule
        self.worker = None
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f'Fiche salarié — {matricule}')
        self.resize(1000,700)
        self.setMinimumSize(720,500)
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24,24,24,24)
        entete = QHBoxLayout()
        self.identite = QLabel(matricule)
        self.identite.setObjectName('identite')
        self.identite.setTextFormat(Qt.TextFormat.PlainText)
        self.identite.setWordWrap(True)
        self.actualiser = QPushButton('Actualiser')
        self.actualiser.clicked.connect(self.charger)
        entete.addWidget(self.identite,1)
        entete.addWidget(self.actualiser)
        layout.addLayout(entete)
        self.statut = QLabel('Chargement de la fiche…')
        self.statut.setObjectName('statut')
        self.statut.setWordWrap(True)
        layout.addWidget(self.statut)
        self.onglets = QTabWidget()
        layout.addWidget(self.onglets,1)
        self.tables = {}
        general = QWidget()
        general.setObjectName('ficheGeneral')
        general_layout = QVBoxLayout(general)
        self.informations = QFormLayout()
        general_layout.addLayout(self.informations)
        general_layout.addWidget(QLabel('Affectations actuelles'))
        self._table(general_layout,'affectations_actuelles')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(general)
        self.onglets.addTab(scroll,'Général')
        for groupe, rubriques in (
            ('Parcours', [('contrats','Contrats'),('affectations','Affectations')]),
            ('Compétences', [('competences','Compétences'),('formations','Formations'),('certifications','Certifications')]),
            ('Suivi RH', [('absences','Absences'),('evaluations','Évaluations'),('remunerations','Rémunérations')]),
        ):
            onglets = QTabWidget()
            self.onglets.addTab(onglets,groupe)
            for cle,titre in rubriques:
                page = QWidget()
                page.setObjectName('ficheRubrique')
                bloc = QVBoxLayout(page)
                if cle == 'certifications':
                    message = QLabel('Les données de certification ne sont pas modélisées.\nAucune certification n’est déduite des formations ou des compétences.')
                    message.setWordWrap(True)
                    bloc.addWidget(message)
                    bloc.addStretch()
                else:
                    self._table(bloc,cle)
                onglets.addTab(page,titre)
        appliquer_theme(self)
        self.charger()

    def _table(self, layout, cle):
        vide = QLabel('Aucune donnée enregistrée.')
        vide.hide()
        table = creer_tableau()
        layout.addWidget(vide)
        layout.addWidget(table,1)
        self.tables[cle] = (table,vide)

    def charger(self):
        if self.worker is not None or self.fermeture_en_cours():
            return
        set_chargement(self.actualiser,True)
        self.onglets.setEnabled(False)
        self.statut.setText('Chargement de la fiche…')
        self.worker = FicheWorker(self.matricule,self)
        self.worker.resultat.connect(self.afficher)
        self.worker.erreur.connect(self.erreur)
        self.worker.finished.connect(self.termine)
        self.worker.start()

    def termine(self):
        worker,self.worker = self.worker,None
        set_chargement(self.actualiser,False)
        worker.deleteLater()

    def erreur(self, message):
        if not self.fermeture_en_cours():
            self.statut.setText(message + ' Vous pouvez réessayer avec Actualiser.')

    def afficher(self, fiche):
        if self.fermeture_en_cours():
            return
        if fiche.get('salarie',{}).get('matricule') != self.matricule:
            self.erreur('Matricule reçu différent de la fiche ouverte.')
            return
        salarie = fiche['salarie']
        self.identite.setText(f"{salarie.get('prenom','')} {salarie.get('nom','')} — {self.matricule}")
        while self.informations.rowCount():
            self.informations.removeRow(0)
        for cle,titre in (('matricule','Matricule'),('nom','Nom'),('prenom','Prénom'),
            ('date_naissance','Date de naissance'),('genre','Genre'),('date_embauche','Date d’embauche'),
            ('email','Email'),('statut_source','Statut source'),('temps_travail_source','Temps de travail source')):
            valeur = QLabel(str(salarie.get(cle) if salarie.get(cle) is not None else 'Non renseigné'))
            valeur.setTextFormat(Qt.TextFormat.PlainText)
            valeur.setWordWrap(True)
            valeur.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.informations.addRow(titre,valeur)
        affectations = [('code_site','Site'),('code_departement','Département'),('date_debut','Début'),('date_fin','Fin'),('type_affectation','Type')]
        colonnes = {
            'affectations':affectations, 'affectations_actuelles':affectations,
            'contrats':[('type_contrat','Contrat'),('date_debut','Début'),('date_fin','Fin'),('heures_hebdo','Heures / semaine'),('statut_contrat','Statut'),('salaire_annuel_eur','Salaire annuel (€)')],
            'competences':[('competence','Compétence'),('niveau','Niveau enregistré'),('validation','Validation'),('date_evaluation','Date d’évaluation')],
            'formations':[('formation','Formation'),('date_formation','Date'),('date_expiration','Expiration'),('resultat','Résultat'),('organisme','Organisme')],
            'absences':[('motif','Motif'),('date_debut','Début'),('date_fin','Fin'),('validation','Validation')],
            'evaluations':[('annee','Année'),('performance','Performance'),('potentiel','Potentiel'),('decision','Décision'),('manager_matricule','Manager (matricule)')],
            'remunerations':[('annee','Année'),('salaire_brut_annuel','Brut annuel (€)'),('prime_annuelle','Prime (€)'),('bande_salariale','Bande')],
        }
        for cle,(table,vide) in self.tables.items():
            lignes = fiche.get(cle,[])
            remplir_tableau(table,lignes,colonnes[cle])
            vide.setVisible(not lignes)
        self.onglets.setEnabled(True)
        self.statut.setText('Fiche chargée — date de référence : '+str(fiche.get('date_reference','non renseignée')))
