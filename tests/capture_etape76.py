"""Captures en données fictives ; aucun appel à l'API ou à PostgreSQL."""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_etape76_desktop import RechercheDesktopTests, fiche_fictive
from test_desktop_workers import attendre_qt
from PySide6.QtGui import QFont, QFontDatabase


def capturer():
    RechercheDesktopTests.setUpClass()
    for nom in ('segoeui.ttf','segoeuib.ttf','seguisb.ttf'):
        police=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/nom
        if police.exists():QFontDatabase.addApplicationFont(str(police))
    RechercheDesktopTests.app.setFont(QFont('Segoe UI',10))
    test=RechercheDesktopTests()
    test.setUp()
    try:
        destination=Path(__file__).resolve().parents[1]/'docs'/'ui'
        destination.mkdir(parents=True,exist_ok=True)
        test.main.resize(1280,800)
        test.recherche.champ.setText('ja')
        attendre_qt(lambda:test.recherche.liste.count()==2)
        test.app.processEvents()
        test.main.grab().save(str(destination/'etape76_recherche.png'))
        test.main.ouvrir_fiche('NV000005')
        fenetre=test.main.fenetres_fiches['NV000005']
        attendre_qt(lambda:fenetre.worker is None)
        fiche=fiche_fictive('NV000005')
        fiche['salarie'].update(date_embauche='2024-01-15',statut_source='Actif',temps_travail_source='Temps plein')
        fiche['affectations_actuelles']=[{'code_site':'DEMO','code_departement':'FIN',
            'date_debut':'2024-01-15','date_fin':None,'type_affectation':'Principale'}]
        fenetre.afficher(fiche)
        test.app.processEvents()
        fenetre.grab().save(str(destination/'etape76_fiche.png'))
    finally:
        test.tearDown()


if __name__=='__main__':
    capturer()
