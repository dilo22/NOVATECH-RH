"""Page unique de consultation ; requêtes périmées ignorées, mémoire bornée."""
import json
import re
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from http.client import HTTPException
from PySide6.QtCore import QThread, Signal, Qt, QTimer, QSaveFile, QIODevice
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,
    QLineEdit,QComboBox,QFileDialog,QMessageBox)
from desktop.widgets.fermeture import FermetureAvecWorkers
from desktop.widgets.tableaux import creer_tableau,remplir_tableau
from desktop.styles.theme import appliquer_theme

BASE='http://127.0.0.1:8000/api/explorateur/'


class ExplorationWorker(QThread):
    resultat=Signal(int,dict)
    erreur=Signal(int,str)
    def __init__(self,generation,rubrique,parametres,parent):
        super().__init__(parent)
        self.generation,self.rubrique,self.parametres=generation,rubrique,dict(parametres)
    def run(self):
        try:
            with urlopen(BASE+self.rubrique+'?'+urlencode(self.parametres),timeout=20) as reponse:
                donnees=json.load(reponse)
            if not isinstance(donnees,dict) or donnees.get('rubrique')!=self.rubrique:
                raise ValueError()
            if not isinstance(donnees.get('resultats'),list) or not isinstance(donnees.get('colonnes'),list):raise ValueError()
            if not all(type(donnees.get(c)) is int and donnees[c]>=0 for c in ('total','filtres','page','taille')):raise ValueError()
            if donnees['page']<1 or not 1<=donnees['taille']<=100 or donnees['filtres']>donnees['total']:raise ValueError()
            if donnees['page']!=self.parametres['page'] or donnees['taille']!=self.parametres['taille']:raise ValueError()
            if not isinstance(donnees.get('titre'),str) or type(donnees.get('export_autorise')) is not bool:raise ValueError()
            if not isinstance(donnees.get('options'),dict) or not isinstance(donnees.get('filtres_disponibles'),dict):raise ValueError()
            for cle,titre in donnees['filtres_disponibles'].items():
                if not isinstance(titre,str) or not isinstance(donnees['options'].get(cle),list):raise ValueError()
                if not all(isinstance(o,dict) and isinstance(o.get('valeur'),str) and isinstance(o.get('libelle'),str) for o in donnees['options'][cle]):raise ValueError()
            if not all(isinstance(c,dict) and isinstance(c.get('cle'),str) and isinstance(c.get('titre'),str) for c in donnees['colonnes']):raise ValueError()
            if not all(isinstance(l,dict) and '_id' in l and all(c['cle'] in l for c in donnees['colonnes']) for l in donnees['resultats']):raise ValueError()
            if not self.isInterruptionRequested():self.resultat.emit(self.generation,donnees)
        except HTTPError as erreur:self.erreur.emit(self.generation,f'Erreur API : HTTP {erreur.code}.')
        except (OSError,HTTPException,ValueError,TypeError):self.erreur.emit(self.generation,'Consultation indisponible. Vérifiez FastAPI.')


class ExportWorker(QThread):
    resultat=Signal(str)
    erreur=Signal(str)
    def __init__(self,rubrique,parametres,format,chemin,parent):
        super().__init__(parent)
        self.rubrique,self.parametres,self.format,self.chemin=rubrique,dict(parametres),format,chemin
    def run(self):
        fichier=QSaveFile(self.chemin)
        try:
            if not fichier.open(QIODevice.OpenModeFlag.WriteOnly):raise OSError()
            params={k:v for k,v in self.parametres.items() if k not in ('page','taille')}
            params['format']=self.format
            with urlopen(BASE+self.rubrique+'/export?'+urlencode(params),timeout=60) as reponse:
                while bloc:=reponse.read(65536):
                    if self.isInterruptionRequested():
                        fichier.cancelWriting();return
                    if fichier.write(bloc)!=len(bloc):raise OSError()
            if self.isInterruptionRequested():fichier.cancelWriting();return
            if not fichier.commit():raise OSError()
            self.resultat.emit('Export terminé dans le fichier choisi.')
        except (OSError,HTTPException):
            fichier.cancelWriting();self.erreur.emit('Export impossible. Aucun fichier partiel conservé.')


