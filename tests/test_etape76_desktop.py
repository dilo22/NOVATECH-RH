import io
import json
import threading
import unittest
from contextlib import ExitStack
from urllib.parse import urlparse, parse_qs
from unittest.mock import patch

from test_desktop_workers import ReseauSimule, attendre_qt
from PySide6.QtCore import Qt, QThread, QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import isValid

from desktop.main import FenetrePrincipale
from desktop.widgets.recherche_salaries import surligner


def fiche_fictive(matricule):
    return {'salarie':{'matricule':matricule,'nom':'Exemple','prenom':'Camille'},
            'date_reference':'2026-10-29', **{cle:[] for cle in (
                'contrats','affectations','affectations_actuelles','competences','formations',
                'absences','evaluations','remunerations')}}


class RechercheDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.stack=ExitStack()
        ReseauSimule().installer(self.stack)
        self.gates={}
        self.appels=[]
        self.fiches=[]
        self.stack.enter_context(patch('desktop.widgets.recherche_salaries.urlopen',side_effect=self.suggestions))
        self.stack.enter_context(patch('desktop.workers.fiches.urlopen',side_effect=self.detail))
        self.main=FenetrePrincipale()
        self.main.show()
        self.recherche=self.main.dashboard.recherche
        attendre_qt(lambda:all(p.worker is None for p in (self.main.dashboard,self.main.page_organisation,self.main.page_formations)))

    def tearDown(self):
        for gate in self.gates.values():gate.set()
        self.main.close()
        attendre_qt(lambda:not self.main.isVisible())
        attendre_qt(lambda:not self.main.findChildren(QThread))
        self.main.deleteLater()
        self.app.processEvents()
        self.stack.close()

    def bloquer(self, cle):
        gate=self.gates.get(cle)
        if gate is not None:
            if not gate.wait(3):raise TimeoutError()

    def suggestions(self,url,timeout):
        q=parse_qs(urlparse(url).query)['q'][0]
        self.appels.append(q)
        self.bloquer(q)
        if q=='erreur':raise TimeoutError()
        if q.lower()=='ja':
            lignes=[{'matricule':'NV000001','nom':'Jacquet','prenom':'Élodie'},
                    {'matricule':'NV000002','nom':'Dupont','prenom':'Jacques'}]
        elif q.lower()=='el':
            lignes=[{'matricule':'NV000003','nom':'Exemple','prenom':'Elise'}]
        else:lignes=[]
        return io.BytesIO(json.dumps({'total':len(lignes),'resultats':lignes}).encode())

    def detail(self,url,timeout):
        matricule=url.split('/')[-2]
        self.fiches.append(matricule)
        self.bloquer(matricule)
        return io.BytesIO(json.dumps(fiche_fictive(matricule)).encode())

    def test_temporisation_aucune_saisie_et_etats(self):
        self.assertEqual(self.appels,[])
        self.assertFalse(self.recherche.liste.isVisible())
        self.recherche.champ.setText('j')
        QTest.qWait(100)
        self.assertEqual(self.appels,[])
        self.recherche.champ.setText('ja')
        attendre_qt(lambda:self.recherche.liste.count()==2)
        self.assertEqual(self.appels,['ja'])
        self.assertIn('2 correspondance',self.recherche.statut.text())
        self.recherche.champ.clear()
        QTest.qWait(300)
        self.assertEqual(self.appels,['ja'])
        self.assertFalse(self.recherche.liste.isVisible())
        self.recherche.champ.setText('inconnu')
        attendre_qt(lambda:'Aucun salarié' in self.recherche.statut.text())
        self.recherche.champ.setText('erreur')
        attendre_qt(lambda:'indisponible' in self.recherche.statut.text())

    def test_reponses_inversees_et_echap(self):
        self.gates['ja']=threading.Event()
        self.gates['el']=threading.Event()
        self.recherche.champ.setText('ja')
        attendre_qt(lambda:'ja' in self.appels)
        ancienne=self.recherche.generation
        self.recherche.champ.setText('el')
        attendre_qt(lambda:'el' in self.appels)
        self.assertLessEqual(len(self.recherche.workers),2)
        self.gates['el'].set()
        attendre_qt(lambda:self.recherche.liste.count()==1)
        self.gates['ja'].set()
        attendre_qt(lambda:not self.recherche.workers)
        self.assertEqual(self.recherche.liste.item(0).data(Qt.ItemDataRole.UserRole),'NV000003')
        self.recherche.afficher(ancienne,{'total':0,'resultats':[]})
        self.recherche.echec(ancienne,'Erreur obsolète')
        self.assertEqual(self.recherche.liste.count(),1)
        derniere=self.recherche.generation
        QTest.keyClick(self.recherche.champ,Qt.Key.Key_Escape)
        self.recherche.afficher(derniere,{'total':1,'resultats':[{'matricule':'NV000003','nom':'Exemple','prenom':'Elise'}]})
        self.assertFalse(self.recherche.liste.isVisible())

    def test_clavier_selection_et_fenetre_unique(self):
        self.recherche.champ.setText('ja')
        attendre_qt(lambda:self.recherche.liste.count()==2)
        QTest.keyClick(self.recherche.champ,Qt.Key.Key_Down)
        QTest.keyClick(self.recherche.champ,Qt.Key.Key_Return)
        attendre_qt(lambda:'NV000002' in self.main.fenetres_fiches)
        fenetre=self.main.fenetres_fiches['NV000002']
        attendre_qt(lambda:fenetre.worker is None)
        self.assertIn('NV000002',fenetre.identite.text())
        self.main.ouvrir_fiche('NV000002')
        self.assertIs(self.main.fenetres_fiches['NV000002'],fenetre)
        self.assertEqual(self.fiches.count('NV000002'),1)
        self.main.ouvrir_fiche('NV000001')
        attendre_qt(lambda:self.main.fenetres_fiches['NV000001'].worker is None)
        self.assertEqual(len(self.main.fenetres_fiches),2)
        self.assertEqual(fenetre.onglets.count(),4)
        QTest.keyClick(fenetre,Qt.Key.Key_K,Qt.KeyboardModifier.ControlModifier)
        attendre_qt(lambda:self.recherche.champ.hasFocus())
        for largeur,hauteur in ((720,500),(1000,700),(1280,800)):
            fenetre.resize(largeur,hauteur)
            self.app.processEvents()
            self.assertEqual((fenetre.width(),fenetre.height()),(largeur,hauteur))
        # Un résultat tardif pour un autre matricule ne change jamais l'identité.
        fenetre.afficher(fiche_fictive('NV000009'))
        self.assertIn('NV000002',fenetre.identite.text())
        self.assertIn('différent',fenetre.statut.text())

    def test_requetes_bornees_et_derniere_saisie_prioritaire(self):
        self.gates['ja']=threading.Event()
        self.gates['el']=threading.Event()
        self.recherche.champ.setText('ja')
        attendre_qt(lambda:'ja' in self.appels)
        self.recherche.champ.setText('el')
        attendre_qt(lambda:'el' in self.appels)
        self.recherche.champ.setText('obsolete')
        attendre_qt(lambda:self.recherche.attente is not None)
        self.recherche.champ.setText('dernier')
        attendre_qt(lambda:self.recherche.attente==self.recherche.generation)
        self.assertEqual(len(self.recherche.workers),2)
        self.gates['ja'].set()
        attendre_qt(lambda:'dernier' in self.appels)
        self.assertNotIn('obsolete',self.appels)
        self.gates['el'].set()
        attendre_qt(lambda:not self.recherche.workers)
        self.assertIn('Aucun salarié',self.recherche.statut.text())

    def test_fermeture_fiche_pendant_chargement(self):
        self.gates['NV000005']=threading.Event()
        self.main.ouvrir_fiche('NV000005')
        attendre_qt(lambda:'NV000005' in self.fiches)
        fenetre=self.main.fenetres_fiches['NV000005']
        worker=fenetre.worker
        self.assertFalse(fenetre.close())
        self.assertTrue(worker.isRunning())
        self.assertTrue(fenetre.isVisible())
        self.main.ouvrir_fiche('NV000005')
        self.assertEqual(len(self.main.fenetres_fiches),1)
        self.gates['NV000005'].set()
        attendre_qt(lambda:not isValid(fenetre))
        self.assertFalse(isValid(worker))
        self.assertNotIn('NV000005',self.main.fenetres_fiches)

    def test_fermeture_principale_coordonne_fiches_et_recherche(self):
        self.gates['ja']=threading.Event()
        self.gates['NV000005']=threading.Event()
        self.recherche.champ.setText('ja')
        self.main.ouvrir_fiche('NV000005')
        attendre_qt(lambda:'ja' in self.appels and 'NV000005' in self.fiches)
        self.assertFalse(self.main.close())
        self.assertTrue(self.main.isVisible())
        for gate in self.gates.values():gate.set()
        attendre_qt(lambda:not self.main.isVisible())
        attendre_qt(lambda:not self.main.fenetres_fiches)

    def test_ctrl_k_et_double_clic_page_salaries(self):
        self.main.changer_page('formations')
        self.main.activateWindow()
        self.app.processEvents()
        QTest.keyClick(self.main,Qt.Key.Key_K,Qt.KeyboardModifier.ControlModifier)
        attendre_qt(lambda:self.main.pages.currentIndex()==self.main.page_ids['dashboard'])
        self.assertTrue(self.recherche.champ.hasFocus())
        self.main.changer_page('salaries')
        self.main.afficher_fiche({'salarie':{'matricule':'NV000005','nom':'Exemple','prenom':'Test'},
                                 'affectations':[{'code_site':'TEST'}],'competences':[],'formations':[]})
        self.app.processEvents()
        table=self.main.table_affectations
        point=table.visualItemRect(table.item(0,0)).center()
        QTest.mouseClick(table.viewport(),Qt.MouseButton.LeftButton,pos=point)
        QTest.mouseDClick(table.viewport(),Qt.MouseButton.LeftButton,pos=point)
        attendre_qt(lambda:'NV000005' in self.main.fenetres_fiches)
        attendre_qt(lambda:self.main.fenetres_fiches['NV000005'].worker is None)

    def test_surlignage_echappe_html_et_accents(self):
        self.assertIn('<b>É</b><b>l</b>',surligner('Élodie','EL'))
        self.assertIn('&lt;',surligner('<Test>','te'))
        self.assertNotIn('<Test>',surligner('<Test>','te'))
