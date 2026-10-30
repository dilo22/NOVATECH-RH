import io
import json
import threading
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from contextlib import ExitStack
from urllib.parse import urlparse,parse_qs
from PySide6.QtCore import Qt,QThread
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from backend.app.services.explorateur import RUBRIQUES
from desktop.main import FenetrePrincipale
from test_desktop_workers import ReseauSimule,attendre_qt
from test_etape76_desktop import fiche_fictive


def donnees(rubrique,params=None):
    params=params or {};spec=RUBRIQUES[rubrique];page=int(params.get('page',1));taille=int(params.get('taille',25))
    lignes=[]
    for n in range((page-1)*taille+1,min(page*taille,60)+1):
        ligne={cle:'Exemple' for cle,_ in spec.colonnes};ligne.update(_id=n)
        if 'matricule' in ligne:ligne['matricule']=f'NV{n:06}'
        if rubrique=='sites':ligne['code_site']='T'
        if rubrique=='departements':ligne['code_departement']='F'
        lignes.append(ligne)
    vide=params.get('q')=='vide'
    return dict(rubrique=rubrique,titre=spec.titre,page=page,taille=taille,total=60,filtres=0 if vide else 60,
        colonnes=[{'cle':k,'titre':v} for k,v in spec.colonnes],resultats=[] if vide else lignes,
        filtres_disponibles=spec.filtres,export_autorise=spec.export,
        options={cle:([{'valeur':'actuelles','libelle':'Actuelles'},{'valeur':'historique','libelle':'Historique'}] if cle=='periode'
            else [{'valeur':'T' if cle=='site' else 'F' if cle=='departement' else '1','libelle':'Exemple'}]) for cle in spec.filtres})


class ExplorateurDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)
    def setUp(self):
        self.stack=ExitStack();ReseauSimule().installer(self.stack)
        self.appels=[];self.gates={};self.export_erreur=False
        self.stack.enter_context(patch('desktop.ui.explorateur.urlopen',side_effect=self.reseau))
        self.stack.enter_context(patch('desktop.workers.fiches.urlopen',side_effect=lambda url,timeout:io.BytesIO(json.dumps(fiche_fictive(url.split('/')[-2])).encode())))
        self.main=FenetrePrincipale();self.main.show();self.page=self.main.explorateur
        attendre_qt(lambda:all(p.worker is None for p in (self.main.dashboard,self.main.page_organisation,self.main.page_formations)))
    def tearDown(self):
        for gate in self.gates.values():gate.set()
        self.main.close();attendre_qt(lambda:not self.main.isVisible())
        attendre_qt(lambda:not self.main.findChildren(QThread))
        self.main.deleteLater();self.app.processEvents();self.stack.close()
    def reseau(self,url,timeout):
        parsed=urlparse(url);params={k:v[0] for k,v in parse_qs(parsed.query).items()}
        rubrique=parsed.path.split('/')[3]
        self.appels.append((rubrique,params))
        gate=self.gates.get(rubrique)
        if gate and not gate.wait(4):raise TimeoutError()
        if params.get('q')=='erreur' or (parsed.path.endswith('/export') and self.export_erreur):raise TimeoutError()
        if parsed.path.endswith('/export'):return io.BytesIO(b'matricule;nom\nNV000001;Exemple\n')
        return io.BytesIO(json.dumps(donnees(rubrique,params)).encode())
    def ouvrir(self,rubrique):
        self.main.ouvrir_explorateur(rubrique)
        attendre_qt(lambda:self.page.worker is None)

    def test_six_boutons_navigation_et_chargements(self):
        for cle,carte in self.main.dashboard.cartes.items():
            with self.subTest(cle=cle):
                self.main.changer_page('dashboard');carte.voir_plus.click()
                attendre_qt(lambda:self.page.worker is None)
                self.assertIs(self.main.pages.currentWidget(),self.page)
                attendu={'formations_suivies':'formations','competences_attribuees':'competences'}.get(cle,cle)
                self.assertEqual(self.page.rubrique,attendu);self.assertEqual(self.page.table.rowCount(),25)
                self.assertEqual(self.page.csv.isEnabled(),attendu!='anomalies')
                self.page.retour.click();self.assertIs(self.main.pages.currentWidget(),self.main.dashboard)
    def test_filtres_recherche_pagination_tri(self):
        self.ouvrir('salaries')
        self.page.suivant.click();attendre_qt(lambda:self.page.worker is None)
        self.assertEqual(self.appels[-1][1]['page'],'2')
        self.page.trier(1);attendre_qt(lambda:self.page.worker is None)
        self.assertEqual(self.appels[-1][1]['tri'],'nom')
        self.page.trier(1);attendre_qt(lambda:self.page.worker is None)
        self.assertEqual(self.appels[-1][1]['sens'],'desc')
        self.page.combos['site'].setCurrentIndex(1);attendre_qt(lambda:self.page.worker is None)
        self.assertEqual(self.appels[-1][1]['site'],'T')
        self.page.recherche.setText('vide');attendre_qt(lambda:'Aucun résultat' in self.page.statut.text())
        self.assertEqual(self.page.table.rowCount(),0)
        self.page.recherche.setText('erreur');attendre_qt(lambda:'indisponible' in self.page.statut.text())
        self.assertFalse(self.page.table.isEnabled())
    def test_reponse_obsolete_et_fermeture(self):
        self.gates['salaries']=threading.Event()
        self.main.ouvrir_explorateur('salaries');attendre_qt(lambda:len(self.appels)==1)
        ancien=self.page.generation
        self.main.ouvrir_explorateur('competences')
        self.gates['salaries'].set();attendre_qt(lambda:self.page.worker is None)
        self.assertEqual(self.page.donnees['rubrique'],'competences')
        self.page.afficher(ancien,donnees('salaries'));self.page.erreur(ancien,'Erreur obsolète')
        self.assertEqual(self.page.donnees['rubrique'],'competences')
        self.assertNotIn('obsolète',self.page.statut.text())
        self.gates['sites']=threading.Event();self.main.ouvrir_explorateur('sites')
        attendre_qt(lambda:self.page.worker is not None and self.page.worker.isRunning())
        self.assertFalse(self.main.close());self.assertTrue(self.main.isVisible())
        self.gates['sites'].set();attendre_qt(lambda:not self.main.isVisible())
    def test_ouverture_fiche_et_navigation_site_departement(self):
        for rubrique,cle,valeur in (('sites','site','T'),('departements','departement','F')):
            self.ouvrir(rubrique);self.page.ouvrir_ligne(0)
            attendre_qt(lambda:self.page.worker is None)
            self.assertEqual(self.page.rubrique,'salaries');self.assertEqual(self.page.filtres[cle],valeur)
        self.page.table.setCurrentCell(0,0)
        QTest.keyClick(self.page.table,Qt.Key.Key_Return)
        attendre_qt(lambda:'NV000001' in self.main.fenetres_fiches)
        attendre_qt(lambda:self.main.fenetres_fiches['NV000001'].worker is None)
    def test_exports_et_fichier_partiel(self):
        self.ouvrir('salaries')
        with tempfile.TemporaryDirectory() as dossier:
            chemin=Path(dossier)/'test.csv'
            with patch('desktop.ui.explorateur.QFileDialog.getSaveFileName',return_value=(str(chemin),'')):
                self.page.exporter('csv');attendre_qt(lambda:self.page.export_worker is None)
                self.assertIn('NV000001',chemin.read_text())
                chemin.write_text('original');self.export_erreur=True
                self.page.exporter('csv');attendre_qt(lambda:self.page.export_worker is None)
                self.assertEqual(chemin.read_text(),'original');self.assertIn('impossible',self.page.statut.text())
        self.ouvrir('anomalies')
        with patch('desktop.ui.explorateur.QFileDialog.getSaveFileName') as dialogue:
            self.page.exporter('csv');dialogue.assert_not_called()
    def test_tailles_et_clavier(self):
        self.ouvrir('competences')
        for taille in ((960,620),(1280,800),(1600,900)):
            self.main.resize(*taille);self.app.processEvents()
            self.assertEqual((self.main.width(),self.main.height()),taille)
            self.assertGreater(self.page.table.width(),500)
        self.page.recherche.setFocus();QTest.keyClicks(self.page.recherche,'vide')
        attendre_qt(lambda:self.page.table.rowCount()==0)
        self.page.retour.setFocus();QTest.keyClick(self.page.retour,Qt.Key.Key_Space)
        self.assertIs(self.main.pages.currentWidget(),self.main.dashboard)

    def test_fermeture_pendant_export_preserve_original(self):
        self.ouvrir('salaries')
        self.gates['salaries']=threading.Event()
        with tempfile.TemporaryDirectory() as dossier:
            chemin=Path(dossier)/'test.csv';chemin.write_text('original')
            with patch('desktop.ui.explorateur.QFileDialog.getSaveFileName',return_value=(str(chemin),'')):
                self.page.exporter('csv')
                attendre_qt(lambda:self.page.export_worker is not None and self.page.export_worker.isRunning())
                self.assertFalse(self.main.close())
                self.gates['salaries'].set()
                attendre_qt(lambda:not self.main.isVisible())
                attendre_qt(lambda:self.page.export_worker is None)
                self.assertEqual(chemin.read_text(),'original')