class Explorateur(FermetureAvecWorkers,QWidget):
    retour_dashboard=Signal()
    ouvrir_salarie=Signal(str)
    ouvrir_rubrique=Signal(str,dict)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.worker=None;self.export_worker=None;self.generation=0;self.attente=False
        self.rubrique=None;self.page=1;self.tri=None;self.sens='asc';self.lignes=[];self.colonnes=[];self.filtres={}
        self.autorise=False;self.donnees=None
        layout=QVBoxLayout(self);layout.setContentsMargins(28,26,28,24)
        entete=QHBoxLayout();self.retour=QPushButton('← Dashboard');self.titre=QLabel('Explorateur RH');self.titre.setObjectName('titre')
        entete.addWidget(self.retour);entete.addWidget(self.titre,1);layout.addLayout(entete)
        self.retour.clicked.connect(self.retour_dashboard)
        actions=QHBoxLayout();self.recherche=QLineEdit();self.recherche.setPlaceholderText('Rechercher dans les colonnes autorisées…')
        self.recherche.setMaxLength(100);actions.addWidget(self.recherche,1)
        self.actualiser=QPushButton('Actualiser');actions.addWidget(self.actualiser);self.actualiser.clicked.connect(self.relancer)
        self.csv=QPushButton('Export CSV');self.xlsx=QPushButton('Export XLSX')
        for bouton in (self.csv,self.xlsx):bouton.setEnabled(False);actions.addWidget(bouton)
        self.csv.clicked.connect(lambda:self.exporter('csv'));self.xlsx.clicked.connect(lambda:self.exporter('xlsx'))
        layout.addLayout(actions)
        self.grille=QGridLayout();layout.addLayout(self.grille)
        self.statut=QLabel('Choisissez une rubrique.');self.statut.setObjectName('statut');self.statut.setWordWrap(True);layout.addWidget(self.statut)
        self.table=creer_tableau();layout.addWidget(self.table,1)
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().sectionClicked.connect(self.trier)
        self.table.cellDoubleClicked.connect(self.ouvrir_ligne)
        self.table.activated.connect(lambda index:self.ouvrir_ligne(index.row()))
        pagination=QHBoxLayout();self.precedent=QPushButton('← Précédent');self.suivant=QPushButton('Suivant →')
        self.compteur=QLabel('');self.taille=QComboBox();self.taille.addItems(['25','50','100'])
        pagination.addWidget(self.precedent);pagination.addWidget(self.compteur,1);pagination.addWidget(QLabel('Lignes par page'));pagination.addWidget(self.taille);pagination.addWidget(self.suivant)
        layout.addLayout(pagination)
        self.precedent.clicked.connect(lambda:self.paginer(-1));self.suivant.clicked.connect(lambda:self.paginer(1))
        self.taille.currentTextChanged.connect(self.relancer)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(300);self.timer.timeout.connect(self.demarrer)
        self.recherche.textChanged.connect(self.saisie)
        appliquer_theme(self)

    def ouvrir(self,rubrique,filtres=None):
        if self.fermeture_en_cours():return
        self.rubrique=rubrique;self.page=1;self.tri=None;self.sens='asc';self.lignes=[];self.colonnes=[];self.donnees=None
        self.filtres=dict(filtres or {});self.autorise=False
        self.recherche.blockSignals(True);self.recherche.clear();self.recherche.blockSignals(False)
        self._effacer_filtres();self.table.setRowCount(0);self.table.setColumnCount(0)
        self.titre.setText('Explorateur — '+rubrique)
        self.relancer()

    def _effacer_filtres(self):
        while self.grille.count():
            element=self.grille.takeAt(0)
            if element.widget():element.widget().deleteLater()
        self.combos={}

    def parametres(self):
        p={'page':self.page,'taille':int(self.taille.currentText()),'q':self.recherche.text(),'sens':self.sens}
        if self.tri:p['tri']=self.tri
        p.update({k:v for k,v in self.filtres.items() if v is not None and v!=''})
        return p

    def saisie(self,*args):
        self.page=1;self.invalider();self.timer.start()

    def invalider(self):
        self.generation+=1;self.attente=False;self.timer.stop()
        self.table.setEnabled(False);self.precedent.setEnabled(False);self.suivant.setEnabled(False)
        self.csv.setEnabled(False);self.xlsx.setEnabled(False)
        if self.worker:self.worker.requestInterruption()

    def relancer(self,*args):
        self.page=1;self.invalider();self.demarrer()

    def demarrer(self):
        if not self.rubrique or self.fermeture_en_cours():return
        if self.worker is not None:
            self.attente=True;self.statut.setText('Nouvelle recherche en attente…');return
        self.statut.setText('Chargement des données…')
        self.worker=ExplorationWorker(self.generation,self.rubrique,self.parametres(),self)
        self.worker.resultat.connect(self.afficher);self.worker.erreur.connect(self.erreur)
        self.worker.finished.connect(self.termine);self.worker.start()

    def termine(self):
        worker=self.worker;self.worker=None;worker.deleteLater()
        if self.attente:
            self.attente=False;self.demarrer()

    def afficher(self,generation,donnees):
        if generation!=self.generation or donnees.get('rubrique')!=self.rubrique or self.fermeture_en_cours():return
        self.donnees=donnees;self.lignes=donnees['resultats'];self.colonnes=donnees['colonnes'];self.autorise=donnees['export_autorise']
        self.titre.setText(donnees['titre']);self._effacer_filtres()
        for index,(cle,titre) in enumerate(donnees['filtres_disponibles'].items()):
            combo=QComboBox();combo.setAccessibleName(titre)
            combo.setToolTip(titre)
            if cle!='periode':combo.addItem('Tous — '+titre,'')
            for option in donnees['options'][cle]:combo.addItem(option['libelle'],option['valeur'])
            selection=self.filtres.get(cle,'actuelles' if cle=='periode' else '')
            i=combo.findData(str(selection))
            if i>=0:combo.setCurrentIndex(i)
            self.combos[cle]=combo
            self.grille.addWidget(combo,index//3,index%3)
            combo.currentIndexChanged.connect(self.changer_filtre)
        remplir_tableau(self.table,self.lignes,[(c['cle'],c['titre']) for c in self.colonnes])
        for i,c in enumerate(self.colonnes):self.table.horizontalHeaderItem(i).setToolTip(c['titre'])
        index=next((i for i,c in enumerate(self.colonnes) if c['cle']==self.tri),0)
        self.table.horizontalHeader().setSortIndicator(index,Qt.SortOrder.AscendingOrder if self.sens=='asc' else Qt.SortOrder.DescendingOrder)
        self.table.setEnabled(True)
        total=donnees['filtres'];pages=max(1,(total+donnees['taille']-1)//donnees['taille'])
        self.compteur.setText(f"Page {self.page}/{pages} — {total} filtrés / {donnees['total']} au total")
        self.statut.setText(f'{len(self.lignes)} enregistrement(s) affiché(s).' if self.lignes else 'Aucun résultat pour ces critères.')
        self.precedent.setEnabled(self.page>1);self.suivant.setEnabled(self.page<pages)
        self.csv.setEnabled(self.autorise and self.export_worker is None);self.xlsx.setEnabled(self.autorise and self.export_worker is None)
        if not self.autorise:self.csv.setToolTip('Export non autorisé pour cette rubrique.');self.xlsx.setToolTip('Export non autorisé pour cette rubrique.')

    def changer_filtre(self,*args):
        self.filtres={k:combo.currentData() for k,combo in self.combos.items() if combo.currentData() not in (None,'')}
        self.relancer()

    def trier(self,index):
        if not 0<=index<len(self.colonnes):return
        cle=self.colonnes[index]['cle'];self.sens='desc' if self.tri==cle and self.sens=='asc' else 'asc';self.tri=cle;self.relancer()

    def paginer(self,pas):
        self.page=max(1,self.page+pas);self.invalider();self.demarrer()

    def erreur(self,generation,message):
        if generation==self.generation and not self.fermeture_en_cours():
            self.statut.setText(message);self.table.setRowCount(0);self.lignes=[]
            self.compteur.setText('Résultats non disponibles — réessayez avec Actualiser.')

    def ouvrir_ligne(self,index,*args):
        if self.fermeture_en_cours() or not self.table.isEnabled() or not 0<=index<len(self.lignes):return
        ligne=self.lignes[index]
        if self.rubrique in ('sites','departements'):
            cle='site' if self.rubrique=='sites' else 'departement'
            self.ouvrir_rubrique.emit('salaries',{cle:ligne['code_'+cle],'periode':'actuelles'})
        elif re.fullmatch(r'NV[0-9]{6}',str(ligne.get('matricule',''))):self.ouvrir_salarie.emit(ligne['matricule'])
        else:
            dialogue=QMessageBox(self);dialogue.setWindowTitle('Informations associées')
            dialogue.setTextFormat(Qt.TextFormat.PlainText)
            dialogue.setText('\n'.join(f"{c['titre']} : {ligne.get(c['cle']) if ligne.get(c['cle']) is not None else 'Non renseigné'}" for c in self.colonnes))
            dialogue.exec()

    def exporter(self,format):
        if not self.autorise or self.export_worker is not None or not self.table.isEnabled() or self.fermeture_en_cours():return
        chemin,_=QFileDialog.getSaveFileName(self,'Exporter tous les résultats filtrés',f'novatech_{self.rubrique}.{format}',f'Fichier {format.upper()} (*.{format})')
        if not chemin:return
        self.export_worker=ExportWorker(self.rubrique,self.parametres(),format,chemin,self)
        self.generation_export=self.generation
        self.export_worker.resultat.connect(self.message_export);self.export_worker.erreur.connect(self.message_export)
        self.export_worker.finished.connect(self.fin_export);self.csv.setEnabled(False);self.xlsx.setEnabled(False)
        self.statut.setText('Export de tous les résultats filtrés en cours…');self.export_worker.start()

    def message_export(self,message):
        if not self.fermeture_en_cours() and self.generation_export==self.generation:self.statut.setText(message)

    def fin_export(self):
        worker=self.export_worker;self.export_worker=None;worker.deleteLater()
        autorise=self.autorise and self.table.isEnabled() and not self.fermeture_en_cours()
        self.csv.setEnabled(autorise);self.xlsx.setEnabled(autorise)
